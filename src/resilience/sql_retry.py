"""Classify BigQuery tool outcomes and bound SQL retries for Deep Agent turns."""

from __future__ import annotations

from typing import Any

from src.settings import MAX_SQL_ATTEMPTS

RETRYABLE_KINDS = frozenset({"syntax_error", "empty", "unknown_error", "policy"})
SQL_TOOL_NAME = "execute_sql_query"


def classify_query_failure(error: str | None, row_count: int) -> str:
    """Classify BQ outcome: success, syntax_error, empty, or unknown_error."""
    if error:
        lower = error.lower()
        if any(
            token in lower
            for token in (
                "syntax",
                "unexpected",
                "invalid",
                "not found",
                "unrecognized",
                "no matching",
                "cannot access",
            )
        ):
            return "syntax_error"
        return "unknown_error"
    if row_count == 0:
        return "empty"
    return "success"


def parse_sql_tool_result(content: str) -> tuple[str, str | None]:
    """Map execute_sql_query tool text to (kind, detail)."""
    text = (content or "").strip()
    if not text:
        return "unknown_error", "Empty tool response"
    if text.startswith("SQL_RETRY_EXHAUSTED:"):
        return "exhausted", text.removeprefix("SQL_RETRY_EXHAUSTED:").strip()
    if text.startswith("BLOCKED:"):
        return "blocked", text
    if text.startswith("SQL policy:"):
        return "policy", text
    if text.startswith("SQL error:"):
        detail = text.removeprefix("SQL error:").strip()
        return classify_query_failure(detail, 0), detail
    if text.startswith("Query succeeded but returned 0 rows"):
        return "empty", text
    if "|" in text and ("\n|" in text or text.count("|") >= 2):
        return "success", None
    if "**Chart:**" in text:
        return "success", None
    return "success", None


def is_retryable(kind: str) -> bool:
    return kind in RETRYABLE_KINDS


def retry_hint(kind: str, *, attempt: int, max_attempts: int) -> str:
    remaining = max(0, max_attempts - attempt)
    base = {
        "syntax_error": "Fix BigQuery Standard SQL (fully qualified tables, valid functions).",
        "empty": "Broaden filters, widen the date range, or check join keys.",
        "policy": "Use only SELECT on `bigquery-public-data.thelook_ecommerce.*`; no PII columns.",
        "unknown_error": "Simplify the query (fewer joins, smaller date window) and retry.",
    }.get(kind, "")
    if not base:
        return ""
    if remaining <= 0:
        return (
            f"{base} Do not call `{SQL_TOOL_NAME}` again — explain the issue to the user "
            "with practical next steps."
        )
    return f"{base} Attempt {attempt}/{max_attempts} ({remaining} left)."


def retry_message_for_user(attempts: int, last_error: str | None) -> str:
    tail = f"Last issue: {last_error[:200]}" if last_error else ""
    return (
        f"I could not produce a satisfactory answer after {attempts} SQL attempts. {tail} "
        "Try rephrasing your question, narrowing the date range, or asking about "
        "a specific metric (e.g., monthly revenue or top products)."
    ).strip()


def messages_have_sql_retry_exhausted(messages: list[Any]) -> bool:
    for message in messages or []:
        content = getattr(message, "content", None)
        if isinstance(content, str) and "SQL_RETRY_EXHAUSTED" in content:
            return True
    return False


def count_sql_attempts(messages: list[Any]) -> int:
    """Count execute_sql_query tool invocations in a turn's message list."""
    n = 0
    for message in messages or []:
        tool_calls = getattr(message, "tool_calls", None) or []
        for tc in tool_calls:
            name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", "")
            if name == SQL_TOOL_NAME:
                n += 1
    return n


def augment_sql_tool_result(
    content: str,
    *,
    attempt: int,
    max_attempts: int = MAX_SQL_ATTEMPTS,
) -> str:
    """Add classified retry guidance or a hard stop after the cap."""
    kind, detail = parse_sql_tool_result(content)
    if kind == "success":
        return content
    if kind == "exhausted":
        return content
    if kind == "blocked":
        return content

    if attempt >= max_attempts:
        msg = retry_message_for_user(attempt, detail)
        return f"SQL_RETRY_EXHAUSTED: {msg}"

    hint = retry_hint(kind, attempt=attempt, max_attempts=max_attempts)
    if hint and hint not in content:
        return f"{content.rstrip()}\n\n{hint}"
    return content
