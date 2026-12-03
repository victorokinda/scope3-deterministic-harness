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


def test_hitl_queue_shows_run_model_details_and_prev_next_navigation(tmp_path: Path) -> None:
    import pymupdf

    db_path = tmp_path / "hitl_nav_test.db"
    db = HarnessDB(db_path)

    doc_ids: list[str] = []
    for idx in (1, 2, 3):
        pdf_path = tmp_path / f"hitl_doc_{idx}.pdf"
        pdf_doc = pymupdf.open()
        page = pdf_doc.new_page()
        page.insert_text((72, 72), f"EPD {idx}\nDeclared unit: 1 kg\nGWP-total: {idx}.5 kg CO2e")
        pdf_doc.save(pdf_path)
        pdf_doc.close()
        ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
        doc_ids.append(ing.document_id)

    run_id = db.create_run(
        project_id="default",
        mode="capstone",
        model_tier="frontier",
        model_provider="openai-compatible",
        model_id="google/gemini-4-argon:floor",
    )
    ext_ids: list[str] = []
    for idx, doc_id in enumerate(doc_ids, start=1):
        ext_id = db.save_extraction(
            run_id=run_id,
            document_id=doc_id,
            ledger_item_id=f"V4-000{idx}",
            skill_id="chemical",
            skill_sha256="a" * 64,
            model_id="google/gemini-4-argon:floor",
            payload={},
            provenance={"document_filename": f"hitl_doc_{idx}.pdf", "skill_id": "chemical"},
        )
        passed = idx == 3
        db.save_judgement(
            run_id=run_id,
            extraction_id=ext_id,
            passed=passed,
            triage_state="AUTO_PASSED" if passed else "NEEDS_REVIEW",
            theta="0.95" if passed else "0.60",
            provenance_complete=passed,
            reasons=[] if passed else [f"Flagged item {idx}"],
        )
        ext_ids.append(ext_id)

    db.finish_run(
        run_id,
        status="completed",
        summary={
            "items_total": 3,
            "supplier_specific_calculated": 1,
            "hitl_flagged": 2,
            "llm_telemetry": {"total_cost_usd": "0.1234"},
        },
    )

    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(db_path)
    at.session_state["tab5_view_switch"] = "hitl"
    at.run()
    assert not at.exception

    # Run details & model displayed
    markdowns = " ".join(m.value for m in at.markdown)
    assert "google/gemini-4-argon:floor" in markdowns
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Supplier-specific calculated"] == "1/3"
    assert metrics["Flagged for HITL"] == "2/3"
    assert metrics["Total LLM cost"] == "$0.1234"

    # Default scope shows the 2 flagged items with Prev/Next navigation
    assert at.session_state["hitl_item_select"] == ext_ids[0]
    assert at.button(key="hitl_prev_btn").disabled is True
    assert at.button(key="hitl_next_btn").disabled is False

    at.button(key="hitl_next_btn").click().run()
    assert not at.exception
    assert at.session_state["hitl_item_select"] == ext_ids[1]
    assert at.button(key="hitl_prev_btn").disabled is False
    assert at.button(key="hitl_next_btn").disabled is True
    assert at.button(key="hitl_next_btn_bottom").disabled is True

    at.button(key="hitl_prev_btn_bottom").click().run()
    assert not at.exception
    assert at.session_state["hitl_item_select"] == ext_ids[0]
    assert at.button(key="hitl_prev_btn_bottom").disabled is True

    # Switching queue scope to 'all' exposes all 3 items (including AUTO_PASSED)
    at.session_state["hitl_scope_filter"] = "all"
    at.run()
    assert not at.exception
    all_opts = at.selectbox(key="hitl_item_select").options
    assert len(all_opts) == 3
    assert "V4-0001" in all_opts[0] and "NEEDS_REVIEW" in all_opts[0]
    assert "V4-0003" in all_opts[2] and "AUTO_PASSED" in all_opts[2]


def test_tab6_run_scoped_capstone_report_regeneration(tmp_path: Path) -> None:
    import pymupdf
    from src.ingestion.flexible_ledger import load_flexible_ledger
    from src.pipeline.v2_runner import RunConfig, run_v2_pipeline

    db_path = tmp_path / "tab6_regen.db"
    db = HarnessDB(db_path)
    pdf_path = tmp_path / "tab6_epd.pdf"
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text(
        (72, 72),
        "Environmental Product Declaration\nTartaric Acid\nDeclared unit: 1 kg\nLifecycle Module A1-A3 GWP-total: 5.48 kg CO2e/kg",
    )
    doc.save(pdf_path)
    doc.close()

    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    db.update_document_category(ing.document_id, "chemical")
    db.upsert_ground_truth(
        document_id=ing.document_id,
        annotator="pcfbench",
        category="chemical",
        expected={"gwp_value": "5.48", "gwp_unit": "kg_CO2e/kg"},
    )
    lcsv = tmp_path / "ledger.csv"
    lcsv.write_text(
        "item_id,description,supplier,purchase_date,quantity,unit,unit_price,total_price,currency,eeio_sector,linked_document_id\n"
        f"T6-001,Tartaric Acid,Bioking,2026-03-01,500,kg,4.00,2000.00,USD,USEEIO-325199,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(lcsv).items)
    run_res = run_v2_pipeline(
        db,
        RunConfig(
            project_id="default",
            mode="capstone",
            model_tier="mid",
            model_provider="offline",
            model_id="offline-tab6",
            enable_chart_vlm=False,
            enable_decision_router=False,
        ),
    )

    out_dir = tmp_path / "tab6_cap_out"
    app_path = Path("src/ui/app.py").resolve()
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.session_state["db_path"] = str(db_path)
    at.session_state["capstone_output_dir"] = str(out_dir)
    at.run()
    assert not at.exception

    at.button(key="tab6_regen_capstone_btn").click().run()
    assert not at.exception
    assert (out_dir / "results.md").is_file()
    assert (out_dir / "capstone_tier_summary.csv").is_file()
    assert (out_dir / "figures" / "tier_cost_accuracy_pareto.png").is_file()
    assert run_res["run_id"] in (out_dir / "results.md").read_text(encoding="utf-8")
