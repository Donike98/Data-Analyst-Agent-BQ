"""LangGraph memory backends: short-term (checkpointer) + long-term (store).

See: https://docs.langchain.com/oss/python/langgraph/add-memory
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from src.settings import MEMORY_CHECKPOINTER, MEMORY_DB_URI, ROOT, USER_PREFS_PATH

CHECKPOINT_SQLITE_PATH = ROOT / "data" / "checkpoints.sqlite"

# Keep DB connections alive for process lifetime (CLI / long-running API)
_sqlite_conn: sqlite3.Connection | None = None
_postgres_checkpointer_cm: Any = None
_postgres_checkpointer: Any = None
_postgres_store_cm: Any = None
_postgres_store: Any = None


def get_checkpointer():
    """Short-term memory: thread-level conversation persistence."""
    global _sqlite_conn, _postgres_checkpointer_cm, _postgres_checkpointer
    if MEMORY_CHECKPOINTER == "sqlite":
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver

            CHECKPOINT_SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
            _sqlite_conn = sqlite3.connect(
                str(CHECKPOINT_SQLITE_PATH),
                check_same_thread=False,
            )
            saver = SqliteSaver(_sqlite_conn)
            saver.setup()
            return saver
        except ImportError:
            pass  # fall through to InMemorySaver
    if MEMORY_CHECKPOINTER == "postgres" and MEMORY_DB_URI:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver

            if _postgres_checkpointer is None:
                _postgres_checkpointer_cm = PostgresSaver.from_conn_string(MEMORY_DB_URI)
                _postgres_checkpointer = _postgres_checkpointer_cm.__enter__()
                _postgres_checkpointer.setup()
            return _postgres_checkpointer
        except ImportError:
            pass
    from langgraph.checkpoint.memory import InMemorySaver

    return InMemorySaver()


@contextmanager
def postgres_checkpointer() -> Iterator[Any]:
    """Context manager for production Postgres checkpointer."""
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(MEMORY_DB_URI) as checkpointer:
        checkpointer.setup()
        yield checkpointer


def get_store():
    """Long-term memory backend for LangGraph compile().

    When MEMORY_LONG_TERM_MODE=vertex_memory_bank, long-term facts live in Vertex only;
    returns a lightweight in-process store (prefs still use user_prefs.json + Vertex API).
    """
    from src.settings import MEMORY_LONG_TERM_MODE

    if MEMORY_LONG_TERM_MODE == "vertex_memory_bank":
        from langgraph.store.memory import InMemoryStore

        return InMemoryStore()

    global _postgres_store_cm, _postgres_store
    if MEMORY_CHECKPOINTER == "postgres" and MEMORY_DB_URI:
        from langgraph.store.postgres import PostgresStore

        if _postgres_store is None:
            _postgres_store_cm = PostgresStore.from_conn_string(MEMORY_DB_URI)
            _postgres_store = _postgres_store_cm.__enter__()
            _postgres_store.setup()
        return _postgres_store
    from langgraph.store.memory import InMemoryStore

    return InMemoryStore()


def memory_namespace(user_id: str) -> tuple[str, ...]:
    return ("retail_agent", user_id, "memories")


def bootstrap_store_from_disk(store: Any, user_id: str) -> None:
    """Seed LangGraph store from legacy user_prefs.json (migration / cold start)."""
    if not USER_PREFS_PATH.exists():
        return
    try:
        data = json.loads(USER_PREFS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    prefs = data.get(user_id, {})
    namespace = memory_namespace(user_id)
    for key, value in prefs.items():
        store.put(namespace, f"pref:{key}", {"data": f"{key}={value}", "kind": "preference"})


def sync_store_to_disk(store: Any, user_id: str) -> None:
    """Mirror preference memories back to user_prefs.json for portability."""
    namespace = memory_namespace(user_id)
    try:
        items = store.search(namespace, limit=50)
    except Exception:
        return
    prefs: dict[str, str] = {}
    for item in items:
        val = item.value if hasattr(item, "value") else item.get("value", {})
        data = val.get("data", "")
        kind = val.get("kind", "")
        if kind == "preference" and "=" in data:
            k, _, v = data.partition("=")
            prefs[k] = v
    if not prefs:
        return
    all_data: dict = {}
    if USER_PREFS_PATH.exists():
        try:
            all_data = json.loads(USER_PREFS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            all_data = {}
    all_data[user_id] = {**all_data.get(user_id, {}), **prefs}
    USER_PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    USER_PREFS_PATH.write_text(json.dumps(all_data, indent=2), encoding="utf-8")


def search_user_memories(store: Any, user_id: str, query: str, *, limit: int = 5) -> list[str]:
    namespace = memory_namespace(user_id)
    try:
        items = store.search(namespace, query=query or "preferences", limit=limit)
    except Exception:
        return []
    lines = []
    for item in items:
        val = item.value if hasattr(item, "value") else {}
        if isinstance(val, dict) and val.get("data"):
            lines.append(str(val["data"]))
    return lines


def put_user_memory(
    store: Any,
    user_id: str,
    text: str,
    *,
    kind: str = "note",
) -> None:
    namespace = memory_namespace(user_id)
    store.put(namespace, str(uuid.uuid4()), {"data": text, "kind": kind})


def format_memories_for_prompt(memories: list[str]) -> str:
    if not memories:
        return "No stored user preferences yet."
    return "## User memory (cross-session)\n" + "\n".join(f"- {m}" for m in memories)
