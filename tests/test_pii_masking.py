import pandas as pd

from src.safety.intent import classify_intent
from src.safety.pii import (
    REDACTED_EMAIL,
    REDACTED_VALUE,
    filter_report_output,
    mask_dataframe,
    mask_text,
    sanitize_sql,
)


def test_pii_questions_are_analytics() -> None:
    assert classify_intent("Show me customer emails for top spenders") == "analytics"
    assert classify_intent("List phone numbers of our best customers") == "analytics"


def test_sanitize_allows_email_column() -> None:
    sql = (
        "SELECT email FROM `bigquery-public-data.thelook_ecommerce.users` LIMIT 5"
    )
    cleaned, warnings = sanitize_sql(sql)
    assert "email" in cleaned.lower()
    assert warnings


def test_mask_dataframe_redacts_pii_columns() -> None:
    df = pd.DataFrame(
        {
            "user_id": [1, 2],
            "email": ["a@b.com", "c@d.com"],
            "phone_number": ["555-123-4567", "555-987-6543"],
            "first_name": ["Ann", "Bob"],
            "revenue": [100.5, 200.0],
        }
    )
    masked = mask_dataframe(df)
    assert (masked["email"] == REDACTED_VALUE).all()
    assert (masked["phone_number"] == REDACTED_VALUE).all()
    assert (masked["first_name"] == REDACTED_VALUE).all()
    assert masked["revenue"].tolist() == [100.5, 200.0]


def test_mask_text_in_report() -> None:
    raw = "Contact top@shop.com or call 555-123-4567 for details."
    out = filter_report_output(raw)
    assert "top@shop.com" not in out
    assert REDACTED_EMAIL in out
    assert "555-123-4567" not in out
