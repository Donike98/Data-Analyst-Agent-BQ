"""BigQuery tools for Deep Agents (text-to-SQL pattern)."""

from functools import lru_cache
from time import perf_counter

from langchain_core.tools import tool

from src.golden_bucket import get_golden_retriever
from src.golden_bucket.interactions_vertex import search_past_interactions_text
from src.observability import log_event
from src.safety.intent import classify_intent
from src.safety.pii import mask_dataframe, sanitize_sql
from src.settings import DATASET, MANAGER_ID, TABLES
from src.user_prefs import load_prefs
from src.resilience.sql_retry import classify_query_failure, retry_hint
from src.settings import MAX_SQL_ATTEMPTS
from src.visualization.charts import save_result_chart
from src.tools.bq_tool import BigQueryTool


@lru_cache(maxsize=1)
def _bq() -> BigQueryTool:
    return BigQueryTool()


@tool
def list_tables() -> str:
    """List the main BigQuery tables in the retail ecommerce dataset."""
    lines = [f"Dataset: {DATASET}", "Tables:"]
    for t in TABLES:
        lines.append(f"  - {t}")
    return "\n".join(lines)


@tool
def get_schema(table_names: str = "") -> str:
    """Get schema for one or more tables (comma-separated: orders, order_items, products, users)."""
    bq = _bq()
    names = [n.strip() for n in table_names.split(",") if n.strip()] or list(TABLES)
    parts = [bq.load_schema_hints(), ""]
    for name in names:
        if name in TABLES:
            try:
                fields = bq.runner.get_table_schema(name)
                cols = ", ".join(f"{f['name']} ({f['type']})" for f in fields)
                parts.append(f"{DATASET}.{name}: {cols}")
            except Exception as e:
                parts.append(f"{name}: error — {e}")
    return "\n".join(parts)


@tool
def search_golden_examples(question: str) -> str:
    """Search analyst examples (question → SQL → report patterns) similar to the user question."""
    retriever = get_golden_retriever()
    hits = retriever.retrieve(question, k=3)
    log_event(
        "golden_examples_retrieved",
        question=question[:200],
        result_count=len(hits),
        trio_ids=[h.get("id", "") for h in hits],
    )
    return retriever.format_for_prompt(hits)


@tool
def execute_sql_query(sql: str) -> str:
    """Execute a read-only BigQuery SELECT. Returns markdown table or error message."""
    start = perf_counter()
    intent = classify_intent(sql)
    if intent == "reject":
        log_event("sql_query_blocked", reason=intent, sql_preview=sql[:300])
        return "BLOCKED: Only read-only analytics SELECT queries are allowed."

    try:
        sanitize_sql(sql)
        df = _bq().execute(sql)
        masked = mask_dataframe(df)
        latency_ms = round((perf_counter() - start) * 1000, 2)
        log_event(
            "sql_query_succeeded",
            sql_preview=sql[:300],
            row_count=len(masked),
            latency_ms=latency_ms,
        )
        if masked.empty:
            hint = retry_hint("empty", attempt=1, max_attempts=MAX_SQL_ATTEMPTS)
            return f"Query succeeded but returned 0 rows. {hint}"
        table = _bq().dataframe_summary(masked)
        prefs = load_prefs(MANAGER_ID)
        chart_file = save_result_chart(
            masked,
            trace_id="deep",
            title="Query results",
            output_format=prefs.get("output_format", ""),
        )
        if chart_file:
            return f"{table}\n\n**Chart:** `{chart_file}`"
        return table
    except ValueError as e:
        msg = str(e)
        log_event(
            "sql_query_blocked",
            reason="sql_policy",
            sql_preview=sql[:300],
            error=msg[:300],
        )
        return f"SQL policy: {msg}\nFix the query (fully qualified dataset) and retry."
    except Exception as e:
        latency_ms = round((perf_counter() - start) * 1000, 2)
        err = str(e)
        kind = classify_query_failure(err, 0)
        log_event(
            "sql_query_failed",
            sql_preview=sql[:300],
            latency_ms=latency_ms,
            failure_kind=kind,
            error=err[:300],
        )
        hint = retry_hint(kind, attempt=1, max_attempts=MAX_SQL_ATTEMPTS)
        return f"SQL error: {err}\n{hint}"


@tool
def search_past_interactions(question: str) -> str:
    """Search similar past successful Q&A from this deployment (Vertex or GCS cache)."""
    result = search_past_interactions_text(question, k=3)
    log_event("past_interactions_retrieved", question=question[:200])
    return result


RETAIL_SQL_TOOLS = [
    list_tables,
    get_schema,
    search_golden_examples,
    search_past_interactions,
    execute_sql_query,
]
