"""End-to-end integration tests for the v2 lean PoC pipeline, SQLite store, EEIO, HITL, and modes."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from src.calculator.eeio import calculate_spend_baseline, match_eeio_factor
from src.evaluation.modes import evaluate_skill_against_ground_truth, run_capstone_benchmark
from src.ingestion.flexible_ledger import load_flexible_ledger
from src.ingestion.pipeline import ingest_file_to_db
from src.pipeline.v2_runner import RunConfig, apply_hitl_override_and_calculate, run_v2_pipeline
from src.store.db import HarnessDB


def _create_sample_epd_pdf(path: Path) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "ENVIRONMENTAL PRODUCT DECLARATION (EN 15804+A2)\n"
        "Product: Ready-mix Structural Concrete C30/37\n"
        "Declared Unit: 1 kg\n"
        "Lifecycle Module A1-A3 GWP-total: 0.145 kg CO2e/kg\n",
    )
    doc.save(path)
    doc.close()


def test_eeio_lookup_and_spend_baseline_uses_deterministic_engine() -> None:
    match = match_eeio_factor("Ready-mix concrete C30/37 slab")
    assert match.factor.factor_id == "USEEIO-327320"
    res, _ = calculate_spend_baseline(
        ledger_row_id="L-1",
        description="Ready-mix concrete C30/37 slab",
        spend_amount=Decimal("10000"),
    )
    assert res.total_kg_co2e == Decimal("11480.000")
    assert res.total_metric_ton_co2e == Decimal("11.480000")


def test_sqlite_document_caching_and_full_v2_pipeline(tmp_path: Path) -> None:
    db = HarnessDB(tmp_path / "test.db")
    pdf_path = tmp_path / "concrete_epd.pdf"
    _create_sample_epd_pdf(pdf_path)

    # First ingest parses; second ingest hits SQLite cache
    first = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    second = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    assert first.cached is False
    assert second.cached is True
    assert first.document_id == second.document_id
    assert first.category == "construction_epd"

    # Load flexible CSV ledger linked to the ingested EPD
    ledger_csv = tmp_path / "ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"PO-001,Ready-mix concrete slab,10000,kg,12000,USD,{first.document_id}\n"
        "PO-002,Rack servers 2U compute,5,piece,25000,USD,\n",
        encoding="utf-8",
    )
    parsed_ledger = load_flexible_ledger(ledger_csv)
    assert len(parsed_ledger.items) == 2
    db.replace_ledger_items("default", parsed_ledger.items)

    # Run v2 pipeline end-to-end (offline heuristic KIE -> Judge -> Deterministic Calculator)
    events: list[str] = []
    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        on_event=lambda msg, _pct, _stage: events.append(msg),
    )
    assert summary["items_total"] == 2
    assert summary["spend_baseline_calculated"] == 2
    assert summary["supplier_specific_calculated"] == 1
    assert Decimal(summary["total_supplier_kg_co2e"]) == Decimal("1450.000")
    assert events

    # HITL override and deterministic recalculation
    exts = db.list_run_extractions(summary["run_id"])
    hitl_out = apply_hitl_override_and_calculate(
        db,
        run_id=summary["run_id"],
        ledger_item_id="PO-001",
        extraction_id=exts[0]["extraction_id"],
        reviewer="victor",
        action="approve",
        override_value=Decimal("0.200"),
        override_unit="kg_CO2e/kg",
        rationale="Verified revised EPD table p.1",
    )
    assert hitl_out["calculated"] is True
    assert Decimal(hitl_out["total_t_co2e"]) == Decimal("2.000")

    # Ground truth + Optimization mode
    db.upsert_ground_truth(
        document_id=first.document_id,
        annotator="victor",
        category="construction_epd",
        expected={
            "gwp_value": "0.145",
            "gwp_unit": "kg_CO2e/kg",
            "module": "A1-A3",
            "indicator": "GWP-total",
            "declared_unit": "kg",
        },
    )
    opt = evaluate_skill_against_ground_truth(
        db,
        skill_path=Path("src/skills/construction_epd.v1.json"),
        model_provider="offline",
        target_f1=Decimal("0.95"),
    )
    assert opt["target_met"] is True
    assert opt["f1"] == "1.0000"

    # Capstone mode artifacts
    cap_dir = tmp_path / "capstone"
    cap = run_capstone_benchmark(
        db,
        tiers=[
            {
                "tier": "frontier",
                "provider": "offline",
                "model_id": "offline-frontier",
                "model_version": "1.0",
            },
            {
                "tier": "budget",
                "provider": "offline",
                "model_id": "offline-budget",
                "model_version": "1.0",
            },
        ],
        output_dir=cap_dir,
    )
    assert (cap_dir / "method.md").is_file()
    assert (cap_dir / "results.md").is_file()
    assert (cap_dir / "discussion.md").is_file()
    assert (cap_dir / "capstone_metrics.csv").is_file()
    assert len(cap["tiers"]) == 2


def test_packaged_purchase_units_and_bare_kg_co2e_composition(tmp_path: Path) -> None:
    from src.extraction.client import MockExtractionClient
    from src.pipeline.v2_runner import _parse_packaged_purchase_unit

    # Deterministic packaged unit parsing
    qty, unit, meta = _parse_packaged_purchase_unit(Decimal("10"), "50 lb bag")
    assert qty == Decimal("500") and unit == "lb" and meta["package_multiplier"] == "50"
    qty2, unit2, _ = _parse_packaged_purchase_unit(Decimal("20"), "4x8 ft sheet")
    assert qty2 == Decimal("640") and unit2 == "ft^2"
    qty3, unit3, _ = _parse_packaged_purchase_unit(Decimal("4"), "5 gallon pail")
    assert qty3 == Decimal("20") and unit3 == "gallon"
    qty4, unit4, _ = _parse_packaged_purchase_unit(Decimal("3"), "100 sq ft roll")
    assert qty4 == Decimal("300") and unit4 == "sq ft"

    # End-to-end: bare kg_CO2e + declared_unit=100 kg + packaged '50 lb bag' + EU comma + benign quarantine
    db = HarnessDB(tmp_path / "pkg.db")
    pdf_path = tmp_path / "mortar_epd.pdf"
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "ENVIRONMENTAL PRODUCT DECLARATION\n"
        "Declared Unit: 100 kg mortar\n"
        "A1-A3 GWP-total: 5,63E+01 kg CO2e\n",
    )
    doc.save(pdf_path)
    doc.close()

    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    ledger_csv = tmp_path / "ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"PO-BAG,Mortar mix,10,50 lb bag,500,USD,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    def _mock_factory(doc_row: dict) -> MockExtractionClient:
        return MockExtractionClient(
            {
                "report_title": "Mortar EPD",
                "product_variants": [
                    {"variant_id": "v1", "product_name_raw": "Mortar", "citation_ids": ["c1"]}
                ],
                "declared_units": [
                    {
                        "raw_text": "100 kg mortar",
                        "quantity_raw": "100",
                        "quantity": "100",
                        "canonical_unit": "kg",
                        "unit_mapping_status": "mapped",
                        "functional_or_declared": "declared",
                        "epistemic_status": "reported",
                        "citation_ids": ["c1"],
                    }
                ],
                "lifecycle_values": [
                    {
                        "value_id": "val-1",
                        "indicator_raw": "GWP-total",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "A1-A3",
                        "module_canonical": "A1-A3",
                        "value_raw": "5,63E+01",
                        "value": "56.3",
                        "unit_raw": "kg CO2e",
                        "unit_canonical": "kg_CO2e",
                        "product_variant_id": "v1",
                        "scenario_id": "s1",
                        "reported_method": "EN 15804+A2",
                        "boundary_raw": "cradle_to_gate",
                        "citation_ids": ["c1"],
                        "mapping_status": "mapped",
                        "epistemic_status": "reported",
                    }
                ],
                "citations": [
                    {
                        "citation_id": "c1",
                        "document_id": doc_row["document_id"],
                        "document_sha256": doc_row["sha256"],
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Declared Unit: 100 kg mortar\nA1-A3 GWP-total: 5,63E+01 kg CO2e",
                    }
                ],
                "uncertainties": [
                    {
                        "code": "CITATION_QUARANTINED",
                        "severity": "low",
                        "message": "Quarantined auxiliary note",
                        "affected_field_paths": ["/citations"],
                        "citation_ids": [],
                    }
                ],
                "composite_confidence": "0.95",
                "validation_status": "needs_review",
            }
        )

    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        client_factory=_mock_factory,
    )
    assert summary["supplier_specific_calculated"] == 1
    assert summary["hitl_flagged"] == 0
    # 10 bags * 50 lb/bag * 0.45359237 kg/lb * (56.3 / 100 kg_CO2e/kg) = 127.686252155 kg CO2e
    expected = Decimal("500") * Decimal("0.45359237") * (Decimal("56.3") / Decimal("100"))
    assert abs(Decimal(summary["total_supplier_kg_co2e"]) - expected) < Decimal("1e-9")
