#!/usr/bin/env python3
"""Verify LangSmith API key and tracing env."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")


def main() -> None:
    from src.observability.langsmith_setup import configure_langsmith, langsmith_enabled
    from src.settings import LANGSMITH_PROJECT

    if not configure_langsmith():
        print(
            "LangSmith OFF. Set in .env:\n"
            "  LANGSMITH_TRACING=true\n"
            "  LANGSMITH_API_KEY=lsv2_...\n"
            "  LANGSMITH_PROJECT=retail-data-agent"
        )
        sys.exit(1)

    try:
        from langsmith import Client

        client = Client()
        projects = list(client.list_projects(limit=5))
        print(f"LangSmith OK — project={LANGSMITH_PROJECT}")
        print(f"Connected. Sample projects: {[p.name for p in projects[:3]]}")
        print(f"Dashboard: https://smith.langchain.com/o/*/projects/p/{LANGSMITH_PROJECT}")
    except Exception as e:
        print(f"LangSmith configured but API check failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
