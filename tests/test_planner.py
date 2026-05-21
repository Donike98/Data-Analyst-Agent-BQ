from src.agent.planner import enforce_sql_for_metrics, parse_turn_plan


def test_parse_sql_with_golden() -> None:
    raw = """ROUTE: sql
REQUIRES_SQL: yes
USE_GOLDEN: yes
USE_PAST_INTERACTIONS: no
ANALYSIS:
- Monthly revenue 2023
"""
    p = parse_turn_plan(raw, question="What was monthly revenue in 2023?")
    assert p.route == "sql"
    assert p.use_golden is True
    assert p.use_past_interactions is False
    assert p.requires_sql is True


def test_enforce_sql_when_planner_picks_advisory_for_revenue() -> None:
    raw = """ROUTE: advisory
REQUIRES_SQL: no
USE_GOLDEN: yes
USE_PAST_INTERACTIONS: yes
ANALYSIS:
- Revenue question
"""
    p = parse_turn_plan(raw, question="what was the revenue in 2023?")
    fixed = enforce_sql_for_metrics(p, question="what was the revenue in 2023?")
    assert fixed.route == "sql"
    assert fixed.requires_sql is True
    assert fixed.intent == "analytics"


def test_enforce_sql_leaves_greeting_advisory() -> None:
    raw = """ROUTE: advisory
REQUIRES_SQL: no
USE_GOLDEN: no
USE_PAST_INTERACTIONS: no
ANALYSIS:
- Greeting
"""
    p = parse_turn_plan(raw, question="Hello")
    assert enforce_sql_for_metrics(p, question="Hello") == p


def test_parse_advisory_no_golden() -> None:
    raw = """ROUTE: advisory
REQUIRES_SQL: no
USE_GOLDEN: no
USE_PAST_INTERACTIONS: no
ANALYSIS:
- Greeting
"""
    p = parse_turn_plan(raw, question="Hello")
    assert p.route == "advisory"
    assert p.use_golden is False
    assert p.requires_sql is False
