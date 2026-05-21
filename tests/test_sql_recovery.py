"""SQL recovery when the model prints SELECT instead of calling tools."""

from src.resilience.sql_recovery import _candidate_sql_from_text, recover_from_golden_trio


SAMPLE_OLLAMA_ANSWER = """
To answer your question, I would use execute_sql_query with:

 SELECT FORMAT_TIMESTAMP('%Y-%m', o.created_at) AS month, SUM(oi.sale_price) AS revenue
 FROM `bigquery-public-data.thelook_ecommerce.orders` o
 JOIN `bigquery-public-data.thelook_ecommerce.order_items` oi ON o.order_id = oi.order_id
 WHERE EXTRACT(YEAR FROM o.created_at) = 2023
 GROUP BY month
 ORDER BY month

This query will return the revenue for each month in 2023.
"""


def test_extract_sql_from_prose_answer() -> None:
    sql = _candidate_sql_from_text(SAMPLE_OLLAMA_ANSWER)
    assert sql is not None
    assert "SUM(oi.sale_price)" in sql
    assert "2023" in sql


def test_golden_trio_has_sql_for_revenue_2023() -> None:
    from src.golden_bucket import get_golden_retriever

    hits = get_golden_retriever().retrieve("What was monthly revenue in 2023?", k=1)
    assert hits
    assert hits[0]["id"] == "trio_001"
    assert "sale_price" in hits[0]["sql"].lower()
