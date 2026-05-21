import json
from pathlib import Path

from src.settings import USER_PREFS_PATH


def load_prefs(manager_id: str) -> dict:
    if not USER_PREFS_PATH.exists():
        return {}
    data = json.loads(USER_PREFS_PATH.read_text(encoding="utf-8"))
    prefs = dict(data.get(manager_id, {}))
    # Legacy key from early prototypes
    if "format" in prefs and "output_format" not in prefs:
        fmt = prefs.pop("format")
        prefs["output_format"] = "table" if fmt == "tables" else fmt
    return prefs


def save_pref(manager_id: str, key: str, value: str) -> None:
    data: dict = {}
    if USER_PREFS_PATH.exists():
        data = json.loads(USER_PREFS_PATH.read_text(encoding="utf-8"))
    data.setdefault(manager_id, {})[key] = value
    USER_PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    USER_PREFS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def detect_pref_update(question: str) -> tuple[str, str] | None:
    lower = question.lower()
    if "prefer tables" in lower or "use tables" in lower:
        return "output_format", "table"
    if "prefer bullet" in lower or "use bullet" in lower:
        return "output_format", "bullets"
    if any(
        p in lower
        for p in (
            "prefer chart",
            "prefer graph",
            "prefer charts",
            "prefer graphs",
            "show chart",
            "show graph",
            "with chart",
            "with graph",
        )
    ):
        return "output_format", "charts"
    return None
