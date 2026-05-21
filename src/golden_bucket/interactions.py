"""Past interactions index: DB → embeddings → GCS → Vertex Vector Search."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from src.golden_bucket.embed import embed_texts
from src.settings import (
    GEMINI_EMBEDDING_MODEL,
    GOLDEN_INTERACTIONS_CACHE,
    GOLDEN_INTERACTIONS_VERTEX_JSONL,
    GCS_GOLDEN_BUCKET,
    INTERACTIONS_SEARCH_MODE,
)
from src.storage.db import SessionLocal
from src.storage.models import TraceRun


def interaction_document(trace: TraceRun) -> str:
    return (
        f"Question: {trace.question}\n"
        f"Answer: {trace.answer[:4000]}\n"
        f"Intent: {trace.intent} Outcome: {trace.outcome}"
    )


def load_successful_traces(*, limit: int = 500) -> list[TraceRun]:
    db = SessionLocal()
    try:
        stmt = (
            select(TraceRun)
            .where(TraceRun.outcome == "success")
            .order_by(TraceRun.created_at.desc())
            .limit(limit)
        )
        return list(db.scalars(stmt))
    finally:
        db.close()


def build_interactions_index(traces: list[TraceRun] | None = None) -> dict[str, Any]:
    traces = traces if traces is not None else load_successful_traces()
    docs = [interaction_document(t) for t in traces]
    vectors = embed_texts(docs) if docs else []
    items = []
    for trace, vec in zip(traces, vectors):
        items.append(
            {
                "id": trace.trace_id,
                "kind": "interaction",
                "user_id": trace.user_id,
                "thread_id": trace.thread_id,
                "question": trace.question,
                "answer": trace.answer[:4000],
                "intent": trace.intent,
                "outcome": trace.outcome,
                "created_at": trace.created_at.isoformat() if trace.created_at else "",
                "embedding": vec,
            }
        )
    return {
        "version": "1",
        "kind": "interactions",
        "embedding_model": GEMINI_EMBEDDING_MODEL,
        "count": len(items),
        "items": items,
    }


def write_interactions_index(path: Path | None = None) -> Path:
    out = path or GOLDEN_INTERACTIONS_CACHE
    payload = build_interactions_index()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def export_interactions_vertex_jsonl(
    index_path: Path | None = None,
    jsonl_path: Path | None = None,
) -> Path:
    index_path = index_path or GOLDEN_INTERACTIONS_CACHE
    jsonl_path = jsonl_path or GOLDEN_INTERACTIONS_VERTEX_JSONL
    if not index_path.exists():
        write_interactions_index(index_path)
    data = json.loads(index_path.read_text(encoding="utf-8"))
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with jsonl_path.open("w", encoding="utf-8") as f:
        for item in data.get("items", []):
            line = {
                "id": item["id"],
                "embedding": item["embedding"],
                "question": item["question"],
                "answer": item.get("answer", ""),
                "user_id": item.get("user_id", ""),
                "thread_id": item.get("thread_id", ""),
                "kind": "interaction",
            }
            f.write(json.dumps(line) + "\n")
    return jsonl_path


def format_interactions_for_prompt(hits: list[dict[str, Any]]) -> str:
    if not hits:
        return "No similar past interactions found."
    parts = []
    for i, h in enumerate(hits, 1):
        parts.append(
            f"### Past interaction {i} (trace={h.get('id', '')})\n"
            f"Question: {h.get('question', '')}\n"
            f"Previous answer (style reference):\n{h.get('answer', '')[:1500]}\n"
        )
    return "\n".join(parts)


def _ensure_interactions_cache() -> Path:
    path = GOLDEN_INTERACTIONS_CACHE
    if path.exists():
        return path
    if INTERACTIONS_SEARCH_MODE == "gcs" and GCS_GOLDEN_BUCKET:
        try:
            from src.golden_bucket.gcs import download_interactions_cache

            download_interactions_cache(path)
            return path
        except Exception:
            pass
    return path


def sync_interactions(*, upload_gcs: bool | None = None) -> dict[str, Any]:
    """Build interactions index + JSONL; optionally upload to GCS."""
    traces = load_successful_traces()
    if not traces:
        return {"status": "empty", "count": 0}

    index_path = write_interactions_index()
    jsonl_path = export_interactions_vertex_jsonl()
    do_upload = upload_gcs if upload_gcs is not None else bool(GCS_GOLDEN_BUCKET)
    gcs_uris: list[str] = []
    if do_upload and GCS_GOLDEN_BUCKET:
        from src.golden_bucket.gcs import (
            upload_interactions_index,
            upload_interactions_vertex_jsonl,
        )

        gcs_uris.append(upload_interactions_index(index_path))
        gcs_uris.append(upload_interactions_vertex_jsonl(jsonl_path))

    return {
        "status": "ok",
        "count": len(traces),
        "index_path": str(index_path),
        "jsonl_path": str(jsonl_path),
        "gcs_uploaded": bool(gcs_uris),
        "gcs_uris": gcs_uris,
    }


def retrieve_interactions_local(question: str, *, k: int = 3) -> list[dict[str, Any]]:
    """Fallback: cosine search on cached interactions index (local or GCS download)."""
    import math

    from src.golden_bucket.embed import embed_query

    path = _ensure_interactions_cache()
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items", [])
    if not items:
        return []
    q_vec = embed_query(question)

    def cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1
        nb = math.sqrt(sum(y * y for y in b)) or 1
        return dot / (na * nb)

    scored = [(cosine(q_vec, it["embedding"]), it) for it in items]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {
            "id": it["id"],
            "question": it["question"],
            "answer": it.get("answer", ""),
            "distance": 1.0 - s,
        }
        for s, it in scored[:k]
    ]
