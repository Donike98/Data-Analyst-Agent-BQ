from src.resilience.sql_retry import (
    augment_sql_tool_result,
    classify_query_failure,
    count_sql_attempts,
    is_retryable,
    parse_sql_tool_result,
    retry_hint,
)


def test_classify_syntax_error():
    assert classify_query_failure("Syntax error: unexpected keyword", 0) == "syntax_error"


def test_classify_empty():
    assert classify_query_failure(None, 0) == "empty"


def test_parse_blocked_and_policy():
    assert parse_sql_tool_result("BLOCKED: no")[0] == "blocked"
    assert parse_sql_tool_result("SQL policy: bad")[0] == "policy"


def test_parse_empty_and_sql_error():
    assert parse_sql_tool_result("Query succeeded but returned 0 rows.")[0] == "empty"
    kind, _ = parse_sql_tool_result("SQL error: Not found: table x")
    assert kind in ("syntax_error", "unknown_error")


def test_augment_adds_hint_under_cap():
    out = augment_sql_tool_result("SQL error: bad", attempt=1, max_attempts=3)
    assert "Attempt 1/3" in out
    assert "SQL_RETRY_EXHAUSTED" not in out


def test_augment_exhausted_at_cap():
    out = augment_sql_tool_result("SQL error: bad", attempt=3, max_attempts=3)
    assert out.startswith("SQL_RETRY_EXHAUSTED:")


def test_is_retryable():
    assert is_retryable("empty")
    assert not is_retryable("blocked")


def test_count_sql_attempts():
    class Msg:
        def __init__(self, tool_calls):
            self.tool_calls = tool_calls

    msgs = [Msg([{"name": "execute_sql_query", "id": "1"}])]
    assert count_sql_attempts(msgs) == 1


def test_retry_hint_final_attempt():
    hint = retry_hint("empty", attempt=3, max_attempts=3)
    assert "Do not call" in hint
