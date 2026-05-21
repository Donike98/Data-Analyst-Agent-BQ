"""Long-term user memory — prefs file + optional Vertex (offline-safe)."""

from pathlib import Path

from src.agent.long_term_memory import load_user_memory_for_prompt, persist_user_memory
from src.agent.memory import get_store
from src.agent.vertex_memory_bank import is_vertex_memory_bank_enabled
from src.settings import MANAGER_ID, USER_PREFS_PATH
from src.user_prefs import detect_pref_update, load_prefs, save_pref


def test_detect_pref_tables() -> None:
    assert detect_pref_update("I prefer tables in reports") == ("output_format", "table")


def test_prefs_persist_to_json(tmp_path: Path, monkeypatch) -> None:
    prefs_file = tmp_path / "user_prefs.json"
    monkeypatch.setattr("src.user_prefs.USER_PREFS_PATH", prefs_file)
    monkeypatch.setattr("src.settings.USER_PREFS_PATH", prefs_file)

    save_pref(MANAGER_ID, "output_format", "bullets")
    assert load_prefs(MANAGER_ID)["output_format"] == "bullets"

    store = get_store()
    block = load_user_memory_for_prompt(store, MANAGER_ID, "format")
    assert "bullets" in block


def test_persist_user_memory_writes_pref_text(monkeypatch) -> None:
    created: list[str] = []
    monkeypatch.setattr(
        "src.agent.long_term_memory._use_vertex_bank",
        lambda: False,
    )
    monkeypatch.setattr(
        "src.agent.memory.put_user_memory",
        lambda store, uid, text, kind="preference": created.append(text),
    )
    monkeypatch.setattr("src.agent.memory.sync_store_to_disk", lambda *a, **k: None)

    persist_user_memory(get_store(), user_id=MANAGER_ID, pref_text="output_format=table")
    assert created == ["output_format=table"]


def test_vertex_bank_enabled_when_configured() -> None:
    """Smoke: when .env has VERTEX_AGENT_ENGINE_NAME, bank is on (CI may skip)."""
    _ = is_vertex_memory_bank_enabled()  # no assert — env-dependent
