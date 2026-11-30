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


def test_vlm_chart_enrichment_and_deterministic_it_pcf_manufacturing_share(
    tmp_path: Path,
) -> None:
    import pymupdf
    from src.extraction.client import MockExtractionClient
    from src.ingestion.pipeline import enrich_cached_document_with_vlm
    from src.pipeline.v2_runner import _extract_deterministic_manufacturing_share

    # 1. Verify deterministic pie-chart slice classification (Dell, Lenovo PAIA, Apple, and invalid sum)
    dell_share = _extract_deterministic_manufacturing_share(
        [
            {
                "page_number": 1,
                "status": "extracted",
                "model": "test-vlm",
                "charts": [
                    {
                        "chart_type": "pie",
                        "title": "Total Carbon Footprint",
                        "unit": "%",
                        "series": [
                            {"label": "1. Manufacturing", "value": "73.8%", "percentage": "73.8%"},
                            {"label": "2. Transportation", "value": "3.7%", "percentage": "3.7%"},
                            {"label": "3. Use", "value": "20.9%", "percentage": "20.9%"},
                            {"label": "4. End-of-life", "value": "1.5%", "percentage": "1.5%"},
                        ],
                    }
                ],
            }
        ]
    )
    assert dell_share is not None and dell_share["manufacturing_share_pct"] == Decimal("73.8")

    lenovo_share = _extract_deterministic_manufacturing_share(
        [
            {
                "page_number": 1,
                "status": "extracted",
                "model": "test-vlm",
                "charts": [
                    {
                        "chart_type": "pie",
                        "title": "Life Cycle Detail",
                        "unit": "%",
                        "series": [
                            {"label": "Transport", "value": "3%", "percentage": "3%"},
                            {"label": "EoL", "value": "0%", "percentage": "0%"},
                            {"label": "Mainboard", "value": "6%", "percentage": "6%"},
                            {"label": "HDD", "value": "2%", "percentage": "2%"},
                            {"label": "Hardware use only", "value": "89%", "percentage": "89%"},
                        ],
                    }
                ],
            }
        ]
    )
    assert lenovo_share is not None and lenovo_share["manufacturing_share_pct"] == Decimal("8")

    apple_share = _extract_deterministic_manufacturing_share(
        [
            {
                "page_number": 2,
                "status": "extracted",
                "model": "test-vlm",
                "charts": [
                    {
                        "chart_type": "pie",
                        "title": "Net GHG emissions",
                        "unit": "kg CO2e",
                        "series": [
                            {
                                "label": "Production: Materials and Process Emissions",
                                "value": "38%",
                                "percentage": "38%",
                            },
                            {
                                "label": "Production: Electricity",
                                "value": "24%",
                                "percentage": "24%",
                            },
                            {
                                "label": "Renewable Energy Emissions",
                                "value": "1%",
                                "percentage": "1%",
                            },
                            {"label": "Transportation", "value": "10%", "percentage": "10%"},
                            {
                                "label": "Electricity for Product Use",
                                "value": "27%",
                                "percentage": "27%",
                            },
                            {
                                "label": "End-of-Life Processing",
                                "value": "<1%",
                                "percentage": "<1%",
                            },
                        ],
                    }
                ],
            }
        ]
    )
    assert apple_share is not None and apple_share["manufacturing_share_pct"] == Decimal("62")

    # Reject charts whose percentages do not sum near 100%
    assert (
        _extract_deterministic_manufacturing_share(
            [
                {
                    "page_number": 1,
                    "status": "extracted",
                    "charts": [
                        {
                            "series": [
                                {"label": "Manufacturing", "percentage": "40%"},
                                {"label": "Use", "percentage": "20%"},
                            ]
                        }
                    ],
                }
            ]
        )
        is None
    )

    # 2. Cached PDF with detected_not_extracted gets enriched with VLM + grounded derived_tables
    db = HarnessDB(tmp_path / "it_vlm.db")
    pdf_path = tmp_path / "lenovo-thinksystem-sr630-pcf.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Lenovo Product Carbon Footprint (PCF) Information Sheet\n"
        "Product Carbon Footprint Value: 14064 kg of CO2e\n"
        "Life Cycle Detail by Component & Life Stage (Pie Chart): 89% Use\n",
    )
    # Draw >25 shapes so chart detector sees vector pie chart
    for i in range(30):
        page.draw_line((72 + i, 200), (72 + i, 240))
    doc.save(pdf_path)
    doc.close()

    # First ingest WITHOUT VLM -> cached with detected_not_extracted
    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf", enable_chart_vlm=False)
    doc_row = db.get_document(ing.document_id)
    assert doc_row is not None
    assert doc_row["chart_findings"][0]["status"] == "detected_not_extracted"

    class _FakeChartReader:
        def read_chart_page(self, *, page_number: int, png_bytes: bytes, page_text: str) -> dict:
            _ = png_bytes, page_text
            return {
                "page_number": page_number,
                "status": "extracted",
                "model": "fake-vlm",
                "charts": [
                    {
                        "chart_type": "pie",
                        "title": "Life Cycle Detail (Pie Chart)",
                        "unit": "%",
                        "series": [
                            {"label": "Transport", "value": "3%", "percentage": "3%"},
                            {"label": "Mainboard", "value": "6%", "percentage": "6%"},
                            {"label": "HDD", "value": "2%", "percentage": "2%"},
                            {"label": "Hardware use only", "value": "89%", "percentage": "89%"},
                        ],
                    }
                ],
            }

    enriched = enrich_cached_document_with_vlm(doc_row, db, chart_reader=_FakeChartReader())
    assert enriched["chart_findings"][0]["status"] == "extracted"
    assert any(
        str(t.get("table_id", "")).startswith("vlm-chart-")
        for t in enriched["parsed"].get("derived_tables", [])
    )

    # 3. End-to-end deterministic calculation: 2 servers * 14064 kg CO2e * 8% mfg = 2250.24 kg CO2e
    ledger_csv = tmp_path / "it_ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"IT-1,Lenovo ThinkSystem SR630,2,server,16000,USD,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    def _it_mock_factory(d_row: dict) -> MockExtractionClient:
        return MockExtractionClient(
            {
                "report_title": "Lenovo ThinkSystem SR630 PCF",
                "product_variants": [
                    {"variant_id": "v1", "product_name_raw": "SR630", "citation_ids": ["c1"]}
                ],
                "declared_units": [],
                "lifecycle_values": [
                    {
                        "value_id": "val-1",
                        "indicator_raw": "Product Carbon Footprint",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "cradle-to-grave",
                        "module_canonical": "cradle-to-grave",
                        "value_raw": "14064",
                        "value": "14064",
                        "unit_raw": "kg of CO2e",
                        "unit_canonical": "kg_CO2e",
                        "product_variant_id": "v1",
                        "scenario_id": "s1",
                        "reported_method": "PAIA",
                        "boundary_raw": "cradle_to_grave",
                        "citation_ids": ["c1"],
                        "mapping_status": "mapped",
                        "epistemic_status": "reported",
                    }
                ],
                "citations": [
                    {
                        "citation_id": "c1",
                        "document_id": d_row["document_id"],
                        "document_sha256": d_row["sha256"],
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Product Carbon Footprint Value: 14064 kg of CO2e",
                    }
                ],
                "uncertainties": [
                    {
                        "code": "CRADLE_TO_GRAVE_TOTAL",
                        "severity": "medium",
                        "message": "Report states total cradle-to-grave value only in text.",
                        "affected_field_paths": ["/lifecycle_values"],
                        "citation_ids": ["c1"],
                    }
                ],
                "composite_confidence": "0.95",
                "validation_status": "needs_review",
            }
        )

    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        client_factory=_it_mock_factory,
    )
    assert summary["supplier_specific_calculated"] == 1
    assert summary["hitl_flagged"] == 0
    expected_kg = Decimal("2") * Decimal("14064") * Decimal("0.08")
    assert abs(Decimal(summary["total_supplier_kg_co2e"]) - expected_kg) < Decimal("1e-9")
    # VLM chart-derived IT PCF gets graded theta=0.941667 (partial B_CLAIM_SUPPORT) and still auto-passes >= 0.90
    it_exts = db.list_run_extractions(summary["run_id"])
    assert it_exts[0]["theta"] == "0.941667"
    assert it_exts[0]["triage_state"] == "AUTO_PASSED"


def test_eu_comma_value_none_backfill_and_emissions_declared_unit_guard(tmp_path: Path) -> None:
    import pymupdf
    from src.extraction.client import MockExtractionClient

    # Verify (a) deterministic backfill of value=None when value_raw="1,40E+00" and
    # (b) declared_units containing canonical_unit="kg_CO2e" is ignored in favor of /piece on IT PCF.
    db = HarnessDB(tmp_path / "backfill.db")
    pdf_path = tmp_path / "membrane_epd.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "ENVIRONMENTAL PRODUCT DECLARATION\n"
        "Declared Unit: 1 m2 installed layer\n"
        "A1-A3 GWP-total: 1,40E+00 kg CO2 eq.\n",
    )
    doc.save(pdf_path)
    doc.close()

    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    ledger_csv = tmp_path / "ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"MEM-1,Vapour barrier,100,square foot membrane,500,USD,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    def _null_val_factory(d_row: dict) -> MockExtractionClient:
        return MockExtractionClient(
            {
                "report_title": "Vapour Barrier EPD",
                "product_variants": [
                    {"variant_id": "v1", "product_name_raw": "PF 2000", "citation_ids": ["c1"]}
                ],
                "declared_units": [
                    {
                        "raw_text": "1 m2 installed layer",
                        "quantity_raw": "1",
                        "quantity": "1",
                        "canonical_unit": "m^2",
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
                        "value_raw": "1,40E+00",
                        "value": None,
                        "unit_raw": "kg CO2 eq.",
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
                        "document_id": d_row["document_id"],
                        "document_sha256": d_row["sha256"],
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Declared Unit: 1 m2 installed layer\nA1-A3 GWP-total: 1,40E+00 kg CO2 eq.",
                    }
                ],
                "uncertainties": [],
                "composite_confidence": "0.95",
                "validation_status": "needs_review",
            }
        )

    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        client_factory=_null_val_factory,
    )
    assert summary["supplier_specific_calculated"] == 1
    expected_kg = Decimal("100") * Decimal("0.09290304") * Decimal("1.4")
    assert abs(Decimal(summary["total_supplier_kg_co2e"]) - expected_kg) < Decimal("1e-9")


def test_multi_variant_guard_and_percent_unit_filter(tmp_path: Path) -> None:
    import pymupdf
    from src.extraction.client import MockExtractionClient

    # 1. Multi-variant concrete EPD with 2 distinct A1-A3 GWP-total values must fail closed to HITL
    db = HarnessDB(tmp_path / "mv.db")
    pdf_path = tmp_path / "multi_mix.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Industry-Average Concrete EPD\nDeclared Unit: 1 m3\nMix A A1-A3: 320 kg CO2e\nMix B A1-A3: 450 kg CO2e\n",
    )
    doc.save(pdf_path)
    doc.close()

    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    ledger_csv = tmp_path / "mv_ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"MV-1,Ready-mix concrete,100,cubic yard,15000,USD,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    def _mv_factory(d_row: dict) -> MockExtractionClient:
        return MockExtractionClient(
            {
                "report_title": "Industry-Average Concrete EPD",
                "product_variants": [
                    {"variant_id": "v1", "product_name_raw": "Mix A", "citation_ids": ["c1"]},
                    {"variant_id": "v2", "product_name_raw": "Mix B", "citation_ids": ["c1"]},
                ],
                "declared_units": [
                    {
                        "raw_text": "1 m3",
                        "quantity_raw": "1",
                        "quantity": "1",
                        "canonical_unit": "m^3",
                        "unit_mapping_status": "mapped",
                        "functional_or_declared": "declared",
                        "epistemic_status": "reported",
                        "citation_ids": ["c1"],
                    }
                ],
                "lifecycle_values": [
                    {
                        "value_id": "val-a",
                        "indicator_raw": "GWP-total",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "A1-A3",
                        "module_canonical": "A1-A3",
                        "value_raw": "320",
                        "value": "320",
                        "unit_raw": "kg CO2e",
                        "unit_canonical": "kg_CO2e",
                        "product_variant_id": "v1",
                        "scenario_id": "s1",
                        "reported_method": "EN 15804+A2",
                        "boundary_raw": "cradle_to_gate",
                        "citation_ids": ["c1"],
                        "mapping_status": "mapped",
                        "epistemic_status": "reported",
                    },
                    {
                        "value_id": "val-b",
                        "indicator_raw": "GWP-total",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "A1-A3",
                        "module_canonical": "A1-A3",
                        "value_raw": "450",
                        "value": "450",
                        "unit_raw": "kg CO2e",
                        "unit_canonical": "kg_CO2e",
                        "product_variant_id": "v2",
                        "scenario_id": "s1",
                        "reported_method": "EN 15804+A2",
                        "boundary_raw": "cradle_to_gate",
                        "citation_ids": ["c1"],
                        "mapping_status": "mapped",
                        "epistemic_status": "reported",
                    },
                ],
                "citations": [
                    {
                        "citation_id": "c1",
                        "document_id": d_row["document_id"],
                        "document_sha256": d_row["sha256"],
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Declared Unit: 1 m3\nMix A A1-A3: 320 kg CO2e\nMix B A1-A3: 450 kg CO2e",
                    }
                ],
                "uncertainties": [],
                "composite_confidence": "0.95",
                "validation_status": "needs_review",
            }
        )

    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        client_factory=_mv_factory,
    )
    assert summary["supplier_specific_calculated"] == 0
    assert summary["hitl_flagged"] == 1
    mv_exts = db.list_run_extractions(summary["run_id"])
    assert mv_exts[0]["triage_state"] == "BLOCKED"


def test_v3_theta_two_tier_gating_threshold_knob_and_unit_bridge_block(tmp_path: Path) -> None:
    import pymupdf
    from src.extraction.client import MockExtractionClient
    from src.ingestion.pipeline import enrich_cached_document_with_vlm

    # 1. Cat. 2 SYN-0033-style IT PCF: unique grounded verbatim A1-A3 + low-severity AMBIGUOUS_VARIANT -> AUTO_PASSED (0.941667)
    db = HarnessDB(tmp_path / "v3_theta.db")
    it_pdf = tmp_path / "macbook_pcf.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Product Environmental Report\n"
        "Production: 137 kg CO2e per device\n"
        "Total lifecycle: 197 kg CO2e\n"
        "Lifecycle breakdown (Pie Chart): 70% Manufacturing, 30% Use\n",
    )
    for i in range(30):
        page.draw_line((72 + i, 200), (72 + i, 240))
    doc.save(it_pdf)
    doc.close()

    ing_it = ingest_file_to_db(it_pdf, db, parser_choice="pymupdf", enable_chart_vlm=False)
    ledger_csv = tmp_path / "it_ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"IT-33,Laptop 1TB,10,piece,20000,USD,{ing_it.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    def _syn33_factory(d_row: dict) -> MockExtractionClient:
        return MockExtractionClient(
            {
                "report_title": "Laptop Product Environmental Report",
                "product_variants": [
                    {"variant_id": "v1", "product_name_raw": "Laptop 1TB", "citation_ids": ["c1"]}
                ],
                "declared_units": [],
                "lifecycle_values": [
                    {
                        "value_id": "val-1",
                        "indicator_raw": "GWP-total",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "Production",
                        "module_canonical": "A1-A3",
                        "value_raw": "137",
                        "value": "137",
                        "unit_raw": "kg CO2e",
                        "unit_canonical": "kg_CO2e",
                        "product_variant_id": "v1",
                        "scenario_id": "s1",
                        "reported_method": "ISO 14040",
                        "boundary_raw": "cradle_to_gate",
                        "citation_ids": ["c1"],
                        "mapping_status": "mapped",
                        "epistemic_status": "reported",
                    }
                ],
                "citations": [
                    {
                        "citation_id": "c1",
                        "document_id": d_row["document_id"],
                        "document_sha256": d_row["sha256"],
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Production: 137 kg CO2e per device",
                    }
                ],
                "uncertainties": [
                    {
                        "code": "AMBIGUOUS_VARIANT",
                        "severity": "low",
                        "message": "Production breakdown shared across 16GB/24GB DRAM aliases.",
                        "affected_field_paths": ["/product_variants"],
                        "citation_ids": ["c1"],
                    }
                ],
                "composite_confidence": "0.92",
                "validation_status": "needs_review",
            }
        )

    res_33 = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        client_factory=_syn33_factory,
    )
    assert res_33["supplier_specific_calculated"] == 1
    assert res_33["hitl_flagged"] == 0
    ext_33 = db.list_run_extractions(res_33["run_id"])[0]
    assert ext_33["theta"] == "0.941667"
    assert ext_33["triage_state"] == "AUTO_PASSED"

    # 2. Compounding two soft partials (chart-derived share + low-severity AMBIGUOUS_VARIANT -> theta=0.883333):
    # routes to NEEDS_REVIEW at threshold=0.90, AUTO_PASSED when threshold=0.85
    class _ChartReader:
        def read_chart_page(self, *, page_number: int, png_bytes: bytes, page_text: str) -> dict:
            _ = png_bytes, page_text
            return {
                "page_number": page_number,
                "status": "extracted",
                "model": "fake-vlm",
                "charts": [
                    {
                        "chart_type": "pie",
                        "title": "Lifecycle share",
                        "unit": "%",
                        "series": [
                            {"label": "Manufacturing", "percentage": "70%"},
                            {"label": "Use", "percentage": "30%"},
                        ],
                    }
                ],
            }

    doc_row = db.get_document(ing_it.document_id)
    assert doc_row is not None
    enrich_cached_document_with_vlm(doc_row, db, chart_reader=_ChartReader())

    def _two_soft_factory(d_row: dict) -> MockExtractionClient:
        return MockExtractionClient(
            {
                "report_title": "Laptop Product Environmental Report",
                "product_variants": [
                    {"variant_id": "v1", "product_name_raw": "Laptop 1TB", "citation_ids": ["c1"]}
                ],
                "declared_units": [],
                "lifecycle_values": [
                    {
                        "value_id": "val-1",
                        "indicator_raw": "Total lifecycle",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "cradle-to-grave",
                        "module_canonical": "cradle-to-grave",
                        "value_raw": "197",
                        "value": "197",
                        "unit_raw": "kg CO2e",
                        "unit_canonical": "kg_CO2e",
                        "product_variant_id": "v1",
                        "scenario_id": "s1",
                        "reported_method": "ISO 14040",
                        "boundary_raw": "cradle_to_grave",
                        "citation_ids": ["c1"],
                        "mapping_status": "mapped",
                        "epistemic_status": "reported",
                    }
                ],
                "citations": [
                    {
                        "citation_id": "c1",
                        "document_id": d_row["document_id"],
                        "document_sha256": d_row["sha256"],
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Total lifecycle: 197 kg CO2e",
                    }
                ],
                "uncertainties": [
                    {
                        "code": "AMBIGUOUS_VARIANT",
                        "severity": "low",
                        "message": "Minor DRAM config alias.",
                        "affected_field_paths": ["/product_variants"],
                        "citation_ids": ["c1"],
                    }
                ],
                "composite_confidence": "0.90",
                "validation_status": "needs_review",
            }
        )

    res_90 = run_v2_pipeline(
        db,
        RunConfig(
            project_id="default",
            mode="default",
            model_provider="offline",
            hitl_threshold=Decimal("0.90"),
        ),
        client_factory=_two_soft_factory,
    )
    assert res_90["supplier_specific_calculated"] == 0
    assert res_90["hitl_flagged"] == 1
    ext_90 = db.list_run_extractions(res_90["run_id"])[0]
    assert ext_90["theta"] == "0.883333"
    assert ext_90["triage_state"] == "NEEDS_REVIEW"

    res_85 = run_v2_pipeline(
        db,
        RunConfig(
            project_id="default",
            mode="default",
            model_provider="offline",
            hitl_threshold=Decimal("0.85"),
        ),
        client_factory=_two_soft_factory,
    )
    assert res_85["supplier_specific_calculated"] == 1
    assert res_85["hitl_flagged"] == 0
    ext_85 = db.list_run_extractions(res_85["run_id"])[0]
    assert ext_85["theta"] == "0.883333"
    assert ext_85["triage_state"] == "AUTO_PASSED"

    # 3. Cat. 1 Post-judge unit-bridge block preserves extraction theta=1.000000 and sets BLOCKED + MISSING_UNIT_BRIDGE
    slab_pdf = tmp_path / "timber_slab.pdf"
    doc2 = pymupdf.open()
    p2 = doc2.new_page()
    p2.insert_text(
        (72, 72),
        "ENVIRONMENTAL PRODUCT DECLARATION\nDeclared Unit: 1 m3 timber\nA1-A3 GWP-total: 141.0 kg CO2e/m3\n",
    )
    doc2.save(slab_pdf)
    doc2.close()
    ing_slab = ingest_file_to_db(slab_pdf, db, parser_choice="pymupdf")
    slab_ledger = tmp_path / "slab_ledger.csv"
    slab_ledger.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"SLAB-1,Timber sheet,100,ft^2,5000,USD,{ing_slab.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(slab_ledger).items)

    res_bridge = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
    )
    assert res_bridge["supplier_specific_calculated"] == 0
    assert res_bridge["hitl_flagged"] == 1
    ext_bridge = db.list_run_extractions(res_bridge["run_id"])[0]
    assert ext_bridge["triage_state"] == "BLOCKED"
    assert ext_bridge["theta"] == "1.000000"
    assert bool(ext_bridge["provenance_complete"]) is True
    assert any("MISSING_UNIT_BRIDGE" in r for r in ext_bridge["reasons"])


def test_kie_pipeline_pause_and_sqlite_checkpoint_resume(tmp_path: Path) -> None:
    import threading

    import pytest

    db = HarnessDB(tmp_path / "pause_resume.db")
    pdf_path = tmp_path / "concrete_epd.pdf"
    _create_sample_epd_pdf(pdf_path)
    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")

    ledger_csv = tmp_path / "ledger_3.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"PR-001,Ready-mix concrete A,1000,kg,1000,USD,{ing.document_id}\n"
        f"PR-002,Ready-mix concrete B,2000,kg,2000,USD,{ing.document_id}\n"
        f"PR-003,Ready-mix concrete C,3000,kg,3000,USD,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    # 1. Pause cleanly after first KIE item completes
    pause_ev = threading.Event()
    call_count = 0

    def _on_event(_msg: str, _pct: float, stage: str) -> None:
        nonlocal call_count
        if stage in {"calc", "hitl"}:
            call_count += 1
            if call_count >= 1:
                pause_ev.set()

    paused_res = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        on_event=_on_event,
        pause_event=pause_ev,
    )
    run_id = paused_res["run_id"]
    assert paused_res["status"] == "paused"
    assert paused_res["kie_completed"] == 1
    assert paused_res["kie_remaining"] == 2
    assert paused_res["supplier_specific_calculated"] == 1
    assert Decimal(paused_res["total_supplier_kg_co2e"]) == Decimal("145.000")
    run_row = db.get_run(run_id)
    assert run_row is not None and run_row["status"] == "paused"
    assert db.list_completed_ledger_item_ids(run_id) == {"PR-001"}

    # 2. Resume from SQLite checkpoint — PR-001 must NOT be re-extracted or double-calculated
    resumed_stages: list[str] = []
    resumed_res = run_v2_pipeline(
        db,
        RunConfig(
            project_id="default",
            mode="default",
            model_provider="offline",
            resume_run_id=run_id,
        ),
        on_event=lambda _m, _p, stg: resumed_stages.append(stg),
    )
    assert resumed_res["run_id"] == run_id
    assert resumed_res["status"] == "completed"
    assert resumed_res["kie_completed"] == 3
    assert resumed_res["kie_remaining"] == 0
    assert resumed_res["spend_baseline_calculated"] == 3
    assert resumed_res["supplier_specific_calculated"] == 3
    assert resumed_stages.count("calc") == 2  # only PR-002 and PR-003 newly calculated
    # Exact total across all 3 items: (1000 + 2000 + 3000) * 0.145 = 870.000 kg CO2e
    assert Decimal(resumed_res["total_supplier_kg_co2e"]) == Decimal("870.000")
    assert len(db.list_run_extractions(run_id)) == 3
    calcs = db.list_run_calculations(run_id)
    assert sum(1 for c in calcs if c["method"] == "spend_based") == 3
    assert sum(1 for c in calcs if c["method"] == "supplier_specific") == 3
    finished_row = db.get_run(run_id)
    assert finished_row is not None and finished_row["status"] == "completed"

    # 3. Unknown resume_run_id raises ValueError
    with pytest.raises(ValueError, match="Cannot resume unknown run_id"):
        run_v2_pipeline(
            db,
            RunConfig(
                project_id="default",
                mode="default",
                model_provider="offline",
                resume_run_id="run-does-not-exist",
            ),
        )


def test_v3_decision_router_end_to_end_unit_eeio_and_prescreen(tmp_path: Path) -> None:
    import pymupdf
    from src.calculator.eeio import load_eeio_table
    from src.routing.decision_router import DecisionRouter

    db = HarnessDB(tmp_path / "decision_router.db")
    # 1. Valid EPD paired with novel ERP unit '25kg sack' + unmatched EEIO description
    epd_pdf = tmp_path / "mortar_epd.pdf"
    _create_sample_epd_pdf(epd_pdf)
    ing_epd = ingest_file_to_db(epd_pdf, db, parser_choice="pymupdf")

    # 2. Text-rich ECMA-370 Eco Declaration with ZERO CO2e data (should be pre-screened to BLOCKED)
    eco_pdf = tmp_path / "ecma370_eco.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            "THE ECO DECLARATION ECMA-370 Annex B2 Environmental Attributes\n"
            "Legal requirements, RoHS compliance, acoustic noise 24 dB, standby power 1.2 W.\n"
        )
        * 10,
    )
    doc.save(eco_pdf)
    doc.close()
    ing_eco = ingest_file_to_db(eco_pdf, db, parser_choice="pymupdf")

    ledger_csv = tmp_path / "router_ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"DR-001,Acme Ultrabond 9000,10,drum (25 kg net),5000,USD,{ing_epd.document_id}\n"
        f"DR-002,Acme Terminal 4200,5,piece,2500,USD,{ing_eco.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    eeio_catalog = load_eeio_table()
    first_factor_id = eeio_catalog[0].factor_id

    class _PipelineStubDecisionClient:
        model_id = "qwen/qwen3.7-flash:floor"

        def complete_json(
            self, *, system_prompt: str, user_prompt: str, max_tokens: int = 256
        ) -> dict:
            _ = max_tokens
            if "USEEIO factor_id" in system_prompt:
                return {"factor_id": first_factor_id, "confidence": 0.94, "rationale": "Matched catalog"}
            if "pre-screener" in system_prompt:
                return {
                    "verdict": "NON_PCF_NO_CO2E",
                    "confidence": 0.98,
                    "rationale": "ECMA-370 Annex B2 attributes only, no CO2e data.",
                }
            if "unit-routing classifier" in system_prompt:
                return {
                    "action": "unpack_package",
                    "canonical_unit": "kg",
                    "multiplier_raw": "25",
                    "confidence": 0.97,
                    "rationale": "25kg sack unpacks to 25 kg",
                }
            return {"category": "construction_epd", "confidence": 0.95, "rationale": "EPD"}

    router = DecisionRouter(_PipelineStubDecisionClient())
    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        decision_router=router,
    )
    # DR-001 calculated via routed 25kg sack: 10 * 25 kg * 0.145 kg_CO2e/kg = 36.250 kg CO2e
    assert summary["supplier_specific_calculated"] == 1
    assert summary["hitl_flagged"] == 1
    assert summary["prescreened_non_pcf"] == 1
    assert summary["decision_router_calls"] >= 3
    assert Decimal(summary["total_supplier_kg_co2e"]) == Decimal("36.250")

    exts = {e["ledger_item_id"]: e for e in db.list_run_extractions(summary["run_id"])}
    assert exts["DR-002"]["triage_state"] == "BLOCKED"
    assert any("NON_PCF_NO_CO2E" in r for r in exts["DR-002"]["reasons"])

    calcs = db.list_run_calculations(summary["run_id"])
    sup_calc = next(c for c in calcs if c["method"] == "supplier_specific")
    assert sup_calc["unit_conversion"]["decision_unit_routing"]["decision_model_id"] == "qwen/qwen3.7-flash:floor"
    spend_calc_1 = next(
        c for c in calcs if c["method"] == "spend_based" and c["ledger_item_id"] == "DR-001"
    )
    assert spend_calc_1["provenance"]["eeio_factor_id"] == first_factor_id
    assert spend_calc_1["provenance"]["eeio_routed_by_decision_model"] is True


def test_v3_thickness_bridge_3d_sheets_and_dimensional_gap_loop(tmp_path: Path) -> None:
    import pymupdf
    from src.pipeline.v2_runner import _parse_packaged_purchase_unit
    from src.routing.decision_router import DecisionRouter

    # 1. Deterministic 3D sheet unpacking ('19mm 4x8 ft sheet', '3/4 in 4x8 ft sheet', '1220 x 2440 x 18 mm board')
    q1, u1, _ = _parse_packaged_purchase_unit(Decimal("10"), "19mm 4x8 ft sheet")
    assert u1 == "m^3"
    expected_q1 = Decimal("10") * Decimal("0.019") * (Decimal("4") * Decimal("0.3048")) * (Decimal("8") * Decimal("0.3048"))
    assert abs(q1 - expected_q1) < Decimal("1e-12")

    q2, u2, _ = _parse_packaged_purchase_unit(Decimal("1"), "3/4 in 4x8 ft sheet")
    assert u2 == "m^3"
    expected_q2 = (Decimal("0.75") * Decimal("0.0254")) * (Decimal("4") * Decimal("0.3048")) * (Decimal("8") * Decimal("0.3048"))
    assert abs(q2 - expected_q2) < Decimal("1e-12")

    q3, u3, _ = _parse_packaged_purchase_unit(Decimal("2"), "1220 x 2440 x 18 mm board")
    assert u3 == "m^3"
    assert abs(q3 - (Decimal("2") * Decimal("1.22") * Decimal("2.44") * Decimal("0.018"))) < Decimal("1e-12")

    # 2. End-to-end pipeline: fixed-thickness EPD auto-resolves; thickness-range EPD fails closed with cited range
    db = HarnessDB(tmp_path / "thickness_loop.db")

    fixed_pdf = tmp_path / "fixed_board_epd.pdf"
    d1 = pymupdf.open()
    p1 = d1.new_page()
    p1.insert_text(
        (72, 72),
        "ENVIRONMENTAL PRODUCT DECLARATION\nDeclared Unit: 1 m3 board\n"
        "Nominal board thickness: 18 mm\nA1-A3 GWP-total: 200.0 kg CO2e/m3\n",
    )
    d1.save(fixed_pdf)
    d1.close()
    ing_fixed = ingest_file_to_db(fixed_pdf, db, parser_choice="pymupdf")

    range_pdf = tmp_path / "range_board_epd.pdf"
    d2 = pymupdf.open()
    p2 = d2.new_page()
    p2.insert_text(
        (72, 72),
        "ENVIRONMENTAL PRODUCT DECLARATION\nDeclared Unit: 1 m3 particleboard\n"
        "Product thickness range: EcoMaxx 10 - 38 mm\nA1-A3 GWP-total: 200.0 kg CO2e/m3\n",
    )
    d2.save(range_pdf)
    d2.close()
    ing_range = ingest_file_to_db(range_pdf, db, parser_choice="pymupdf")

    ledger_csv = tmp_path / "board_ledger.csv"
    ledger_csv.write_text(
        "item_id,description,quantity,unit,total_price,currency,linked_document_id\n"
        f"BD-FIXED,Particleboard panel,100,4x8 ft sheet,4000,USD,{ing_fixed.document_id}\n"
        f"BD-RANGE,Particleboard raw (Spanplatte roh),100,4x8 ft sheet,4000,USD,{ing_range.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    class _BridgeStubClient:
        model_id = "qwen/qwen3.7-flash:floor"

        def complete_json(
            self, *, system_prompt: str, user_prompt: str, max_tokens: int = 256
        ) -> dict:
            _ = max_tokens
            if "missing physical unit bridge" in system_prompt:
                if "18 mm" in user_prompt:
                    return {
                        "status": "single_grounded_value",
                        "source": "document",
                        "value_raw": "18",
                        "unit_raw": "mm",
                        "page_number": 1,
                        "evidence_excerpt": "Nominal board thickness: 18 mm",
                        "confidence": 0.97,
                        "rationale": "Single fixed thickness",
                    }
                return {
                    "status": "range_or_multiple",
                    "source": "document",
                    "range_or_options_raw": "EcoMaxx 10 - 38 mm",
                    "page_number": 1,
                    "evidence_excerpt": "Product thickness range: EcoMaxx 10 - 38 mm",
                    "confidence": 0.98,
                    "rationale": "EPD reports thickness range",
                }
            return {"category": "construction_epd", "confidence": 0.95, "rationale": "EPD"}

    summary = run_v2_pipeline(
        db,
        RunConfig(project_id="default", mode="default", model_provider="offline"),
        decision_router=DecisionRouter(_BridgeStubClient()),
    )
    assert summary["supplier_specific_calculated"] == 1
    assert summary["hitl_flagged"] == 1

    calcs = db.list_run_calculations(summary["run_id"])
    sup_calc = next(c for c in calcs if c["method"] == "supplier_specific")
    assert sup_calc["ledger_item_id"] == "BD-FIXED"
    expected_kg = (
        Decimal("100") * Decimal("32") * Decimal("0.09290304") * Decimal("0.018") * Decimal("200")
    )
    assert abs(Decimal(sup_calc["total_kg_co2e"]) - expected_kg) < Decimal("1e-6")
    assert sup_calc["unit_conversion"]["decision_bridge_lookup"]["value_raw"] == "18"
    assert sup_calc["unit_conversion"]["decision_bridge_lookup"]["unit_raw"] == "mm"

    exts = {e["ledger_item_id"]: e for e in db.list_run_extractions(summary["run_id"])}
    assert exts["BD-RANGE"]["triage_state"] == "BLOCKED"
    assert any(
        "MISSING_UNIT_BRIDGE" in r and "EcoMaxx 10 - 38 mm" in r and "(p. 1)" in r
        for r in exts["BD-RANGE"]["reasons"]
    )


def test_v4_family_skill_routing_and_expanded_useeio_sectors() -> None:
    from src.calculator.eeio import load_eeio_table
    from src.pipeline.v2_runner import _resolve_skill

    expected_skills = {
        "chemical": "chemical",
        "construction_epd": "construction_epd",
        "food_beverages": "food_beverages",
        "metal_mineral_plastic_glass": "metal_mineral_plastic_glass",
        "paper_plastic": "paper_plastic",
        "textiles": "textiles",
        "general_epd": "general_epd",
        "it_equipment_pcf": "it_equipment_pcf",
    }
    for cat, expected_id in expected_skills.items():
        skill = _resolve_skill(cat, None)
        assert skill.skill_id == expected_id

    catalog = load_eeio_table()
    assert catalog[0].factor_id == "USEEIO-327320"
    assert catalog[-1].factor_id == "USEEIO-236220"

    assert match_eeio_factor("Tartaric Acid industrial chemical").factor.factor_id == "USEEIO-325199"
    assert match_eeio_factor("AQUOXIL laundry disinfectant detergent").factor.factor_id == "USEEIO-325611"
    assert match_eeio_factor("Yogurt Yomo Food Service dairy").factor.factor_id == "USEEIO-311511"
    assert match_eeio_factor("Fresh boneless bovine beef meat").factor.factor_id == "USEEIO-311611"
    assert match_eeio_factor("Organic chicken breast poultry").factor.factor_id == "USEEIO-311615"
    assert match_eeio_factor("Canned peaches in light syrup").factor.factor_id == "USEEIO-311421"
    assert match_eeio_factor("Coloured PE flexible film packaging").factor.factor_id == "USEEIO-326112"
    assert match_eeio_factor("Flint glass beverage bottle 750ml").factor.factor_id == "USEEIO-327213"
    assert match_eeio_factor("Recycled polyester Re-PET yarn").factor.factor_id == "USEEIO-313110"
    assert match_eeio_factor("Laminated coated automotive windshield").factor.factor_id == "USEEIO-336390"


def test_v4_capstone_multicategory_disaggregation_and_kg_normalization(tmp_path: Path) -> None:
    import csv as _csv

    import pymupdf
    from src.extraction.client import MockExtractionClient

    def _write_pdf(path: Path, body: str) -> Path:
        pdf_doc = pymupdf.open()
        page = pdf_doc.new_page()
        page.insert_text((72, 72), body)
        pdf_doc.save(path)
        pdf_doc.close()
        return path

    db = HarnessDB(tmp_path / "v4_modes.db")

    chem_pdf = _write_pdf(
        tmp_path / "chem.pdf",
        "Environmental Product Declaration\nAQUOXIL\nDeclared unit: 1 kg\nLifecycle Module A1-A3 GWP-total: 0.50 kg CO2e/kg\nUpstream 0.30 Core 0.20 kg CO2e/kg",
    )
    metal_pdf = _write_pdf(
        tmp_path / "metal.pdf",
        "Environmental Product Declaration\nAluminium Ingot\nDeclared unit: 1 metric ton\nLifecycle Module A1-A3 GWP-total: 2540 kg CO2e/t",
    )
    chem_doc = ingest_file_to_db(chem_pdf, db, parser_choice="pymupdf")
    metal_doc = ingest_file_to_db(metal_pdf, db, parser_choice="pymupdf")
    db.update_document_category(chem_doc.document_id, "chemical")
    db.update_document_category(metal_doc.document_id, "metal_mineral_plastic_glass")

    db.upsert_ground_truth(
        document_id=chem_doc.document_id,
        annotator="pcfbench",
        category="chemical",
        expected={"gwp_value": "0.5", "gwp_unit": "kg_CO2e/kg"},
    )
    db.upsert_ground_truth(
        document_id=metal_doc.document_id,
        annotator="pcfbench",
        category="metal_mineral_plastic_glass",
        expected={"gwp_value": "2.54", "gwp_unit": "kg_CO2e/kg"},
    )

    ledger_csv = tmp_path / "v4_ledger.csv"
    ledger_csv.write_text(
        "item_id,description,supplier,purchase_date,quantity,unit,unit_price,total_price,currency,eeio_sector,linked_document_id\n"
        f"V4-001,AQUOXIL laundry disinfectant,ECOSI,2026-03-01,500,kg,4.20,2100.00,USD,USEEIO-325611,{chem_doc.document_id}\n"
        f"V4-002,Aluminium ingot EN AB44100,Intals,2026-03-02,2,metric ton,2650.00,5300.00,USD,USEEIO-331313,{metal_doc.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(ledger_csv).items)

    # Run pipeline with split A1+A3 (0.30 + 0.20 = 0.50 kg_CO2e/kg) and per-tonne (2540 kg_CO2e/metric_ton -> 2.54 kg_CO2e/kg)
    def _mock_factory(doc_row: dict) -> MockExtractionClient:
        if doc_row["document_id"] == chem_doc.document_id:
            return MockExtractionClient(
                {
                    "report_title": "AQUOXIL EPD",
                    "product_variants": [
                        {"variant_id": "v1", "product_name_raw": "AQUOXIL", "citation_ids": ["c1"]}
                    ],
                    "declared_units": [
                        {
                            "raw_text": "1 kg",
                            "quantity_raw": "1",
                            "quantity": "1",
                            "canonical_unit": "kg",
                            "unit_mapping_status": "mapped",
                            "functional_or_declared": "declared",
                            "epistemic_status": "reported",
                            "citation_ids": ["c1"],
                        }
                    ],
                    "lifecycle_values": [
                        {
                            "value_id": "val-a1",
                            "indicator_raw": "GWP-fossil",
                            "indicator_canonical": "GWP-fossil",
                            "module_raw": "Upstream",
                            "module_canonical": "A1",
                            "value_raw": "0.30",
                            "value": "0.30",
                            "unit_raw": "kg CO2e/kg",
                            "unit_canonical": "kg_CO2e/kg",
                            "product_variant_id": "v1",
                            "scenario_id": "scen-1",
                            "reported_method": "EN 15804+A2",
                            "boundary_raw": "cradle_to_gate",
                            "citation_ids": ["c1"],
                            "mapping_status": "mapped",
                            "epistemic_status": "reported",
                        },
                        {
                            "value_id": "val-a3",
                            "indicator_raw": "GWP-fossil",
                            "indicator_canonical": "GWP-fossil",
                            "module_raw": "Core",
                            "module_canonical": "A3",
                            "value_raw": "0.20",
                            "value": "0.20",
                            "unit_raw": "kg CO2e/kg",
                            "unit_canonical": "kg_CO2e/kg",
                            "product_variant_id": "v1",
                            "scenario_id": "scen-1",
                            "reported_method": "EN 15804+A2",
                            "boundary_raw": "cradle_to_gate",
                            "citation_ids": ["c1"],
                            "mapping_status": "mapped",
                            "epistemic_status": "reported",
                        },
                    ],
                    "citations": [
                        {
                            "citation_id": "c1",
                            "document_id": chem_doc.document_id,
                            "document_sha256": chem_doc.sha256,
                            "source_artifact_id": "a1",
                            "page_number": 1,
                            "element_id": "p1-b0",
                            "text_excerpt": "Declared unit: 1 kg\nLifecycle Module A1-A3 GWP-total: 0.50 kg CO2e/kg\nUpstream 0.30 Core 0.20 kg CO2e/kg",
                        }
                    ],
                    "uncertainties": [],
                    "composite_confidence": "0.96",
                    "validation_status": "needs_review",
                }
            )
        return MockExtractionClient(
            {
                "report_title": "Aluminium Ingot EPD",
                "product_variants": [
                    {
                        "variant_id": "v1",
                        "product_name_raw": "Aluminium Ingot",
                        "citation_ids": ["c1"],
                    }
                ],
                "declared_units": [
                    {
                        "raw_text": "1 metric ton",
                        "quantity_raw": "1",
                        "quantity": "1",
                        "canonical_unit": "metric_ton",
                        "unit_mapping_status": "mapped",
                        "functional_or_declared": "declared",
                        "epistemic_status": "reported",
                        "citation_ids": ["c1"],
                    }
                ],
                "lifecycle_values": [
                    {
                        "value_id": "val-1",
                        "indicator_raw": "GWP-fossil",
                        "indicator_canonical": "GWP-fossil",
                        "module_raw": "A1-A3",
                        "module_canonical": "A1-A3",
                        "value_raw": "2540",
                        "value": "2540",
                        "unit_raw": "kg CO2e/t",
                        "unit_canonical": "kg_CO2e/metric_ton",
                        "product_variant_id": "v1",
                        "scenario_id": "scen-1",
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
                        "document_id": metal_doc.document_id,
                        "document_sha256": metal_doc.sha256,
                        "source_artifact_id": "a1",
                        "page_number": 1,
                        "element_id": "p1-b0",
                        "text_excerpt": "Declared unit: 1 metric ton\nLifecycle Module A1-A3 GWP-total: 2540 kg CO2e/t",
                    }
                ],
                "uncertainties": [],
                "composite_confidence": "0.97",
                "validation_status": "needs_review",
            }
        )

    run_summary = run_v2_pipeline(
        db,
        RunConfig(
            project_id="default",
            mode="default",
            model_provider="offline",
            enable_chart_vlm=False,
            enable_decision_router=False,
        ),
        client_factory=_mock_factory,
    )
    cached_by_doc = {
        str(e["document_id"]): e for e in db.list_run_extractions(run_summary["run_id"])
    }
    assert cached_by_doc[chem_doc.document_id]["skill_id"] == "chemical"
    assert cached_by_doc[metal_doc.document_id]["skill_id"] == "metal_mineral_plastic_glass"

    chem_score = evaluate_skill_against_ground_truth(
        db,
        skill_path=Path("src/skills/chemical.v1.json"),
        model_provider="offline",
        category_filter="chemical",
        cached_extractions=cached_by_doc,
    )
    assert chem_score["documents_evaluated"] == 1
    assert chem_score["f1"] == "1.0000"

    metal_score = evaluate_skill_against_ground_truth(
        db,
        skill_path=Path("src/skills/metal_mineral_plastic_glass.v1.json"),
        model_provider="offline",
        category_filter="metal_mineral_plastic_glass",
        cached_extractions=cached_by_doc,
    )
    assert metal_score["documents_evaluated"] == 1
    assert metal_score["f1"] == "1.0000"

    # Full run_capstone_benchmark disaggregates dynamically across both categories + all_categories
    cap_dir = tmp_path / "cap_v4"
    cap = run_capstone_benchmark(
        db,
        tiers=[
            {
                "tier": "midtier",
                "provider": "offline",
                "model_id": "offline-midtier",
                "model_version": "1.0",
            }
        ],
        output_dir=cap_dir,
        enable_chart_vlm=False,
        enable_decision_router=False,
    )
    by_cat = cap["tiers"][0]["by_category"]
    assert set(by_cat.keys()) == {"chemical", "metal_mineral_plastic_glass", "all_categories"}
    assert by_cat["chemical"]["documents"] == 1
    assert by_cat["metal_mineral_plastic_glass"]["documents"] == 1
    assert by_cat["all_categories"]["documents"] == 2
    assert by_cat["all_categories"]["f1"] == "1.0000"

    with (cap_dir / "capstone_metrics.csv").open(encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    assert {r["corpus_type"] for r in rows} == {
        "chemical",
        "metal_mineral_plastic_glass",
        "all_categories",
    }


def test_step2_generalizable_fixes_units_modules_reasoning_and_vlm_tables(tmp_path: Path) -> None:
    import pymupdf
    from src.calculator.units import map_unit
    from src.evaluation.pcfbench_cv import _aggregate_indicator_claims, _classify_module_text
    from src.extraction.client import _build_openrouter_extra_body
    from src.extraction.parsers import _select_relevant_pages
    from src.ingestion.parsers import LayoutTable, TableCell
    from src.ingestion.pipeline import enrich_cached_document_with_vlm
    from src.pipeline.v2_runner import _classify_v2_module, parsed_document_from_db

    # 1. Subscript-reordered CO2e PDF extraction artifacts map cleanly
    assert map_unit("kg CO eq 2").canonical == "kg_CO2e"
    assert map_unit("kg CO eq. 2").canonical == "kg_CO2e"
    assert map_unit("kg CO₂ eq").canonical == "kg_CO2e"
    assert map_unit("g CO eq 2").canonical == "g_CO2e"
    assert map_unit("t CO eq 2").canonical == "metric_ton_CO2e"

    # 2. Explicit EN 15804 module tokens take priority over generic 'core'/'upstream'
    assert _classify_module_text("Upstream A1") == "A1"
    assert _classify_module_text("Core A2") == "A2"
    assert _classify_module_text("Core A3") == "A3"
    assert _classify_v2_module("Core A2") == "A2"
    assert _classify_v2_module("Core A3") == "A3"

    # 3. Universal distinct-subcolumn summation on same page & variant (non-food EPD)
    class _FakeClaim:
        def __init__(self, mod_raw: str, mod_canon: str, val: str, var_id: str = "v1") -> None:
            self.module_raw = mod_raw
            self.module_canonical = mod_canon
            self.value = Decimal(val)
            self.product_variant_id = var_id
            self.citation_ids = ("c1",)

    sub_claims = [
        _FakeClaim("A1 (Raw material production)", "A1", "0.303"),
        _FakeClaim("A1 (Auxiliary materials)", "A1", "0.0126"),
        _FakeClaim("A1 (Packaging production)", "A1", "0.00702"),
        _FakeClaim("A2 (Raw material transport)", "A2", "0.0413"),
        _FakeClaim("A2 (Packaging transport)", "A2", "0.000114"),
        _FakeClaim("A3 (Production)", "A3", "0.763"),
        # Second variant on same page must NOT be summed into v1
        _FakeClaim("A1 (Variant 2 raw)", "A1", "9.999", var_id="v2"),
    ]
    agg = _aggregate_indicator_claims(sub_claims, allow_multi_subcolumn=True)
    assert agg is not None
    expected_sum = (
        Decimal("0.303")
        + Decimal("0.0126")
        + Decimal("0.00702")
        + Decimal("0.0413")
        + Decimal("0.000114")
        + Decimal("0.763")
    )
    assert agg[0] == expected_sum

    # 4. OpenRouter reasoning-effort cap: qwen3 & gpt-5 default to 'low'; deepseek & gemini omit default cap
    ds_body = _build_openrouter_extra_body("deepseek/deepseek-v4.1-flash-1017:floor", None)
    assert ds_body == {"usage": {"include": True}}
    qwen_body = _build_openrouter_extra_body("qwen/qwen3.5-flash-02-23:floor", None)
    assert qwen_body == {"usage": {"include": True}, "reasoning": {"effort": "low"}}
    qwen_omitted = _build_openrouter_extra_body(
        "qwen/qwen3.5-flash-02-23:floor", None, force_omit_reasoning=True
    )
    assert qwen_omitted == {"usage": {"include": True}}
    gpt5_body = _build_openrouter_extra_body("openai/gpt-5-nano:floor", None)
    assert gpt5_body == {"usage": {"include": True}, "reasoning": {"effort": "low"}}
    gem_body = _build_openrouter_extra_body("google/gemini-4-argon:floor", None)
    assert gem_body == {"usage": {"include": True}}
    explicit_body = _build_openrouter_extra_body("google/gemini-4-argon:floor", "medium")
    assert explicit_body == {"usage": {"include": True}, "reasoning": {"effort": "medium"}}

    # 5. Raster-table EPD triggers transcribe_image_tables_with_vlm inside enrich_cached_document_with_vlm
    pdf_path = tmp_path / "raster_table_epd.pdf"
    pdf_doc = pymupdf.open()
    for pno in range(1, 9):
        pg = pdf_doc.new_page()
        if pno == 1:
            pg.insert_text((72, 72), "Environmental Product Declaration\nAluminium Billet")
        elif pno == 2:
            pg.insert_text((72, 72), "Declared unit: 1 kg of finished aluminium billet")
        elif pno == 6:
            pg.insert_text((72, 72), "Results of the environmental performance indicators")
        else:
            pg.insert_text((72, 72), f"General background page {pno}")
    pdf_doc.save(pdf_path)
    pdf_doc.close()

    db = HarnessDB(tmp_path / "vlm_table_test.db")
    ing = ingest_file_to_db(pdf_path, db, parser_choice="pymupdf")
    db.update_document_category(ing.document_id, "metal_mineral_plastic_glass")
    doc_row = db.get_document(ing.document_id)
    assert doc_row is not None

    called = {"count": 0}

    def _fake_transcriber(_path: Path, _parsed: object) -> tuple[LayoutTable, ...]:
        called["count"] += 1
        return (
            LayoutTable(
                table_id="vlm-p6-t1",
                page_number=6,
                header_rows=(("Indicator", "Unit", "A1-A3"),),
                cells=(
                    TableCell("vlm-p6-t1-r0-c0", "Indicator", 0, 0),
                    TableCell("vlm-p6-t1-r0-c1", "Unit", 0, 1),
                    TableCell("vlm-p6-t1-r0-c2", "A1-A3", 0, 2),
                    TableCell("vlm-p6-t1-r1-c0", "GWP-fossil", 1, 0),
                    TableCell("vlm-p6-t1-r1-c1", "kg CO2 eq", 1, 1),
                    TableCell("vlm-p6-t1-r1-c2", "15.0", 1, 2),
                ),
            ),
        )

    enriched = enrich_cached_document_with_vlm(doc_row, db, table_transcriber=_fake_transcriber)
    assert called["count"] == 1
    assert enriched["provenance"]["vision_table_vlm_enriched"] is True
    assert enriched["provenance"]["vision_table_pages"] == [6]
    assert enriched["provenance"]["vision_table_count"] == 1

    # Verify page 6 is now unconditionally retained by _select_relevant_pages
    kept_pages = _select_relevant_pages(parsed_document_from_db(enriched))
    assert 6 in kept_pages

    # Calling again is a cached no-op (zero duplicate VLM calls)
    enrich_cached_document_with_vlm(enriched, db, table_transcriber=_fake_transcriber)
    assert called["count"] == 1


def test_step5_run_scoped_capstone_report_figures_and_no_cross_run_aggregation(
    tmp_path: Path,
) -> None:
    import csv as _csv

    import pymupdf
    from src.evaluation.modes import generate_capstone_report_from_runs

    db = HarnessDB(tmp_path / "run_scoped.db")
    pdf_path = tmp_path / "epd_scoped.pdf"
    pdf_doc = pymupdf.open()
    pg = pdf_doc.new_page()
    pg.insert_text(
        (72, 72),
        "Environmental Product Declaration\nTartaric Acid\nDeclared unit: 1 kg\nLifecycle Module A1-A3 GWP-total: 5.48 kg CO2e/kg",
    )
    pdf_doc.save(pdf_path)
    pdf_doc.close()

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
        f"SC-001,Tartaric Acid retarder,Bioking,2026-03-01,1000,kg,4.00,4000.00,USD,USEEIO-325199,{ing.document_id}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(lcsv).items)

    # Execute TWO separate benchmarks in the same DB (Run A and Run B)
    run_a = run_capstone_benchmark(
        db,
        tiers=[
            {
                "tier": "frontier",
                "provider": "offline",
                "model_id": "offline-run-a",
                "model_version": "1.0",
            }
        ],
        output_dir=tmp_path / "out_a",
        enable_chart_vlm=False,
        enable_decision_router=False,
    )
    run_b = run_capstone_benchmark(
        db,
        tiers=[
            {
                "tier": "mid",
                "provider": "offline",
                "model_id": "offline-run-b",
                "model_version": "1.0",
            }
        ],
        output_dir=tmp_path / "out_b",
        enable_chart_vlm=False,
        enable_decision_router=False,
    )
    rid_a = run_a["run_ids"][0]
    rid_b = run_b["run_ids"][0]
    assert rid_a != rid_b

    # Verify Run B report strictly contains ONLY Run B (never aggregates Run A!)
    assert run_b["run_ids"] == [rid_b]
    assert len(run_b["tiers"]) == 1
    assert run_b["tiers"][0]["model_id"] == "offline-run-b"

    # Regenerate report strictly for Run A alone and verify zero Run B contamination
    regen_dir = tmp_path / "regen_a"
    regen = generate_capstone_report_from_runs(db, run_ids=[rid_a], output_dir=regen_dir)
    assert regen["run_ids"] == [rid_a]
    assert len(regen["tiers"]) == 1
    assert regen["tiers"][0]["run_id"] == rid_a

    # Verify all enriched CSVs, Markdown reports, and 4 high-DPI PNG figures exist
    for expected_file in (
        "method.md",
        "results.md",
        "discussion.md",
        "capstone_metrics.csv",
        "capstone_tier_summary.csv",
        "capstone_per_document.csv",
        "capstone_summary.json",
    ):
        assert (regen_dir / expected_file).is_file(), f"Missing {expected_file}"

    for png_name in (
        "tier_cost_accuracy_pareto.png",
        "pcfbench_scoring_comparison.png",
        "category_tier_f1_heatmap.png",
        "matched_scope_ghg_materiality.png",
        "hitl_failure_taxonomy.png",
    ):
        png_path = regen_dir / "figures" / png_name
        assert png_path.is_file(), f"Missing figure {png_name}"
        assert png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    # Confirm Run B's ID never leaks into Run A's regenerated report
    res_md_text = (regen_dir / "results.md").read_text(encoding="utf-8")
    assert rid_b not in res_md_text
    assert rid_a in res_md_text
    assert "Official PCFBench Task 7 Scoring" in res_md_text
    assert "pcfbench_scoring_comparison.png" in res_md_text
    assert "Official PCFBench Task 7 Scoring" in (regen_dir / "discussion.md").read_text(
        encoding="utf-8"
    )
    with (regen_dir / "capstone_tier_summary.csv").open(encoding="utf-8") as fh:
        tier_rows = list(_csv.DictReader(fh))
    assert len(tier_rows) == 1
    assert tier_rows[0]["run_id"] == rid_a
    assert tier_rows[0]["pcfbench_all_cov"] == "1/1"
    assert tier_rows[0]["pcfbench_all_within_2x"] == "1.000000"
    assert tier_rows[0]["pcfbench_ver_cov"] == "1/1"
    assert tier_rows[0]["pcfbench_ver_within_2x"] == "1.000000"
    # Verify per-document unsnapped PCFBench columns exist
    with (regen_dir / "capstone_per_document.csv").open(encoding="utf-8") as fh:
        doc_rows = list(_csv.DictReader(fh))
    assert len(doc_rows) == 1
    assert doc_rows[0]["frontier_pred_gwp_raw"] == "5.48"
    assert doc_rows[0]["frontier_rel_err"] == "0.000000"
    assert doc_rows[0]["frontier_within_2x"] == "true"
    assert doc_rows[0]["frontier_within_5x"] == "true"
    # Matched-scope GHG check: 1000 kg * 5.48 kg_CO2e/kg = 5.48 tCO2e vs $4000 * 1.280 = 5.12 tCO2e
    assert Decimal(tier_rows[0]["matched_supplier_t_co2e"]) == Decimal("5.4800")
    assert Decimal(tier_rows[0]["matched_spend_t_co2e"]) == Decimal("5.1200")
    # Per-doc latency persisted by v2_runner
    exts_a = db.list_run_extractions(rid_a)
    assert "latency_s" in exts_a[0]["provenance"]


def test_self_healing_truncation_empty_skeleton_and_short_ton(tmp_path: Path) -> None:
    import csv as _csv

    import pymupdf
    from src.calculator.units import convert_activity, map_unit
    from src.evaluation.modes import generate_capstone_report_from_runs

    # 1. Exact NIST US short ton unit support (2000 lb = 907.18474 kg)
    assert map_unit("short ton").canonical == "short_ton"
    assert map_unit("us tons").canonical == "short_ton"
    assert convert_activity(Decimal("1"), "short ton", "kg") == Decimal("907.18474")
    assert convert_activity(Decimal("14"), "short ton", "kg") == Decimal("12700.58636")

    # 2. Build 3 test EPDs: (a) truncation -> heals at 32768, (b) empty skeleton -> heals, (c) explicit AMBIGUOUS_VARIANT -> stops immediately
    db = HarnessDB(tmp_path / "self_heal.db")
    doc_ids: dict[str, tuple[str, str]] = {}
    for key in ("trunc", "empty", "ambig"):
        p = tmp_path / f"{key}.pdf"
        pdf_doc = pymupdf.open()
        pg = pdf_doc.new_page()
        pg.insert_text(
            (72, 72),
            f"Environmental Product Declaration\nProduct {key}\nDeclared unit: 1 kg\nLifecycle Module A1-A3 GWP-total: 15.0 kg CO2e/kg",
        )
        pdf_doc.save(p)
        pdf_doc.close()
        ing = ingest_file_to_db(p, db, parser_choice="pymupdf")
        db.update_document_category(ing.document_id, "metal_mineral_plastic_glass")
        db.upsert_ground_truth(
            document_id=ing.document_id,
            annotator="pcfbench",
            category="metal_mineral_plastic_glass",
            expected={"gwp_value": "15", "gwp_unit": "kg_CO2e/kg"},
        )
        doc_ids[key] = (ing.document_id, ing.sha256)

    lcsv = tmp_path / "sh_ledger.csv"
    lcsv.write_text(
        "item_id,description,supplier,purchase_date,quantity,unit,unit_price,total_price,currency,eeio_sector,linked_document_id\n"
        f"SH-TRUNC,Aluminium Billet Trunc,SOMET,2026-05-14,2,short ton,3120.00,6240.00,USD,USEEIO-331313,{doc_ids['trunc'][0]}\n"
        f"SH-EMPTY,Aluminium Billet Empty,SOMET,2026-05-15,1000,kg,3.12,3120.00,USD,USEEIO-331313,{doc_ids['empty'][0]}\n"
        f"SH-AMBIG,Aluminium Billet Ambig,SOMET,2026-05-16,1000,kg,3.12,3120.00,USD,USEEIO-331313,{doc_ids['ambig'][0]}\n",
        encoding="utf-8",
    )
    db.replace_ledger_items("default", load_flexible_ledger(lcsv).items)

    observed_overrides: dict[str, list[dict]] = {"trunc": [], "empty": [], "ambig": []}

    def _valid_payload(doc_id: str, doc_sha: str, key: str) -> dict:
        return {
            "report_title": f"Product {key} EPD",
            "product_variants": [
                {"variant_id": "v1", "product_name_raw": f"Product {key}", "citation_ids": ["c1"]}
            ],
            "declared_units": [
                {
                    "raw_text": "1 kg",
                    "quantity_raw": "1",
                    "quantity": "1",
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
                    "value_raw": "15.0",
                    "value": "15.0",
                    "unit_raw": "kg CO2e/kg",
                    "unit_canonical": "kg_CO2e/kg",
                    "product_variant_id": "v1",
                    "scenario_id": "scen-1",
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
                    "document_id": doc_id,
                    "document_sha256": doc_sha,
                    "source_artifact_id": "a1",
                    "page_number": 1,
                    "element_id": "p1-b0",
                    "text_excerpt": "Declared unit: 1 kg\nLifecycle Module A1-A3 GWP-total: 15.0 kg CO2e/kg",
                }
            ],
            "uncertainties": [],
            "composite_confidence": "0.96",
            "validation_status": "needs_review",
        }

    class _HealingTestClient:
        def __init__(self, key: str, doc_id: str, doc_sha: str) -> None:
            self.key = key
            self.doc_id = doc_id
            self.doc_sha = doc_sha
            self.calls = 0

        def extract(self, *, request: dict, system_prompt: str) -> dict:
            _ = system_prompt
            self.calls += 1
            observed_overrides[self.key].append(dict(request.get("_runtime_overrides") or {}))
            if self.key == "trunc" and self.calls == 1:
                raise RuntimeError("The output is incomplete due to a max_tokens length limit.")
            if self.key == "empty" and self.calls == 1:
                return {
                    "report_title": "Product empty EPD",
                    "product_variants": [],
                    "declared_units": [],
                    "lifecycle_values": [],
                    "citations": [],
                    "uncertainties": [],
                    "composite_confidence": "0.20",
                    "validation_status": "needs_review",
                }
            if self.key == "ambig":
                return {
                    "report_title": "Product ambig EPD",
                    "product_variants": [],
                    "declared_units": [],
                    "lifecycle_values": [],
                    "citations": [],
                    "uncertainties": [
                        {
                            "code": "AMBIGUOUS_VARIANT",
                            "severity": "high",
                            "message": "Multiple product variants present.",
                            "affected_field_paths": ["/product_variants"],
                            "citation_ids": [],
                        }
                    ],
                    "composite_confidence": "0.30",
                    "validation_status": "needs_review",
                }
            return _valid_payload(self.doc_id, self.doc_sha, self.key)

    def _factory(doc_row: dict) -> _HealingTestClient:
        did = doc_row["document_id"]
        for k, (tid, tsha) in doc_ids.items():
            if tid == did:
                return _HealingTestClient(k, tid, tsha)
        raise AssertionError("Unexpected doc")

    summary = run_v2_pipeline(
        db,
        RunConfig(
            project_id="default",
            mode="capstone",
            model_tier="budget",
            model_provider="offline",
            model_id="qwen/qwen3.5-flash-02-23:floor",
            enable_chart_vlm=False,
            enable_decision_router=False,
        ),
        client_factory=_factory,
    )
    assert summary["supplier_specific_calculated"] == 2
    assert summary["hitl_flagged"] == 1

    # Verify runtime parameter escalations
    assert observed_overrides["trunc"][0]["max_tokens"] == 16384
    assert observed_overrides["trunc"][1]["max_tokens"] == 32768
    assert observed_overrides["empty"][0]["max_tokens"] == 16384
    assert observed_overrides["empty"][1]["max_tokens"] == 24576
    assert observed_overrides["empty"][1]["force_omit_reasoning"] is True
    # Safety stop: AMBIGUOUS_VARIANT never retried!
    assert len(observed_overrides["ambig"]) == 1

    # Verify short ton calculation succeeded on SH-TRUNC: 2 short ton * 907.18474 kg * 15 kg_CO2e/kg = 27215.5422 kg CO2e
    calcs = {
        c["ledger_item_id"]: c
        for c in db.list_run_calculations(summary["run_id"])
        if c["method"] == "supplier_specific"
    }
    assert Decimal(calcs["SH-TRUNC"]["total_kg_co2e"]) == Decimal("2") * Decimal("907.18474") * Decimal("15.0")

    # Verify self_healing_events persisted in provenance and surfaced in Capstone report
    exts = {e["ledger_item_id"]: e for e in db.list_run_extractions(summary["run_id"])}
    assert exts["SH-TRUNC"]["provenance"]["self_healing_events"][0]["trigger"] == "max_tokens_truncation"
    assert exts["SH-TRUNC"]["provenance"]["self_healing_events"][0]["recovered"] is True
    assert exts["SH-EMPTY"]["provenance"]["self_healing_events"][0]["trigger"] == "empty_skeleton"
    assert exts["SH-EMPTY"]["provenance"]["self_healing_events"][0]["recovered"] is True
    assert exts["SH-AMBIG"]["provenance"]["self_healing_events"] == []

    rep_dir = tmp_path / "sh_report"
    generate_capstone_report_from_runs(db, run_ids=[summary["run_id"]], output_dir=rep_dir)
    with (rep_dir / "capstone_tier_summary.csv").open(encoding="utf-8") as fh:
        row = next(_csv.DictReader(fh))
    assert row["self_healed_triggered"] == "2"
    assert row["self_healed_recovered"] == "2"
    assert "2/2" in (rep_dir / "results.md").read_text(encoding="utf-8")
    assert "Self-Healing Extraction Recovery" in (rep_dir / "discussion.md").read_text(encoding="utf-8")
