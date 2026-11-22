"""Headless Streamlit AppTest verification for the config-driven 6-tab v2 wizard."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_v2_wizard_boots_cleanly_with_six_tabs(tmp_path: Path, monkeypatch) -> None:
    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(tmp_path / "ui_test.db")
    at.run()
    assert not at.exception
    assert len(at.tabs) == 6
    assert "Scope 3 deterministic divide harness" in at.title[0].value
