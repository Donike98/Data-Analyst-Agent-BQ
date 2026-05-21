"""LLM turn planner: routing + whether to load golden bucket / past interactions."""

from __future__ import annotations

import re
from dataclasses import dataclass

from langchain_core.messages import HumanMessage, SystemMessage

from src.agent.persona import load_persona_block
from src.llm import invoke_with_retry
from src.safety.intent import classify_intent


@dataclass
class TurnPlan:
    route: str  # sql | advisory | schema
    use_golden: bool
    use_past_interactions: bool
    requires_sql: bool
    analysis: str
    intent: str  # logged intent label


def _parse_yes_no(text: str, key: str, default: bool = False) -> bool:
    for line in text.splitlines():
        m = re.match(rf"^\s*{re.escape(key)}\s*:\s*(yes|no)\b", line, re.I)
        if m:
            return m.group(1).lower() == "yes"
    if re.search(rf"\b{re.escape(key)}\s*:\s*yes\b", text, re.I):
        return True
    if re.search(rf"\b{re.escape(key)}\s*:\s*no\b", text, re.I):
        return False
    return default


def _parse_route(text: str) -> str:
    for line in text.splitlines():
        m = re.match(r"^\s*route\s*:\s*(\w+)\b", line, re.I)
        if m:
            route = m.group(1).lower()
            if route in ("sql", "advisory", "schema"):
                return route
    lower = text.lower()
    if "route: schema" in lower or "route:schema" in lower:
        return "schema"
    if "route: advisory" in lower or "route:advisory" in lower:
        return "advisory"
    return "sql"


def _parse_analysis(text: str) -> str:
    m = re.search(r"(?is)^\s*analysis\s*:\s*(.+?)(?:\n\s*\w+\s*:|$)", text)
    if m:
        return m.group(1).strip()
    return text.strip()[:2000]


def _needs_live_metrics(question: str) -> bool:
    """Rule-based guard when the LLM planner skips SQL for a data question."""
    return classify_intent(question) == "analytics"


def enforce_sql_for_metrics(plan: TurnPlan, *, question: str) -> TurnPlan:
    """Ollama planner often picks advisory + REQUIRES_SQL:no for revenue questions."""
    if not _needs_live_metrics(question):
        return plan
    if plan.route == "schema":
        return plan
    if plan.route == "sql" and plan.requires_sql:
        return plan
    return TurnPlan(
        route="sql",
        use_golden=plan.use_golden or True,
        use_past_interactions=plan.use_past_interactions,
        requires_sql=True,
        analysis=(plan.analysis or "").strip()
        + "\n- Planner chose non-SQL; overridden — live BigQuery metrics required.",
        intent="analytics",
    )


def parse_turn_plan(raw: str, *, question: str) -> TurnPlan:
    route = _parse_route(raw)
    use_golden = _parse_yes_no(raw, "use_golden", default=route == "sql")
    use_past = _parse_yes_no(raw, "use_past_interactions", default=route == "sql")
    requires_sql = _parse_yes_no(raw, "requires_sql", default=route == "sql")
    if route == "advisory":
        requires_sql = False
        use_golden = _parse_yes_no(raw, "use_golden", default=use_golden)
    if route == "schema":
        requires_sql = False
        use_golden = False
        use_past = False
    analysis = _parse_analysis(raw)
    intent = "analytics" if route == "sql" else ("schema" if route == "schema" else "analytic")
    if re.search(r"\b(hello|hi|what can you)\b", question.lower()):
        intent = "conversational"
    return TurnPlan(
        route=route,
        use_golden=use_golden,
        use_past_interactions=use_past,
        requires_sql=requires_sql,
        analysis=analysis,
        intent=intent,
    )


def plan_turn(question: str, *, user_memory: str = "") -> TurnPlan:
    """LLM decides routing (sql / advisory / schema) and whether to prefetch golden / past Q&A."""
    system = f"""You are the routing planner for a retail BigQuery analytics agent (thelook_ecommerce).

Decide how to handle the user message. Output ONLY these lines (no markdown fences):

ROUTE: sql|advisory|schema
REQUIRES_SQL: yes|no
USE_GOLDEN: yes|no
USE_PAST_INTERACTIONS: yes|no
ANALYSIS:
<2-5 bullets: business intent, metrics if any, why this route>

Rules:
- ROUTE: sql — needs live numbers from orders/order_items/products/users
- ROUTE: advisory — greetings, capabilities, in-scope retail KPI theory (no live query)
- ROUTE: schema — user asks about tables, columns, relationships, dataset structure
- Off-topic (philosophy, general knowledge, jokes, unrelated domains) → ROUTE: advisory, REQUIRES_SQL: no, and ANALYSIS must say "out of scope — refuse"
- Never stretch unrelated questions into fake retail statistics
- USE_GOLDEN: yes when similar analyst SQL examples would help (most data questions, novel SQL)
- USE_GOLDEN: no for pure greetings or generic schema listing
- USE_PAST_INTERACTIONS: yes for follow-ups or when prior successful Q&A may help
- REQUIRES_SQL: must match ROUTE (yes only for sql)

{load_persona_block()}
"""
    user = f"User message:\n{question}\n\n"
    if user_memory:
        user += f"User memory:\n{user_memory}\n"

    raw = invoke_with_retry([SystemMessage(content=system), HumanMessage(content=user)])
    return enforce_sql_for_metrics(parse_turn_plan(raw, question=question), question=question)
