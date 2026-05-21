"""LangSmith tracing for LangGraph / LangChain runs (traces, evals, hallucination review)."""

from __future__ import annotations

import os
from typing import Any

_configured = False


def _env_bool(name: str) -> bool:
    return os.getenv(name, "false").lower() in ("true", "1", "yes")


def _langsmith_api_key() -> str:
    return (os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY") or "").strip()


def _langsmith_project() -> str:
    return os.getenv("LANGSMITH_PROJECT") or os.getenv("LANGCHAIN_PROJECT") or "retail-data-agent"


def configure_langsmith() -> bool:
    """
    Enable LangSmith auto-tracing for all LangChain/LangGraph invocations.

    Set in .env:
      LANGSMITH_TRACING=true
      LANGSMITH_API_KEY=lsv2_...
      LANGSMITH_PROJECT=retail-data-agent
    """
    global _configured
    api_key = _langsmith_api_key()
    tracing = _env_bool("LANGSMITH_TRACING") or _env_bool("LANGCHAIN_TRACING_V2")
    project = _langsmith_project()

    if _configured:
        return tracing and bool(api_key)

    if not tracing or not api_key:
        return False

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = api_key
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = api_key
    os.environ["LANGSMITH_PROJECT"] = project
    os.environ["LANGCHAIN_PROJECT"] = project
    endpoint = os.getenv("LANGSMITH_ENDPOINT", "").strip()
    if endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = endpoint

    _configured = True
    return True


def langsmith_enabled() -> bool:
    return configure_langsmith()


def run_config_extras(
    *,
    trace_id: str = "",
    user_id: str = "",
    thread_id: str = "",
    question: str = "",
    engine: str = "",
) -> dict[str, Any]:
    """Metadata attached to each graph/agent invoke (visible in LangSmith)."""
    tags = ["retail-agent"]
    if engine:
        tags.append(engine)
    if user_id:
        tags.append(f"user:{user_id}")
    return {
        "run_name": "retail_analytics_turn",
        "tags": tags,
        "metadata": {
            "trace_id": trace_id,
            "user_id": user_id,
            "thread_id": thread_id,
            "question_preview": (question or "")[:200],
            "engine": engine,
        },
    }
