"""Thread session recall — previous Q&A in this conversation (not Vertex long-term memory)."""

from __future__ import annotations

import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from src.storage.db import SessionLocal
from src.storage.repository import list_messages, list_trace_runs_for_thread

SESSION_RECALL_HINTS = [
    r"\b(previous|last|prior|earlier)\s+(question|answer|qa|q&a|turn|message|chat)\b",
    r"\bwhat was my (previous|last)\b",
    r"\bwhat did i (just )?(ask|say)\b",
    r"\b(do you )?remember (what|my)\b",
    r"\bconversation history\b",
    r"\blast turn\b",
    r"\bmy last (question|answer|qa)\b",
]


def is_session_recall_question(question: str) -> bool:
    lower = question.strip().lower()
    if not lower:
        return False
    return any(re.search(p, lower) for p in SESSION_RECALL_HINTS)


def _pairs_from_messages(thread_id: str, user_id: str, *, limit: int) -> list[tuple[str, str]]:
    db = SessionLocal()
    try:
        rows = list_messages(db, thread_id=thread_id, user_id=user_id)
    finally:
        db.close()
    pairs: list[tuple[str, str]] = []
    pending_q: str | None = None
    for row in rows:
        if row.role == "user":
            pending_q = row.content.strip()
        elif row.role == "assistant" and pending_q:
            pairs.append((pending_q, row.content.strip()))
            pending_q = None
    return pairs[-limit:]


def _pairs_from_traces(thread_id: str, user_id: str, *, limit: int) -> list[tuple[str, str]]:
    db = SessionLocal()
    try:
        traces = list_trace_runs_for_thread(
            db, thread_id=thread_id, user_id=user_id, limit=limit
        )
    finally:
        db.close()
    return [(t.question.strip(), t.answer.strip()) for t in traces if t.question.strip()]


def _pairs_from_checkpoint(graph: Any, config: dict, *, limit: int) -> list[tuple[str, str]]:
    try:
        snap = graph.get_state(config)
    except Exception:
        return []
    messages = (snap.values or {}).get("messages") or []
    pairs: list[tuple[str, str]] = []
    pending_q: str | None = None
    for msg in messages:
        if isinstance(msg, HumanMessage):
            text = str(msg.content).strip()
            if text.startswith("##") or "Planner analysis:" in text:
                continue
            if len(text) > 2000:
                text = text[:2000] + "…"
            pending_q = text
        elif isinstance(msg, AIMessage) and pending_q:
            answer = str(msg.content).strip()
            if answer:
                pairs.append((pending_q, answer))
            pending_q = None
    return pairs[-limit:]


def load_thread_turns(
    thread_id: str,
    user_id: str,
    *,
    limit: int = 8,
    graph: Any | None = None,
    graph_config: dict | None = None,
) -> list[tuple[str, str]]:
    """Return (question, answer) turns oldest→newest, up to `limit`."""
    pairs = _pairs_from_messages(thread_id, user_id, limit=limit)
    if not pairs:
        pairs = _pairs_from_traces(thread_id, user_id, limit=limit)
    if not pairs and graph is not None and graph_config:
        pairs = _pairs_from_checkpoint(graph, graph_config, limit=limit)
    return pairs


def format_session_recall(
    turns: list[tuple[str, str]],
    *,
    thread_id: str,
    focus_previous: bool = True,
) -> str:
    if not turns:
        return (
            "I don't have any earlier questions saved in this thread yet. "
            "Ask a retail data question (e.g. monthly revenue or top products) and I can refer back to it later."
        )

    # Last completed turn in this thread (current recall question is not stored yet)
    q, a = turns[-1]
    label = "Your last Q&A in this thread"
    if focus_previous and len(turns) >= 2:
        q, a = turns[-2]
        label = "Your previous Q&A in this thread (one turn before the last)"

    q_short = q if len(q) <= 500 else q[:500] + "…"
    a_short = a if len(a) <= 1200 else a[:1200] + "…"

    lines = [
        f"## {label}",
        f"**Thread:** `{thread_id}`",
        "",
        f"**Question:** {q_short}",
        "",
        f"**Answer:** {a_short}",
    ]
    if len(turns) > 1:
        lines.append("")
        lines.append(f"_{len(turns)} turn(s) stored in this session._")
    return "\n".join(lines)
