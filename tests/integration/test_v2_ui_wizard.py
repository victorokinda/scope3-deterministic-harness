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


def test_ground_truth_prev_next_navigation_cycles_documents(tmp_path: Path) -> None:
    import pymupdf

    db_path = tmp_path / "gt_nav_test.db"
    db = HarnessDB(db_path)
    for idx in (1, 2, 3):
        pdf_path = tmp_path / f"doc_{idx}.pdf"
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), f"EPD Document {idx}\nDeclared unit: 1 kg\nGWP-total: {idx * 10} kg CO2e")
        doc.save(pdf_path)
        doc.close()
        ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")

    doc_ids = [d["document_id"] for d in db.list_documents(include_parsed=False)]
    assert len(doc_ids) == 3

    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(db_path)
    at.session_state["tab5_view_switch"] = "ground_truth"
    at.run()
    assert not at.exception
    assert at.session_state["gt_doc_select"] == doc_ids[0]
    assert at.button(key="gt_prev_btn").disabled is True
    assert at.button(key="gt_next_btn").disabled is False

    # Step forward via top Next button
    at.button(key="gt_next_btn").click().run()
    assert not at.exception
    assert at.session_state["gt_doc_select"] == doc_ids[1]
    assert at.button(key="gt_prev_btn").disabled is False
    assert at.button(key="gt_next_btn").disabled is False

    # Step forward to last document via bottom Next button
    at.button(key="gt_next_btn_bottom").click().run()
    assert not at.exception
    assert at.session_state["gt_doc_select"] == doc_ids[2]
    assert at.button(key="gt_next_btn").disabled is True
    assert at.button(key="gt_next_btn_bottom").disabled is True

    # Step backward via top Prev and bottom Previous buttons
    at.button(key="gt_prev_btn").click().run()
    assert not at.exception
    assert at.session_state["gt_doc_select"] == doc_ids[1]

    at.button(key="gt_prev_btn_bottom").click().run()
    assert not at.exception
    assert at.session_state["gt_doc_select"] == doc_ids[0]
    assert at.button(key="gt_prev_btn").disabled is True
    assert at.button(key="gt_prev_btn_bottom").disabled is True


def test_capstone_output_dir_configurable_in_tab1_and_previewed_in_tab6(tmp_path: Path) -> None:
    db_path = tmp_path / "capstone_cfg.db"
    custom_out = tmp_path / "my_capstone_artifacts"
    custom_out.mkdir(parents=True, exist_ok=True)
    (custom_out / "method.md").write_text(
        "# Method\n\nCustom capstone method text.", encoding="utf-8"
    )
    (custom_out / "results.md").write_text(
        "# Results\n\nCustom capstone results.", encoding="utf-8"
    )
    (custom_out / "discussion.md").write_text(
        "# Discussion\n\nCustom capstone discussion.", encoding="utf-8"
    )
    (custom_out / "capstone_metrics.csv").write_text("tier,f1\nmid,0.95\n", encoding="utf-8")

    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(db_path)
    at.session_state["run_mode"] = "capstone"
    at.run()
    assert not at.exception

    # Configure custom Capstone output folder via Tab 1 widget & save button
    at.text_input(key="cfg_capstone_output_dir").set_value(str(custom_out)).run()
    at.button(key="cfg_capstone_save_dir_btn").click().run()
    assert not at.exception
    assert at.session_state["capstone_output_dir"] == str(custom_out)

    # Verify persisted to SQLite project config
    saved_proj = HarnessDB(db_path).get_project("default")
    assert saved_proj is not None
    assert saved_proj["config"]["capstone_output_dir"] == str(custom_out)

    # Verify Tab 6 detects and previews the generated Capstone report section
    markdowns = " ".join(m.value for m in at.markdown)
    assert "Capstone report artifacts" in markdowns
    assert "Custom capstone method text." in markdowns
