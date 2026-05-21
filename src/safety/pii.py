import re
from typing import Iterable

# Substring match on column names (email, phone, …)
PII_COLUMN_SUBSTRINGS = frozenset(
    {
        "email",
        "phone",
        "phone_number",
        "mobile",
        "telephone",
        "contact_email",
        "customer_email",
    }
)

# Exact column names redacted in query results
PII_COLUMN_EXACT = frozenset(
    {
        "first_name",
        "last_name",
        "full_name",
        "given_name",
        "surname",
    }
)

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")

REDACTED_EMAIL = "[REDACTED_EMAIL]"
REDACTED_PHONE = "[REDACTED_PHONE]"
REDACTED_VALUE = "[REDACTED]"


def _column_is_pii(name: str) -> bool:
    lower = name.lower()
    if lower in PII_COLUMN_EXACT:
        return True
    return any(token in lower for token in PII_COLUMN_SUBSTRINGS)


def normalize_sql(sql: str) -> str:
    """Strip markdown fences / stray backticks some local LLMs wrap around the full query."""
    s = sql.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    s = s.strip("`").strip()
    return s


def sanitize_sql(sql: str) -> tuple[str, list[str]]:
    """
    Validate read-only analytics SQL. PII columns are allowed — results are masked before the LLM.
    """
    warnings: list[str] = []
    sql = normalize_sql(sql)
    lower = sql.lower()
    normalized = lower.strip()
    if not normalized.startswith("select"):
        raise ValueError("Only SELECT queries are allowed.")
    if ";" in normalized.rstrip(";"):
        raise ValueError("Multiple SQL statements are not allowed.")
    if "bigquery-public-data.thelook_ecommerce" not in lower:
        raise ValueError(
            "Use fully qualified tables: `bigquery-public-data.thelook_ecommerce.<table>` "
            "(not `thelook_ecommerce.<table>` alone)."
        )
    if re.search(r"\bselect\s+\*\b", lower) and "users" in lower:
        warnings.append(
            "SELECT * from users may include PII; sensitive fields will be redacted in results."
        )
    pii_cols = list(scan_sql_for_pii_columns(sql))
    if pii_cols:
        warnings.append(
            f"Query references possible PII columns ({', '.join(pii_cols)}); "
            "values will be redacted before analysis."
        )
    return sql, warnings


def mask_dataframe(df):  # pd.DataFrame
    """Redact PII columns and cell values before report generation."""
    import pandas as pd

    if df.empty:
        return df
    masked = df.copy()
    for col in masked.columns:
        if _column_is_pii(str(col)):
            masked[col] = REDACTED_VALUE
        else:
            masked[col] = masked[col].apply(_mask_cell)
    return masked


def _mask_cell(value: object) -> object:
    import pandas as pd

    if value is None or (isinstance(value, float) and pd.isna(value)):
        return value
    # Aggregates (revenue, counts) are numeric — phone regex false-positives on decimals.
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value)
    if EMAIL_RE.search(text) or PHONE_RE.search(text):
        return REDACTED_VALUE
    return value


def mask_text(text: str) -> str:
    """Redact email/phone patterns in free text (reports, tool output)."""
    if not text:
        return text
    out = EMAIL_RE.sub(REDACTED_EMAIL, text)
    return PHONE_RE.sub(REDACTED_PHONE, out)


def contains_pii_in_text(text: str) -> bool:
    return bool(EMAIL_RE.search(text) or PHONE_RE.search(text))


def filter_report_output(report: str) -> str:
    """Mask any residual PII in the narrative; never replace the whole answer."""
    return mask_text(report)


def scan_sql_for_pii_columns(sql: str) -> Iterable[str]:
    lower = sql.lower()
    found: list[str] = []
    for col in PII_COLUMN_SUBSTRINGS | PII_COLUMN_EXACT:
        if re.search(rf"\b{re.escape(col)}\b", lower) and "user" in lower:
            found.append(col)
    return found
