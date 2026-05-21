"""Session recall intent and formatting."""

from src.agent.session_history import (
    format_session_recall,
    is_session_recall_question,
)
from src.safety.intent import classify_intent


def test_session_recall_intent() -> None:
    assert classify_intent("what was my previous qa") == "session_recall"
    assert classify_intent("what did I ask last turn") == "session_recall"
    assert classify_intent("What was monthly revenue in 2023?") == "analytics"


def test_format_session_recall_empty() -> None:
    text = format_session_recall([], thread_id="t1")
    assert "don't have any earlier" in text.lower()


def test_format_session_recall_previous() -> None:
    turns = [
        ("first q", "first a"),
        ("second q", "second a"),
    ]
    text = format_session_recall(turns, thread_id="t1", focus_previous=True)
    assert "first q" in text
    assert "first a" in text

def test_format_session_recall_last() -> None:
    turns = [("only q", "only a")]
    text = format_session_recall(turns, thread_id="t1", focus_previous=False)
    assert "only q" in text
