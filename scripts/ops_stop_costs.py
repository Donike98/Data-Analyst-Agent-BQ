#!/usr/bin/env python3
"""
Stop ongoing GCP / Docker costs.

  python scripts/ops_stop_costs.py              # all safe steps
  python scripts/ops_stop_costs.py --dry-run    # show only
  python scripts/ops_stop_costs.py --no-vertex  # skip gcloud undeploy
  python scripts/ops_stop_costs.py --no-env     # skip .env dev switch

Restores .env from backup created by this script:
  python scripts/ops_stop_costs.py --restore-env
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

ENV_PATH = ROOT / ".env"
ENV_BACKUP = ROOT / ".env.cost-stop-backup"

# Modes that avoid Vertex endpoint hourly billing
DEV_ENV_PATCHES: dict[str, str] = {
    "GOLDEN_BUCKET_MODE": "gcs",
    "INTERACTIONS_SEARCH_MODE": "local",
    "LEARNING_WORKER_ENABLED": "false",
    "LEARNING_VERTEX_DEPLOY": "false",
    "LANGSMITH_TRACING": "false",
}


def _run(cmd: list[str], *, dry_run: bool) -> int:
    print("$", " ".join(cmd))
    if dry_run:
        return 0
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def stop_docker(*, dry_run: bool) -> None:
    """Stop learning worker + compose stack (API still stoppable separately)."""
    if not shutil.which("docker"):
        print("docker: not installed — skip")
        return
    compose = shutil.which("docker")
    _run(
        ["docker", "compose", "stop", "worker"],
        dry_run=dry_run,
    )
    _run(
        ["docker", "compose", "down", "--remove-orphans"],
        dry_run=dry_run,
    )
    print("docker: worker stopped; compose down (api/postgres/redis stopped if were up)")


def undeploy_vertex(*, dry_run: bool) -> None:
    from src.settings import (
        VERTEX_AI_LOCATION,
        VERTEX_DEPLOYED_INDEX_ID,
        VERTEX_GCP_PROJECT,
        VERTEX_INDEX_ENDPOINT,
        VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID,
    )

    if not shutil.which("gcloud"):
        print("gcloud: not found — undeploy Vertex manually in Console")
        return
    if not VERTEX_INDEX_ENDPOINT:
        print("vertex: no VERTEX_INDEX_ENDPOINT — skip undeploy")
        return

    project = VERTEX_GCP_PROJECT
    if not project:
        print("vertex: set VERTEX_GCP_PROJECT or BQ_PROJECT_ID — skip")
        return

    endpoint_id = VERTEX_INDEX_ENDPOINT.rstrip("/").split("/")[-1]
    region = VERTEX_AI_LOCATION
    deployed_ids = []
    if VERTEX_DEPLOYED_INDEX_ID:
        deployed_ids.append(VERTEX_DEPLOYED_INDEX_ID)
    if (
        VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID
        and VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID not in deployed_ids
    ):
        deployed_ids.append(VERTEX_INTERACTIONS_DEPLOYED_INDEX_ID)

    if not deployed_ids:
        deployed_ids = ["retail_trios", "retail_interactions"]

    for dep_id in deployed_ids:
        rc = _run(
            [
                "gcloud",
                "ai",
                "index-endpoints",
                "undeploy-index",
                endpoint_id,
                f"--deployed-index-id={dep_id}",
                f"--region={region}",
                f"--project={project}",
            ],
            dry_run=dry_run,
        )
        if rc != 0:
            print(f"vertex: undeploy {dep_id} failed or already undeployed (rc={rc})")
        else:
            print(f"vertex: undeployed {dep_id} from endpoint {endpoint_id}")


def patch_env_dev_mode(*, dry_run: bool) -> None:
    if not ENV_PATH.is_file():
        print(f".env: not found at {ENV_PATH}")
        return
    text = ENV_PATH.read_text(encoding="utf-8")
    if not dry_run and not ENV_BACKUP.is_file():
        ENV_BACKUP.write_text(text, encoding="utf-8")
        print(f".env: backup → {ENV_BACKUP.name}")

    lines = text.splitlines()
    seen: set[str] = set()
    out: list[str] = []
    key_re = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")

    for line in lines:
        m = key_re.match(line)
        if m and m.group(1) in DEV_ENV_PATCHES:
            key = m.group(1)
            out.append(f"{key}={DEV_ENV_PATCHES[key]}")
            seen.add(key)
        else:
            out.append(line)

    for key, val in DEV_ENV_PATCHES.items():
        if key not in seen:
            out.append(f"{key}={val}")

    new_text = "\n".join(out)
    if text.endswith("\n") or not out:
        new_text += "\n"

    print(".env dev patches:")
    for k, v in DEV_ENV_PATCHES.items():
        print(f"  {k}={v}")

    if dry_run:
        return
    ENV_PATH.write_text(new_text, encoding="utf-8")
    print(".env: updated (Vertex endpoint no longer used by agent)")


def restore_env() -> None:
    if not ENV_BACKUP.is_file():
        print(f"No backup at {ENV_BACKUP} — nothing to restore")
        sys.exit(1)
    ENV_PATH.write_text(ENV_BACKUP.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Restored .env from {ENV_BACKUP.name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Stop retail-agent costs: Docker worker, Vertex endpoint, dev .env."
    )
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    parser.add_argument("--no-docker", action="store_true")
    parser.add_argument("--no-vertex", action="store_true")
    parser.add_argument("--no-env", action="store_true")
    parser.add_argument(
        "--restore-env",
        action="store_true",
        help="Restore .env from backup made by this script",
    )
    args = parser.parse_args()

    if args.restore_env:
        restore_env()
        return

    dry = args.dry_run
    print("=== Stop costs (dev) ===\n")

    if not args.no_docker:
        stop_docker(dry_run=dry)
    if not args.no_vertex:
        undeploy_vertex(dry_run=dry)
    if not args.no_env:
        patch_env_dev_mode(dry_run=dry)

    print("\n=== Done ===")
    print("Still free/cheap: Ollama CLI, local Postgres.")
    print("BigQuery still bills per query when you ask analytics questions.")
    print("Restore production .env: python scripts/ops_stop_costs.py --restore-env")
    print("Vertex Console: https://console.cloud.google.com/vertex-ai/vector-search")


if __name__ == "__main__":
    main()
