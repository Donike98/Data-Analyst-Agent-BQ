"""Vertex AI Vector Search batch deploy / index update (production ops)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.settings import (
    GOLDEN_INDEX_VERTEX_JSONL,
    GOLDEN_INTERACTIONS_VERTEX_JSONL,
    GCS_GOLDEN_BUCKET,
    ROOT,
    VERTEX_AI_LOCATION,
    VERTEX_GCP_PROJECT,
    VERTEX_GCS_BUCKET,
    VERTEX_INTERACTIONS_INDEX_ID,
    VERTEX_TRIOS_INDEX_ID,
)

CONFIG_DIR = ROOT / "config" / "vertex"
DEPLOY_PREFIX = "vertex-deploy"
EMBED_DIM = 3072


def gcloud_available() -> bool:
    return shutil.which("gcloud") is not None


def vertex_jsonl_ready() -> tuple[bool, str]:
    missing = []
    if not GOLDEN_INDEX_VERTEX_JSONL.is_file():
        missing.append(str(GOLDEN_INDEX_VERTEX_JSONL))
    if not GOLDEN_INTERACTIONS_VERTEX_JSONL.is_file():
        missing.append(str(GOLDEN_INTERACTIONS_VERTEX_JSONL))
    if missing:
        return False, f"Missing JSONL (run sync first): {', '.join(missing)}"
    return True, "ok"


def _run(cmd: list[str], *, timeout: int | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        check=False,
        text=True,
        capture_output=True,
        cwd=str(ROOT),
        timeout=timeout,
    )


def export_clean_jsonl(source: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with source.open(encoding="utf-8") as fin, dest.open("w", encoding="utf-8") as fout:
        for line in fin:
            row = json.loads(line)
            fout.write(json.dumps({"id": row["id"], "embedding": row["embedding"]}) + "\n")


def write_index_metadata(path: Path, contents_uri: str) -> None:
    payload = {
        "contentsDeltaUri": contents_uri,
        "config": {
            "dimensions": EMBED_DIM,
            "approximateNeighborsCount": 10,
            "distanceMeasureType": "COSINE_DISTANCE",
            "shardSize": "SHARD_SIZE_SMALL",
            "algorithm_config": {
                "treeAhConfig": {
                    "leafNodeEmbeddingCount": 10,
                    "leafNodesToSearchPercent": 20,
                }
            },
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def upload_deploy_jsonl(local: Path, gcs_dir: str, bucket: str) -> str:
    uri = f"gs://{bucket}/{DEPLOY_PREFIX}/{gcs_dir}/data.json"
    proc = _run(["gcloud", "storage", "cp", str(local), uri])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "gcloud storage cp failed")
    return f"gs://{bucket}/{DEPLOY_PREFIX}/{gcs_dir}/"


def update_vertex_index(
    index_id: str,
    *,
    metadata_file: Path,
    project: str,
    region: str,
) -> dict[str, Any]:
    """Rebuild index from new GCS contentsDeltaUri (weekly batch)."""
    proc = _run(
        [
            "gcloud",
            "ai",
            "indexes",
            "update",
            index_id,
            f"--metadata-file={metadata_file}",
            f"--region={region}",
            f"--project={project}",
            "--format=json",
        ],
        timeout=7200,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "index update failed")[:2000])
    try:
        return json.loads(proc.stdout) if proc.stdout.strip() else {"raw": proc.stdout[:500]}
    except json.JSONDecodeError:
        return {"raw": proc.stdout[:500]}


def run_vertex_index_update() -> dict[str, Any]:
    """
    Update existing Vertex indexes (recommended weekly path).
    Requires VERTEX_TRIOS_INDEX_ID + VERTEX_INTERACTIONS_INDEX_ID in .env.
    """
    if not gcloud_available():
        raise RuntimeError("gcloud CLI not found")
    if not VERTEX_GCP_PROJECT:
        raise RuntimeError("Set VERTEX_GCP_PROJECT or BQ_PROJECT_ID")
    bucket = VERTEX_GCS_BUCKET or GCS_GOLDEN_BUCKET
    if not bucket:
        raise RuntimeError("Set GCS_GOLDEN_BUCKET or VERTEX_GCS_BUCKET")
    if not VERTEX_TRIOS_INDEX_ID or not VERTEX_INTERACTIONS_INDEX_ID:
        raise RuntimeError(
            "Set VERTEX_TRIOS_INDEX_ID and VERTEX_INTERACTIONS_INDEX_ID for update mode "
            "(see docs/SETUP.md)"
        )

    ready, msg = vertex_jsonl_ready()
    if not ready:
        raise RuntimeError(msg)

    trios_clean = ROOT / "data" / ".cache" / "vertex_deploy_trios.jsonl"
    inter_clean = ROOT / "data" / ".cache" / "vertex_deploy_interactions.jsonl"
    export_clean_jsonl(GOLDEN_INDEX_VERTEX_JSONL, trios_clean)
    export_clean_jsonl(GOLDEN_INTERACTIONS_VERTEX_JSONL, inter_clean)

    trios_uri = upload_deploy_jsonl(trios_clean, "trios", bucket)
    inter_uri = upload_deploy_jsonl(inter_clean, "interactions", bucket)

    trios_meta = CONFIG_DIR / "trios_index_metadata.json"
    inter_meta = CONFIG_DIR / "interactions_index_metadata.json"
    write_index_metadata(trios_meta, trios_uri)
    write_index_metadata(inter_meta, inter_uri)

    trios_op = update_vertex_index(
        VERTEX_TRIOS_INDEX_ID,
        metadata_file=trios_meta,
        project=VERTEX_GCP_PROJECT,
        region=VERTEX_AI_LOCATION,
    )
    inter_op = update_vertex_index(
        VERTEX_INTERACTIONS_INDEX_ID,
        metadata_file=inter_meta,
        project=VERTEX_GCP_PROJECT,
        region=VERTEX_AI_LOCATION,
    )
    return {
        "mode": "update",
        "trios_uri": trios_uri,
        "interactions_uri": inter_uri,
        "trios_index_id": VERTEX_TRIOS_INDEX_ID,
        "interactions_index_id": VERTEX_INTERACTIONS_INDEX_ID,
        "trios_operation": trios_op,
        "interactions_operation": inter_op,
        "note": "Index rebuild runs on Vertex (often 20–60 min). Endpoint unchanged.",
    }


def run_vertex_full_deploy(*, skip_endpoint: bool = True) -> dict[str, Any]:
    """Create new indexes via scripts/deploy_vertex_search.py (first-time / disaster recovery)."""
    cmd = [sys.executable, str(ROOT / "scripts" / "deploy_vertex_search.py")]
    if skip_endpoint:
        cmd.append("--skip-deploy")
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT), timeout=7200)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "vertex deploy failed")[:2000])
    return {
        "mode": "full_create",
        "skip_endpoint": skip_endpoint,
        "stdout_tail": proc.stdout[-3000:],
    }
