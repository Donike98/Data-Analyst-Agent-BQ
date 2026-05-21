"""Persona + per-user format prefs — editable without redeploy (config/persona.yaml)."""

from __future__ import annotations

import yaml

from src.settings import PERSONA_PATH


def load_persona_block() -> str:
    if not PERSONA_PATH.is_file():
        return ""
    data = yaml.safe_load(PERSONA_PATH.read_text(encoding="utf-8")) or {}
    return (
        f"Tone: {data.get('tone', '')}\n"
        f"Format: {data.get('format_rules', '')}\n"
        f"Constraints: {data.get('constraints', '')}"
    )


def format_prefs_block(user_id: str) -> str:
    from src.user_prefs import load_prefs

    prefs = load_prefs(user_id)
    if not prefs:
        return ""
    lines = [f"{k}={v}" for k, v in prefs.items()]
    return "User format preferences: " + ", ".join(lines)
