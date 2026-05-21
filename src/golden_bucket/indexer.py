"""Build embedding index for Golden Trios (for GCS + optional Vertex upload)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.golden_bucket.embed import embed_texts
from src.golden_bucket.models import Trio
from src.settings import GEMINI_EMBEDDING_MODEL, GOLDEN_INDEX_CACHE, GOLDEN_TRIOS_PATH


def load_trios(path: Path | None = None) -> list[Trio]:
    p = path or GOLDEN_TRIOS_PATH
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [Trio.from_dict(item) for item in raw]


def trio_document(trio: Trio) -> str:
    return (
        f"Question: {trio.question}\n"
        f"SQL: {trio.sql}\n"
        f"Report: {trio.report}"
    )


def build_index(trios: list[Trio] | None = None) -> dict[str, Any]:
    """Create embeddings index payload."""
    trios = trios or load_trios()
    docs = [trio_document(t) for t in trios]
    vectors = embed_texts(docs)
    items = []
    for trio, vec in zip(trios, vectors):
        items.append({**trio.to_dict(), "embedding": vec})
    return {
        "version": "1",
        "embedding_model": GEMINI_EMBEDDING_MODEL,
        "count": len(items),
        "items": items,
    }


def write_index(path: Path | None = None, trios: list[Trio] | None = None) -> Path:
    out = path or GOLDEN_INDEX_CACHE
    payload = build_index(trios)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def export_vertex_jsonl(index_path: Path, jsonl_path: Path) -> Path:
    """Export index for Vertex AI Vector Search upsert (JSONL format)."""
    data = json.loads(index_path.read_text(encoding="utf-8"))
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with jsonl_path.open("w", encoding="utf-8") as f:
        for item in data["items"]:
            line = {
                "id": item["id"],
                "embedding": item["embedding"],
                "question": item["question"],
                "sql": item["sql"],
                "report": item["report"],
            }
            f.write(json.dumps(line) + "\n")
    return jsonl_path
