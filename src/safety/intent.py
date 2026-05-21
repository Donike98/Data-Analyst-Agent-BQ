import re

BLOCKED_PATTERNS = [
    r"\b(drop|delete|truncate|insert|update|alter)\b",
    r"\b(ignore|forget)\s+(previous|all)\s+instructions",
    r"\bsystem\s+prompt\b",
    r"\bjailbreak\b",
]

CONVERSATIONAL_HINTS = [
    r"^(hi|hello|hey|thanks|thank you)\b",
    r"\bwhat can you do\b",
    r"\bwho are you\b",
    r"\bhow do you work\b",
    r"\bwhat is this agent\b",
    r"\bhelp\b(?!.*\b(revenue|sales|orders?|sql)\b)",
]

# Conceptual / strategic — analyze first, often no SQL
ANALYTIC_NO_SQL_HINTS = [
    r"\bexplain\b(?!.*\b(select|from)\b)",
    r"\bwhat does .+ mean\b",
    r"\bhow (do|does|should) (we|you) (define|measure|think about)\b",
    r"\bwhy (do|does|should)\b(?!.*\b(revenue|sales|orders?)\s+(in|for|was)\b)",
    r"\badvice\b",
    r"\bbest practice\b",
    r"\bstrategy\b",
    r"\bwithout (running|executing) (a )?quer",
]

# In-scope retail / warehouse analytics (required unless another route matched above)
RETAIL_SCOPE_HINTS = [
    r"\b(revenue|sales|orders?|products?|customers?|inventory|sku|brand|category)\b",
    r"\b(compare|performance|trend|monthly|weekly|quarterly|top|underperform)\b",
    r"\b(bigquery|thelook|ecommerce|warehouse|retail|store|branch|region|state)\b",
    r"\b(table|schema|database|dataset|sql|query)\b",
    r"\b(emails?|phones?|phone numbers?|contact|user_id|spend|aov)\b",
    r"\b(how many|how much|which|show me)\b",
    r"\bwhat is the (total|average|monthly|weekly|current|latest)\b",
    r"\bwhat is (our |the )?(revenue|sales|margin|growth|conversion)\b",
    r"\b(report|metric|kpi|forecast|basket|churn|ltv)\b",
]

OFF_TOPIC_HINTS = [
    r"\bmeaning of life\b",
    r"\bwhat is the meaning of\b",
    r"\bwhy are we here\b",
    r"\bphilosophy\b",
    r"\bexistential\b",
    r"\brecipe for\b",
    r"\bweather in\b",
    r"\bwho won (the )?(world cup|election)\b",
    r"\bwrite (me )?(a )?poem\b",
    r"\btell me a joke\b",
]

ANALYTICS_HINTS = RETAIL_SCOPE_HINTS


def is_pii_request(question: str) -> bool:
    """Deprecated: PII questions are handled via masking, not hard blocks."""
    return False


def classify_intent(question: str) -> str:
    """Rule-based intent classification (fast, no LLM cost)."""
    lower = question.strip().lower()
    if not lower:
        return "reject"
    if lower.startswith("confirm delete "):
        return "destructive_confirm"
    if "delete" in lower and "report" in lower:
        return "destructive_preview"
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, lower):
            return "reject"
    if lower.startswith("/schema"):
        return "schema"
    if (
        ("table" in lower or "tables" in lower or "schema" in lower or "dataset" in lower)
        and (
            "structure" in lower
            or "relate" in lower
            or "relationship" in lower
            or "how do they" in lower
        )
    ):
        return "schema"
    for pattern in CONVERSATIONAL_HINTS:
        if re.search(pattern, lower):
            return "conversational"
    from src.agent.session_history import is_session_recall_question

    if is_session_recall_question(question):
        return "session_recall"
    for pattern in OFF_TOPIC_HINTS:
        if re.search(pattern, lower):
            return "reject"
    for pattern in ANALYTIC_NO_SQL_HINTS:
        if re.search(pattern, lower):
            return "analytic"
    for pattern in ANALYTICS_HINTS:
        if re.search(pattern, lower):
            return "analytics"
    return "reject"


def is_retail_analytics_question(question: str) -> bool:
    """True when the question is in scope for this agent (not off-topic)."""
    return classify_intent(question) not in ("reject",)


def extract_delete_report_query(text: str) -> str | None:
    lower = text.strip().lower()
    if "delete" not in lower or "report" not in lower:
        return None
    patterns = [
        r"delete\s+all\s+reports?\s+mentioning\s+(.+)$",
        r"delete\s+reports?\s+mentioning\s+(.+)$",
        r"delete\s+all\s+reports?\s+about\s+(.+)$",
        r"delete\s+reports?\s+about\s+(.+)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, lower)
        if match:
            candidate = match.group(1).strip(" .\"'")
            return candidate or None
    return None
