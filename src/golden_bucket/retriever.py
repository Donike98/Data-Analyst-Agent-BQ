"""Golden Bucket retrieval: local → GCS → Vertex Vector Search."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from src.golden_bucket.gcs import download_index_cache, load_trios_from_gcs
from src.golden_bucket.models import Trio
from src.golden_bucket.vertex import is_vertex_configured, retrieve_from_vertex
from src.settings import (
    GOLDEN_BUCKET_MODE,
    GOLDEN_INDEX_CACHE,
    GOLDEN_TRIOS_PATH,
    GCS_GOLDEN_BUCKET,
)


def _tokenize(text: str) -> Counter:
    import re

    return Counter(re.findall(r"[a-z0-9]+", text.lower()))


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class GoldenBucketRetriever:
    """Retrieve analyst Trios (Question → SQL → Report)."""

    def __init__(self, trios_path: Path | None = None) -> None:
        self.trios_path = trios_path or GOLDEN_TRIOS_PATH
        self._mode = self._resolve_mode()
        self._trios: list[Trio] = []
        self._index_items: list[dict[str, Any]] = []
        self._corpus: list[Counter] = []
        self._load()

    def _resolve_mode(self) -> str:
        if GOLDEN_BUCKET_MODE in ("local", "gcs", "vertex"):
            return GOLDEN_BUCKET_MODE
        if GOLDEN_BUCKET_MODE == "postgres":
            import warnings

            warnings.warn(
                "GOLDEN_BUCKET_MODE=postgres is removed; using vertex/gcs/local. "
                "Set GOLDEN_BUCKET_MODE=vertex in .env.",
                stacklevel=2,
            )
            return "vertex" if is_vertex_configured() else ("gcs" if GCS_GOLDEN_BUCKET else "local")
        if GCS_GOLDEN_BUCKET:
            return "gcs"
        return "local"

    def _load(self) -> None:
        if self._mode == "local":
            raw = json.loads(self.trios_path.read_text(encoding="utf-8"))
            self._trios = [Trio.from_dict(x) for x in raw]
            self._corpus = [
                _tokenize(f"{t.question} {t.sql} {t.report}") for t in self._trios
            ]
            return
        if self._mode in ("gcs", "vertex"):
            try:
                if self.trios_path.exists():
                    raw = json.loads(self.trios_path.read_text(encoding="utf-8"))
                else:
                    raw = load_trios_from_gcs()
                self._trios = [Trio.from_dict(x) for x in raw]
            except Exception:
                self._trios = []
            try:
                cache = GOLDEN_INDEX_CACHE
                if not cache.exists() and GCS_GOLDEN_BUCKET:
                    download_index_cache(cache)
                if cache.exists():
                    data = json.loads(cache.read_text(encoding="utf-8"))
                    self._index_items = data.get("items", [])
            except FileNotFoundError:
                self._index_items = []
                if self._trios:
                    self._corpus = [
                        _tokenize(f"{t.question} {t.sql} {t.report}")
                        for t in self._trios
                    ]

    def retrieve(self, question: str, k: int = 3) -> list[dict[str, Any]]:
        if self._mode == "vertex" and is_vertex_configured():
            try:
                return retrieve_from_vertex(question, k=k)
            except Exception:
                pass  # fallback to GCS/local index below

        if self._index_items:
            return self._retrieve_embeddings(question, k)
        return self._retrieve_tokens(question, k)

    def _retrieve_embeddings(self, question: str, k: int) -> list[dict[str, Any]]:
        from src.golden_bucket.embed import embed_query

        q_vec = embed_query(question)
        scored = [
            (_cosine(q_vec, item["embedding"]), item) for item in self._index_items
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for score, item in scored[:k]:
            out.append(
                {
                    "id": item["id"],
                    "question": item["question"],
                    "sql": item["sql"],
                    "report": item["report"],
                    "distance": 1.0 - score,
                }
            )
        return out

    def _retrieve_tokens(self, question: str, k: int) -> list[dict[str, Any]]:
        if not self._trios:
            return []
        q_vec = _tokenize(question)
        scored = []
        for doc, trio in zip(self._corpus, self._trios):
            dot = sum(q_vec[t] * doc.get(t, 0) for t in q_vec)
            qn = math.sqrt(sum(v * v for v in q_vec.values())) or 1
            dn = math.sqrt(sum(v * v for v in doc.values())) or 1
            scored.append((dot / (qn * dn), trio))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "id": t.id,
                "question": t.question,
                "sql": t.sql,
                "report": t.report,
                "distance": 1.0 - s,
            }
            for s, t in scored[:k]
        ]

    def format_for_prompt(self, hits: list[dict[str, Any]]) -> str:
        if not hits:
            return "No similar analyst examples found."
        parts = []
        for i, h in enumerate(hits, 1):
            parts.append(
                f"### Example {i} (id={h['id']})\n"
                f"Question: {h['question']}\n"
                f"Analyst SQL (pattern only — adapt to the user question):\n{h['sql']}\n"
                f"Analyst insight style:\n{h['report']}\n"
            )
        return "\n".join(parts)


def get_golden_retriever() -> GoldenBucketRetriever:
    return GoldenBucketRetriever()
