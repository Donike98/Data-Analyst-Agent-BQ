"""Deep Agents text-to-SQL harness for retail BigQuery analytics.
"""

from pathlib import Path

from deepagents import HarnessProfile, create_deep_agent
from deepagents.backends import FilesystemBackend
from deepagents.profiles.harness.harness_profiles import register_harness_profile

from src.agent.middleware import build_retail_guardrails
from src.agent.memory import get_checkpointer, get_store
from src.agent.persona import load_persona_block
from src.llm import get_llm
from src.settings import MAX_SQL_ATTEMPTS, ROOT
from src.tools.sql_tools import RETAIL_SQL_TOOLS

# Disable shell/filesystem tools not needed for executive analytics
register_harness_profile(
    "retail-analytics",
    HarnessProfile(
        excluded_tools=frozenset(
            {
                "execute",
            }
        ),
        system_prompt_suffix=(
            "You are a BigQuery data analyst. The planner routes SQL questions to you; "
            "use prefetched context when present, otherwise search_golden_examples / search_past_interactions, "
            "then execute_sql_query. "
            "Follow report-writing: headline, key findings, full table, business interpretation, recommendations. "
            "Write like a production-ready in-house retail analyst. "
            "Do not write methodology sections, step tables, appendices, generic filler, or SQL dumps in the answer. "
            "Mask PII: never output raw emails or phone numbers; use [REDACTED] if present in tool output."
            + "\n\n"
            + load_persona_block()
        ),
    ),
)


def create_retail_deep_agent():
    """Create Deep Agent with memory, skills, BigQuery tools, and persistence."""
    return create_deep_agent(
        model=get_llm(),
        tools=RETAIL_SQL_TOOLS,
        middleware=build_retail_guardrails(),
        memory=[str(ROOT / "AGENTS.md")],
        skills=[str(ROOT / "skills")],
        system_prompt=(
            "You are a data analyst agent specializing in Google BigQuery for retail "
            "executives. An LLM planner already chose the route; you may receive prefetched "
            "golden examples and past Q&A in the user message — use those before calling "
            "search_golden_examples or search_past_interactions again. "
            "For SQL routes: get_schema if needed, execute_sql_query, then report with table + insight. "
            f"You have at most {MAX_SQL_ATTEMPTS} execute_sql_query attempts per question — "
            "read tool feedback and fix SQL; if exhausted, explain clearly without more SQL. "
            "Only call RAG tools when the planner did not prefetch and you still need patterns."
        ),
        backend=FilesystemBackend(root_dir=str(ROOT), virtual_mode=True),
        checkpointer=get_checkpointer(),
        store=get_store(),
        subagents=[],
        name="retail-analytics",
    )
