"""Headless Streamlit AppTest verification for the config-driven 6-tab v2 wizard."""

from __future__ import annotations

from pathlib import Path

from src.ingestion.pipeline import ingest_file_to_db
from src.store.db import HarnessDB
from streamlit.testing.v1 import AppTest


def test_v2_wizard_boots_cleanly_with_six_tabs(tmp_path: Path) -> None:
    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(tmp_path / "ui_test.db")
    at.run()
    assert not at.exception
    assert len(at.tabs) == 6
    assert "Scope 3 deterministic divide harness" in at.title[0].value


def test_ground_truth_tab_renders_pdf_preview_and_parsed_text(tmp_path: Path) -> None:
    db_path = tmp_path / "gt_pdf_test.db"
    db = HarnessDB(db_path)
    ingest_file_to_db(Path("tests/fixtures/synthetic/clean_epd.pdf").resolve(), db)

    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(db_path)
    at.session_state["tab5_view_switch"] = "ground_truth"
    at.run()
    assert not at.exception
    markdowns = " ".join(m.value for m in at.markdown)
    assert "In-browser PDF preview" in markdowns
    assert "Parsed source text & tables" in markdowns
