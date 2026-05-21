#!/usr/bin/env python3
"""
Provision Vertex AI Agent Engine for Memory Bank and print .env lines.

Prerequisites:
  gcloud auth application-default login
  Vertex AI API enabled on project

Usage:
  python scripts/setup_vertex_memory_bank.py
  python scripts/setup_vertex_memory_bank.py --list-existing
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup Vertex AI Memory Bank")
    parser.add_argument(
        "--list-existing",
        action="store_true",
        help="List existing Agent Engines (reasoning engines)",
    )
    parser.add_argument(
        "--create",
        action="store_true",
        help="Create a new Agent Engine (skip if you reuse an existing one)",
    )
    args = parser.parse_args()

    from src.settings import VERTEX_AI_LOCATION, VERTEX_GCP_PROJECT

    project = VERTEX_GCP_PROJECT
    if not project:
        print("Set VERTEX_GCP_PROJECT or BQ_PROJECT_ID in .env")
        sys.exit(1)

    import vertexai

    client = vertexai.Client(project=project, location=VERTEX_AI_LOCATION)

    if args.list_existing or not args.create:
        print("Existing Agent Engines (use api_resource.name in VERTEX_AGENT_ENGINE_NAME):\n")
        try:
            for eng in client.agent_engines.list():
                name = getattr(eng, "api_resource", eng)
                resource = getattr(name, "name", str(eng))
                display = getattr(name, "display_name", "") or getattr(eng, "display_name", "")
                print(f"  {resource}")
                if display:
                    print(f"    display_name: {display}")
        except Exception as e:
            print(f"  (list failed: {e})")
        print()

    if not args.create:
        print("To create a new engine:")
        print("  python scripts/setup_vertex_memory_bank.py --create")
        print("\nAdd to .env:")
        print("MEMORY_LONG_TERM_MODE=vertex_memory_bank")
        print("VERTEX_AGENT_ENGINE_NAME=projects/.../locations/.../reasoningEngines/...")
        return

    print(f"Creating Agent Engine in {project} / {VERTEX_AI_LOCATION} ...")
    op = client.agent_engines.create()
    resource = op.api_resource.name
    print(f"\nCreated:\n  {resource}\n")

    snippet = ROOT / "config" / "vertex" / "memory_bank.env.snippet"
    snippet.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Vertex AI Memory Bank (long-term user memory)",
        f"MEMORY_LONG_TERM_MODE=vertex_memory_bank",
        f"VERTEX_AGENT_ENGINE_NAME={resource}",
        f"VERTEX_GCP_PROJECT={project}",
        f"VERTEX_AI_LOCATION={VERTEX_AI_LOCATION}",
        "MEMORY_BANK_TOP_K=10",
        "",
        "# Short-term session: keep Postgres checkpointer",
        "MEMORY_CHECKPOINTER=postgres",
        "",
    ]
    snippet.write_text("\n".join(lines), encoding="utf-8")
    print("Saved snippet → config/vertex/memory_bank.env.snippet")
    print("Merge those lines into your .env, then restart CLI/API.")


if __name__ == "__main__":
    main()
