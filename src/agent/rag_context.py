"""Fetch golden trios / past interactions when the LLM planner requests them."""

from __future__ import annotations

from src.agent.planner import TurnPlan
from src.golden_bucket import get_golden_retriever
from src.golden_bucket.interactions_vertex import search_past_interactions_text


def build_rag_context(question: str, plan: TurnPlan) -> tuple[str, list[str]]:
    """Return (prompt block, trio_ids)."""
    blocks: list[str] = []
    trio_ids: list[str] = []

    if plan.use_golden:
        try:
            hits = get_golden_retriever().retrieve(question, k=3)
            trio_ids = [h.get("id", "") for h in hits if h.get("id")]
            if hits:
                blocks.append(
                    "## Golden analyst examples (planner-selected)\n"
                    + get_golden_retriever().format_for_prompt(hits)
                )
        except Exception:
            pass

    if plan.use_past_interactions:
        try:
            past = search_past_interactions_text(question, k=3)
            if past.strip():
                blocks.append("## Past successful interactions\n" + past)
        except Exception:
            pass

    return ("\n\n".join(blocks), trio_ids)
