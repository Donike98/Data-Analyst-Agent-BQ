"""Google Cloud Storage layer for Golden Bucket (data lake for Trios)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.settings import (
    GCS_GOLDEN_BUCKET,
    GCS_GOLDEN_PREFIX,
    GOLDEN_INDEX_BLOB,
    GOLDEN_INTERACTIONS_BLOB,
    GOLDEN_INTERACTIONS_INDEX_BLOB,
    GOLDEN_TRIOS_BLOB,
    GOLDEN_VERTEX_JSONL_BLOB,
)


def _client():
    from google.cloud import storage

    return storage.Client()


def _blob_path(name: str) -> str:
    return f"{GCS_GOLDEN_PREFIX.rstrip('/')}/{name}"


def upload_file(local_path: Path, blob_name: str, *, content_type: str = "application/json") -> str:
    """Upload a local file to the golden bucket. Returns gs:// URI."""
    if not GCS_GOLDEN_BUCKET:
        raise ValueError("GCS_GOLDEN_BUCKET is not set in .env")
    client = _client()
    bucket = client.bucket(GCS_GOLDEN_BUCKET)
    blob = bucket.blob(_blob_path(blob_name))
    blob.upload_from_filename(str(local_path), content_type=content_type)
    return f"gs://{GCS_GOLDEN_BUCKET}/{blob.name}"


def upload_json(local_path: Path, blob_name: str) -> str:
    return upload_file(local_path, blob_name, content_type="application/json")


def download_json(blob_name: str, local_path: Path) -> Path:
    """Download JSON from GCS to local path."""
    if not GCS_GOLDEN_BUCKET:
        raise ValueError("GCS_GOLDEN_BUCKET is not set in .env")
    client = _client()
    bucket = client.bucket(GCS_GOLDEN_BUCKET)
    blob = bucket.blob(_blob_path(blob_name))
    if not blob.exists():
        raise FileNotFoundError(
            f"gs://{GCS_GOLDEN_BUCKET}/{blob.name} not found. Run: python scripts/golden_bucket_sync.py"
        )
    local_path.parent.mkdir(parents=True, exist_ok=True)
    blob.download_to_filename(str(local_path))
    return local_path


def load_trios_from_gcs() -> list[dict[str, Any]]:
    """Load trios JSON directly from GCS (in-memory)."""
    if not GCS_GOLDEN_BUCKET:
        raise ValueError("GCS_GOLDEN_BUCKET is not set in .env")
    client = _client()
    bucket = client.bucket(GCS_GOLDEN_BUCKET)
    blob = bucket.blob(_blob_path(GOLDEN_TRIOS_BLOB))
    raw = blob.download_as_text(encoding="utf-8")
    return json.loads(raw)


def upload_trios_file(local_trios: Path) -> str:
    return upload_json(local_trios, GOLDEN_TRIOS_BLOB)


def upload_index_file(local_index: Path) -> str:
    return upload_json(local_index, GOLDEN_INDEX_BLOB)


def download_index_cache(cache_path: Path) -> Path:
    return download_json(GOLDEN_INDEX_BLOB, cache_path)


def upload_vertex_jsonl(local_path: Path) -> str:
    return upload_file(local_path, GOLDEN_VERTEX_JSONL_BLOB, content_type="application/x-ndjson")


def upload_interactions_index(local_path: Path) -> str:
    return upload_json(local_path, GOLDEN_INTERACTIONS_INDEX_BLOB)


def upload_interactions_vertex_jsonl(local_path: Path) -> str:
    return upload_file(
        local_path, GOLDEN_INTERACTIONS_BLOB, content_type="application/x-ndjson"
    )


def download_interactions_cache(cache_path: Path) -> Path:
    return download_json(GOLDEN_INTERACTIONS_INDEX_BLOB, cache_path)
