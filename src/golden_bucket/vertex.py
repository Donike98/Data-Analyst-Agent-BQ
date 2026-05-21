"""Optional Vertex AI Vector Search for Golden Bucket (production)."""

from __future__ import annotations

from typing import Any

from src.golden_bucket.embed import embed_query
from src.golden_bucket.vertex_lookup import enrich_vertex_hit, init_vertex_ai
from src.settings import VERTEX_DEPLOYED_INDEX_ID, VERTEX_INDEX_ENDPOINT


def is_vertex_configured() -> bool:
    return bool(VERTEX_INDEX_ENDPOINT and VERTEX_DEPLOYED_INDEX_ID)


def retrieve_from_vertex(question: str, k: int = 3) -> list[dict[str, Any]]:
    """Query deployed Vertex Vector Search index."""
    if not is_vertex_configured():
        raise ValueError(
            "Vertex Vector Search not configured. Set VERTEX_INDEX_ENDPOINT and "
            "VERTEX_DEPLOYED_INDEX_ID in .env. See docs/SETUP.md."
        )
    from google.cloud import aiplatform

    init_vertex_ai()
    endpoint = aiplatform.MatchingEngineIndexEndpoint(
        index_endpoint_name=VERTEX_INDEX_ENDPOINT
    )
    query_vec = embed_query(question)
    neighbors = endpoint.find_neighbors(
        deployed_index_id=VERTEX_DEPLOYED_INDEX_ID,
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
                    "sql": "",
                    "report": "",
                    "distance": neighbor.distance,
                },
                kind="trio",
            )
            out.append(hit)
    return out[:k]
