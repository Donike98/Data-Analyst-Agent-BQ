#!/usr/bin/env python3
"""
Deploy Vertex AI Vector Search indexes (trios + interactions) from GCS JSONL.

Requires: billing enabled, gcloud auth, files already in GCS from sync scripts.

Usage:
  python scripts/deploy_vertex_search.py
  python scripts/deploy_vertex_search.py --skip-deploy   # create indexes only (cheaper test)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from src.ops.vertex_deploy import (
    CONFIG_DIR,
    DEPLOY_PREFIX,
    EMBED_DIM,
    export_clean_jsonl,
    upload_deploy_jsonl,
    write_index_metadata,
)
from src.settings import (
    VERTEX_AI_LOCATION,
    VERTEX_GCP_PROJECT,
    VERTEX_GCS_BUCKET,
)

PROJECT = VERTEX_GCP_PROJECT or ""
REGION = VERTEX_AI_LOCATION
BUCKET = VERTEX_GCS_BUCKET or ""


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    print("$", " ".join(cmd))
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def wait_operation(op_name: str) -> None:
    print(f"Waiting for operation {op_name} ...")
    for _ in range(120):
        proc = run(
            ["gcloud", "ai", "operations", "describe", op_name, f"--region={REGION}", f"--project={PROJECT}"],
            check=False,
        )
        if "done: true" in proc.stdout.lower() or '"done": true' in proc.stdout:
            if "error" in proc.stdout.lower():
                print(proc.stdout)
                raise RuntimeError(f"Operation failed: {op_name}")
            print("Done.")
            return
        time.sleep(30)
    raise TimeoutError(op_name)


def create_index(display_name: str, metadata_file: Path) -> str:
    proc = run(
        [
            "gcloud",
            "ai",
            "indexes",
            "create",
            f"--display-name={display_name}",
            f"--metadata-file={metadata_file}",
            f"--region={REGION}",
            f"--project={PROJECT}",
            "--format=value(name)",
        ]
    )
    index_name = proc.stdout.strip()
    op = index_name.split("/")[-3] if "/operations/" in index_name else None
    if "operations" in index_name:
        wait_operation(index_name.split("/")[-1])
        # re-list to get index id
        proc2 = run(
            [
                "gcloud",
                "ai",
                "indexes",
                "list",
                f"--region={REGION}",
                f"--project={PROJECT}",
                f"--filter=displayName:{display_name}",
                "--format=value(name)",
            ]
        )
        return proc2.stdout.strip().split("\n")[0]
    return index_name


def get_or_create_endpoint() -> str:
    proc = run(
        [
            "gcloud",
            "ai",
            "index-endpoints",
            "list",
            f"--region={REGION}",
            f"--project={PROJECT}",
            "--filter=displayName:retail-vs-endpoint",
            "--format=value(name)",
        ],
        check=False,
    )
    if proc.stdout.strip():
        return proc.stdout.strip().split("\n")[0]
    proc = run(
        [
            "gcloud",
            "ai",
            "index-endpoints",
            "create",
            "--display-name=retail-vs-endpoint",
            f"--region={REGION}",
            f"--project={PROJECT}",
            "--format=value(name)",
        ]
    )
    return proc.stdout.strip()


def deploy_index(endpoint: str, index: str, deployed_id: str, display: str) -> None:
    endpoint_id = endpoint.split("/")[-1]
    index_id = index.split("/")[-1]
    proc = run(
        [
            "gcloud",
            "ai",
            "index-endpoints",
            "deploy-index",
            endpoint_id,
            f"--deployed-index-id={deployed_id}",
            f"--display-name={display}",
            f"--index={index_id}",
            "--min-replica-count=1",
            "--max-replica-count=1",
            f"--region={REGION}",
            f"--project={PROJECT}",
            "--format=value(name)",
        ]
    )
    op = proc.stdout.strip()
    if op:
        wait_operation(op.split("/")[-1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-deploy", action="store_true", help="Create indexes only, no endpoint deploy")
    args = parser.parse_args()

    from src.settings import GOLDEN_INDEX_VERTEX_JSONL, GOLDEN_INTERACTIONS_VERTEX_JSONL

    run(["gcloud", "services", "enable", "aiplatform.googleapis.com", f"--project={PROJECT}"], check=False)

    trios_clean = ROOT / "data" / ".cache" / "vertex_deploy_trios.jsonl"
    inter_clean = ROOT / "data" / ".cache" / "vertex_deploy_interactions.jsonl"
    export_clean_jsonl(GOLDEN_INDEX_VERTEX_JSONL, trios_clean)
    export_clean_jsonl(GOLDEN_INTERACTIONS_VERTEX_JSONL, inter_clean)

    trios_uri = upload_deploy_jsonl(trios_clean, "trios", BUCKET)
    inter_uri = upload_deploy_jsonl(inter_clean, "interactions", BUCKET)
    print(f"Uploaded deploy data: {trios_uri} {inter_uri}")

    trios_meta = CONFIG_DIR / "trios_index_metadata.json"
    inter_meta = CONFIG_DIR / "interactions_index_metadata.json"
    write_index_metadata(trios_meta, trios_uri)
    write_index_metadata(inter_meta, inter_uri)

    print("\n=== Creating trios index (10-30+ min) ===")
    trios_index = create_index("retail-golden-trios", trios_meta)
    print("Trios index:", trios_index)

    print("\n=== Creating interactions index ===")
    inter_index = create_index("retail-interactions", inter_meta)
    print("Interactions index:", inter_index)

    env_lines = [
        f"VERTEX_AI_LOCATION={REGION}",
        f"GOLDEN_BUCKET_MODE=vertex",
        f"INTERACTIONS_SEARCH_MODE=vertex",
        f"VERTEX_INDEX_ENDPOINT=",
        f"VERTEX_DEPLOYED_INDEX_ID=retail_trios",
        f"VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID=retail_interactions",
    ]

    if args.skip_deploy:
        print("\n--skip-deploy: indexes created, endpoint not deployed (no hourly cost).")
        print("Deploy manually in Console or re-run without --skip-deploy")
        return

    print("\n=== Creating / using index endpoint + deploy (INCURS HOURLY COST) ===")
    endpoint = get_or_create_endpoint()
    print("Endpoint:", endpoint)
    env_lines[3] = f"VERTEX_INDEX_ENDPOINT={endpoint}"
    env_lines[4] = f"VERTEX_INTERACTIONS_INDEX_ENDPOINT={endpoint}"

    deploy_index(endpoint, trios_index, "retail_trios", "retail-trios")
    deploy_index(endpoint, inter_index, "retail_interactions", "retail-interactions")

    snippet = ROOT / "config" / "vertex" / "env.snippet"
    snippet.write_text("\n".join(env_lines) + "\n", encoding="utf-8")
    print("\n=== Add to .env ===\n")
    print(snippet.read_text())
    print(f"Saved: {snippet}")


if __name__ == "__main__":
    main()
