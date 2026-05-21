"""Vertex Vector Search for past interactions (separate deployed index)."""

from __future__ import annotations

from typing import Any

from src.golden_bucket.embed import embed_query
from src.golden_bucket.interactions import (
    format_interactions_for_prompt,
    retrieve_interactions_local,
)
from src.golden_bucket.vertex_lookup import enrich_vertex_hit, init_vertex_ai
from src.settings import (
    INTERACTIONS_SEARCH_MODE,
    VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID,
    VERTEX_INTERACTIONS_INDEX_ENDPOINT,
)


def is_interactions_vertex_configured() -> bool:
    return bool(VERTEX_INTERACTIONS_INDEX_ENDPOINT and VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID)


def retrieve_past_interactions(question: str, *, k: int = 3) -> list[dict[str, Any]]:
    if INTERACTIONS_SEARCH_MODE == "vertex" and is_interactions_vertex_configured():
        try:
            return _retrieve_from_vertex(question, k=k)
        except Exception:
            pass
    if INTERACTIONS_SEARCH_MODE in ("gcs", "local", "vertex"):
        return retrieve_interactions_local(question, k=k)
    return []


def _retrieve_from_vertex(question: str, *, k: int) -> list[dict[str, Any]]:
    from google.cloud import aiplatform

    init_vertex_ai()
    endpoint = aiplatform.MatchingEngineIndexEndpoint(
        index_endpoint_name=VERTEX_INTERACTIONS_INDEX_ENDPOINT
    )
    query_vec = embed_query(question)
    neighbors = endpoint.find_neighbors(
        deployed_index_id=VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID,
        queries=[query_vec],
        num_neighbors=k,
    )
    out: list[dict[str, Any]] = []
    for group in neighbors:
        for neighbor in group:
            hit = enrich_vertex_hit(
                {
                    "id": neighbor.id,
                    "question": "",
                    "answer": "",
                    "distance": neighbor.distance,
                },
                kind="interaction",
            )
            out.append(hit)
    return out[:k]


def search_past_interactions_text(question: str, *, k: int = 3) -> str:
    hits = retrieve_past_interactions(question, k=k)
    return format_interactions_for_prompt(hits)
