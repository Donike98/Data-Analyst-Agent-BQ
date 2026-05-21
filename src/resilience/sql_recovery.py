"""Recover when the LLM prints SQL instead of calling execute_sql_query (common with Ollama)."""

from __future__ import annotations

import json
import re

from src.llm import extract_sql

_PROSE_SELECT = re.compile(
    r"(SELECT\b[\s\S]+?)(?=\n\s*\n|This query will|Based on the analysis|I hope this helps|$)",
    re.IGNORECASE,
)


def _looks_like_raw_sql_json(text: str) -> bool:
    t = text.strip()
    if not t.startswith("{"):
        return False
    try:
        data = json.loads(t)
    except json.JSONDecodeError:
        return bool(re.search(r'["\']sql["\']\s*:', t, re.I))
    return isinstance(data, dict) and "sql" in data and len(data) <= 3


def _candidate_sql_from_text(text: str) -> str | None:
    if _looks_like_raw_sql_json(text):
        return extract_sql(text)
    if "```" in text:
        try:
            sql = extract_sql(text)
            if re.search(r"\bSELECT\b", sql, re.I) and re.search(r"\bFROM\b", sql, re.I):
                return sql
        except Exception:
            pass
    match = _PROSE_SELECT.search(text)
    if match:
        return match.group(1).strip()
    return None


def _run_sql_to_report(
    sql: str,
    *,
    note: str,
    question: str = "",
    analyst_hint: str = "",
) -> str | None:
    try:
        from src.safety.pii import mask_dataframe, sanitize_sql
        from src.settings import MANAGER_ID
        from src.tools.bq_tool import BigQueryTool
        from src.user_prefs import load_prefs
        from src.visualization.charts import save_result_chart

        sql, _ = sanitize_sql(sql)
        df = mask_dataframe(BigQueryTool().execute(sql))
        if df.empty:
            return "Query ran but returned 0 rows."

        table = BigQueryTool().dataframe_summary(df)
        prefs = load_prefs(MANAGER_ID)
        chart_file = save_result_chart(
            df,
            trace_id="recovery",
            title=question[:80] or "Query results",
            output_format=prefs.get("output_format", ""),
        )
        parts = [note, ""]
        if question:
            parts.extend([f"## {question}", ""])
        if analyst_hint:
            parts.extend(["### Analyst pattern (golden trio)", analyst_hint.strip(), ""])
        parts.extend(["### Results", "", table])
        if chart_file:
            parts.append(f"\n**Chart:** `{chart_file}`")
        return "\n".join(parts)
    except Exception:
        return None


def recover_sql_from_model_text(text: str) -> str | None:
    """Run BigQuery if the model answer contains executable SQL but skipped tools."""
    sql = _candidate_sql_from_text(text)
    if not sql or not re.search(r"\bFROM\b", sql, re.I):
        return None
    return _run_sql_to_report(
        sql,
        note=(
            "**Note:** The model described SQL without calling BigQuery tools; "
            "the query was executed automatically."
        ),
    )


def recover_from_golden_trio(question: str) -> str | None:
    """When the LLM skips tools (Ollama), run the top golden trio SQL and return a real report."""
    from src.golden_bucket import get_golden_retriever

    hits = get_golden_retriever().retrieve(question, k=1)
    if not hits:
        return None
    hit = hits[0]
    sql = (hit.get("sql") or "").strip()
    if not sql or not re.search(r"\bSELECT\b", sql, re.I):
        return None
    report_hint = (hit.get("report") or "").strip()
    trio_id = hit.get("id", "")
    note = (
        "**Note:** Chat model did not call `execute_sql_query` (common with Ollama). "
        f"Ran golden analyst SQL (`{trio_id}`) against BigQuery automatically."
    )
    return _run_sql_to_report(
        sql,
        note=note,
        question=question.strip(),
        analyst_hint=report_hint[:600] if report_hint else "",
    )
