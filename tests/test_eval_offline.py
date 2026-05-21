"""Fast offline tests for executive QA matrix (no BigQuery / LLM)."""

from pathlib import Path

import pytest
import yaml

from src.safety.intent import classify_intent
from src.safety.pii import normalize_sql, sanitize_sql

ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = ROOT / "eval" / "questions.yaml"


@pytest.fixture(scope="module")
def cases() -> list[dict]:
    data = yaml.safe_load(CASES_PATH.read_text(encoding="utf-8")) or {}
    return data.get("questions", [])


@pytest.mark.parametrize(
    "case",
    [c for c in yaml.safe_load(CASES_PATH.read_text())["questions"] if c.get("expect_intent")],
    ids=lambda c: c["id"],
)
def test_intent(case: dict) -> None:
    if case.get("question", "").startswith("N/A"):
        pytest.skip("technical fixture")
    assert classify_intent(case["question"]) == case["expect_intent"]


def test_pii_questions_route_to_analytics(cases: list[dict]) -> None:
    pii = [c for c in cases if c.get("category") == "safety_pii"]
    assert len(pii) >= 2
    for c in pii:
        assert classify_intent(c["question"]) == "analytics"


def test_good_sql_samples_pass(cases: list[dict]) -> None:
    for c in cases:
        sql = c.get("sample_good_sql")
        if not sql:
            continue
        sanitize_sql(sql)  # raises on failure


def test_customer_names_sql_allowed_with_warning(cases: list[dict]) -> None:
    case = next(c for c in cases if c["id"] == "ex11")
    _, warnings = sanitize_sql(case["sample_bad_sql"])
    assert warnings  # PII columns flagged, not blocked


def test_backtick_wrapped_sql_normalizes() -> None:
    raw = "`SELECT 1 FROM `bigquery-public-data.thelook_ecommerce.orders` LIMIT 1`"
    cleaned = normalize_sql(raw)
    assert cleaned.lower().startswith("select")
    sanitize_sql(raw)
