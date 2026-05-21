"""Memory layers — user vs system (do not mix).

User level (per user_id):
  - user_prefs.json (format: tables / bullets)
  - Vertex AI Memory Bank OR LangGraph store — preferences & explicit user facts only

System level (all users):
  - trace_runs → interactions_sync → RAG (golden interactions index)
  - NOT stored in Vertex Memory Bank
"""

from __future__ import annotations

from typing import Any

from src.agent.persona import format_prefs_block
from src.agent.vertex_memory_bank import (
    create_memory_fact,
    format_vertex_memories,
    is_vertex_memory_bank_enabled,
    retrieve_memory_facts,
)
from src.settings import MEMORY_LONG_TERM_MODE


def _use_vertex_bank() -> bool:
    return MEMORY_LONG_TERM_MODE == "vertex_memory_bank" and is_vertex_memory_bank_enabled()


def load_user_memory_for_prompt(
    store: Any,
    user_id: str,
    query: str,
) -> str:
    """User-level context only (prefs + Memory Bank). No system/episodic Q&A here."""
    blocks: list[str] = []

    prefs = format_prefs_block(user_id)
    if prefs:
        blocks.append(prefs)

    if _use_vertex_bank():
        facts = retrieve_memory_facts(user_id, query)
        vblock = format_vertex_memories(facts)
        if vblock:
            blocks.append(vblock)
    else:
        from src.agent.memory import format_memories_for_prompt, search_user_memories

        local = search_user_memories(store, user_id, query)
        text = format_memories_for_prompt(local)
        if text and "No stored user" not in text:
            blocks.append(text)

    if not blocks:
        return "No stored user preferences yet."
    return "\n\n".join(blocks)


# Backward-compatible alias

def persist_user_memory(
    store: Any,
    *,
    user_id: str,
    pref_text: str | None = None,
) -> None:
    """Persist user-level prefs only. System learning uses trace_runs → interactions_sync."""
    if not pref_text:
        return

    if _use_vertex_bank():
        create_memory_fact(user_id, pref_text)
        return

    from src.agent.memory import put_user_memory, sync_store_to_disk

    put_user_memory(store, user_id, pref_text, kind="preference")
    sync_store_to_disk(store, user_id)


def persist_long_term_memories(
    store: Any,
    *,
    user_id: str,
    question: str = "",
    pref_text: str | None = None,
    report: str = "",
    outcome: str = "",
) -> None:
    """Legacy entry point — only user prefs are persisted here."""
    persist_user_memory(store, user_id=user_id, pref_text=pref_text)
