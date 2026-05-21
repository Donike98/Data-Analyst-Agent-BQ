"""Resolve Vertex neighbor IDs to full trio/interaction records from local/GCS cache."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.settings import (
    GOLDEN_INDEX_CACHE,
    GOLDEN_INTERACTIONS_CACHE,
    VERTEX_AI_LOCATION,
    VERTEX_GCP_PROJECT,
)


def init_vertex_ai() -> None:
    """Init Vertex SDK (gRPC avoids REST $alt encoding bug on find_neighbors)."""
    from google.cloud import aiplatform

    kwargs: dict = {"location": VERTEX_AI_LOCATION, "api_transport": "grpc"}
    if VERTEX_GCP_PROJECT:
        kwargs["project"] = VERTEX_GCP_PROJECT
    aiplatform.init(**kwargs)


@lru_cache(maxsize=2)
def _load_lookup(cache_path: str) -> dict[str, dict[str, Any]]:
    path = Path(cache_path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in data.get("items", [])}


def enrich_vertex_hit(hit: dict[str, Any], *, kind: str = "trio") -> dict[str, Any]:
    if hit.get("question"):
        return hit
    cache = GOLDEN_INDEX_CACHE if kind == "trio" else GOLDEN_INTERACTIONS_CACHE
    item = _load_lookup(str(cache)).get(hit.get("id", ""))
    if not item:
        return hit
    if kind == "trio":
        return {
            **hit,
            "question": item.get("question", ""),
            "sql": item.get("sql", ""),
            "report": item.get("report", ""),
        }
    return {
        **hit,
        "question": item.get("question", ""),
        "answer": item.get("answer", ""),
    }
