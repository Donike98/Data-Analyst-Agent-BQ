"""Vertex AI Agent Engine Memory Bank — Google-managed long-term user memory."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from src.settings import (
    MEMORY_BANK_TOP_K,
    VERTEX_AGENT_ENGINE_NAME,
    VERTEX_AI_LOCATION,
    VERTEX_GCP_PROJECT,
)

log = logging.getLogger(__name__)


def is_vertex_memory_bank_enabled() -> bool:
    return bool(VERTEX_AGENT_ENGINE_NAME and VERTEX_GCP_PROJECT)


@lru_cache(maxsize=1)
def get_vertex_client() -> Any:
    import vertexai

    return vertexai.Client(
        project=VERTEX_GCP_PROJECT,
        location=VERTEX_AI_LOCATION,
    )


def _extract_facts(memories: Any) -> list[str]:
    facts: list[str] = []
    for item in memories or []:
        mem = getattr(item, "memory", item)
        if hasattr(mem, "fact") and mem.fact:
            facts.append(str(mem.fact))
        elif isinstance(mem, dict) and mem.get("fact"):
            facts.append(str(mem["fact"]))
    return facts


def retrieve_memory_facts(user_id: str, query: str, *, top_k: int | None = None) -> list[str]:
    """Semantic search over Memory Bank for this user (long-term)."""
    if not is_vertex_memory_bank_enabled():
        return []
    k = top_k or MEMORY_BANK_TOP_K
    client = get_vertex_client()
    try:
        memories = client.agent_engines.retrieve_memories(
            name=VERTEX_AGENT_ENGINE_NAME,
            scope={"user_id": user_id},
            similarity_search_params={"search_query": query or "user preferences", "top_k": k},
        )
        return _extract_facts(memories)
    except Exception as e:
        log.warning("vertex_memory_bank_retrieve_failed", extra={"error": str(e)[:300]})
        return []


def create_memory_fact(user_id: str, fact: str) -> None:
    """Explicit fact (e.g. preference) — immediate, not async extraction."""
    if not is_vertex_memory_bank_enabled() or not fact.strip():
        return
    client = get_vertex_client()
    try:
        client.agent_engines.create_memory(
            name=VERTEX_AGENT_ENGINE_NAME,
            fact=fact.strip(),
            scope={"user_id": user_id},
        )
    except Exception as e:
        log.warning("vertex_memory_bank_create_failed", extra={"error": str(e)[:300]})


def generate_memories_from_turn(
    user_id: str,
    question: str,
    answer: str,
    *,
    wait: bool = False,
) -> None:
    """LLM extracts/consolidates facts from one turn (async on Google side)."""
    if not is_vertex_memory_bank_enabled():
        return
    if not question.strip() and not answer.strip():
        return
    client = get_vertex_client()
    events = []
    if question.strip():
        events.append(
            {
                "content": {
                    "role": "user",
                    "parts": [{"text": question.strip()[:8000]}],
                }
            }
        )
    if answer.strip():
        events.append(
            {
                "content": {
                    "role": "model",
                    "parts": [{"text": answer.strip()[:8000]}],
                }
            }
        )
    try:
        client.agent_engines.generate_memories(
            name=VERTEX_AGENT_ENGINE_NAME,
            direct_contents_source={"events": events},
            scope={"user_id": user_id},
            config={"wait_for_completion": wait},
        )
    except Exception as e:
        log.warning("vertex_memory_bank_generate_failed", extra={"error": str(e)[:300]})


def format_vertex_memories(facts: list[str]) -> str:
    if not facts:
        return ""
    return "Vertex Memory Bank (cross-session)\n" + "\n".join(f"- {f}" for f in facts)
