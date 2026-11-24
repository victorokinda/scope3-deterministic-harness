"""Tests for PCFBench hybrid 40-Test + 5-Fold CV split, Deterministic-Divide scoring, and skill archiving."""

from __future__ import annotations

import hashlib
import json
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from src.cli import app
from src.evaluation.pcfbench_cv import build_hybrid_split, evaluate_pcfbench_split, values_match
from src.extraction.skills import (
    archive_and_update_skill,
    list_archived_skills,
    rollback_skill,
    select_skill_by_id,
)
from typer.testing import CliRunner


def _make_epd_pdf(path: Path, text: str) -> str:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(path)
    doc.close()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _setup_synthetic_pcfbench(root: Path, count: int = 12) -> None:
    pdf_dir = root / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    categories = [
        ("Food & beverages", "food_beverages"),
        ("Chemical products", "chemical"),
        ("Metal, mineral, plastic & glass products", "metal_mineral_plastic_glass"),
    ]
    items = []
    for i in range(count):
        cat_name, fam = categories[i % len(categories)]
        rec_id = f"id-{i:04d}"
        pdf_path = pdf_dir / f"epd{i:04d}.pdf"
        # Even items declare directly in kg_CO2e/kg; odd items declare per metric_ton (requires deterministic calc!)
        if i % 2 == 0:
            txt = f"EPD {i}\nProduct: Item {i}\nDeclared Unit: 1 kg\nGWP-total A1-A3: 1.75 kg CO2e/kg\n"
        else:
            txt = f"EPD {i}\nProduct: Item {i}\nDeclared Unit: 1 tonne\nGWP-total A1-A3: 1750 kg CO2e/metric_ton\n"
        sha = _make_epd_pdf(pdf_path, txt)
        items.append(
            {
                "id": rec_id,
                "epd_code": f"epd{i:04d}",
                "source_url": f"https://environdec.com/library/epd{i:04d}",
                "product_name": f"Item {i}",
                "description": f"Test product {i}",
                "quantity_unit": "kilogram",
                "product_category": cat_name,
                "family_skill": fam,
                "expected_output": {"kgco2e": 1.75},
                "pdf_path": str(pdf_path),
                "sha256": sha,
                "status": "downloaded",
                "error": None,
            }
        )
    (root / "fetch_manifest.json").write_text(
        json.dumps(
            {"summary": {"total_rows": count, "ready_pdfs": count}, "items": items}, indent=2
        ),
        encoding="utf-8",
    )


def test_hybrid_split_is_stratified_disjoint_and_locked(tmp_path: Path) -> None:
    _setup_synthetic_pcfbench(tmp_path, count=15)
    split = build_hybrid_split(tmp_path, test_size=5, n_folds=5, seed=42)
    assert split["locked_test_size"] == 5
    assert split["cv_total_size"] == 10
    test_set = set(split["locked_test_ids"])
    cv_ids = [rid for fold in split["cv_folds"].values() for rid in fold]
    assert len(cv_ids) == 10
    assert test_set.isdisjoint(cv_ids)

    # Refuses silent overwrite without force=True
    with pytest.raises(FileExistsError):
        build_hybrid_split(tmp_path, test_size=5, n_folds=5)


def test_evaluate_cv_direct_and_deterministic_conversion_with_zero_leakage(tmp_path: Path) -> None:
    _setup_synthetic_pcfbench(tmp_path, count=10)
    build_hybrid_split(tmp_path, test_size=4, n_folds=3, seed=7)

    # Locked test requires explicit confirmation
    with pytest.raises(PermissionError):
        evaluate_pcfbench_split(tmp_path, split="test", confirm_locked_test=False)

    seen_requests: list[dict[str, Any]] = []

    class InspectingClient:
        def __init__(self, safe_case: dict[str, Any]) -> None:
            # Verify expected_output is NEVER present in the case dict
            assert "expected_output" not in safe_case
            self.safe_case = safe_case

        def extract(self, *, request: dict[str, Any], system_prompt: str) -> dict[str, Any]:
            _ = system_prompt
            seen_requests.append(request)
            assert "expected_output" not in json.dumps(request)
            doc_id = request["document"]["document_id"]
            doc_sha = request["document"]["document_sha256"]
            page0 = request["document"]["pages"][0]
            if "blocks" in page0 and page0["blocks"]:
                text = page0["blocks"][0]["text"]
                elem_id = page0["blocks"][0]["block_id"]
            else:
                text = page0.get("text", "")
                elem_id = "p1-b1"
            is_tonne = "1750" in text
            val_raw = "1750" if is_tonne else "1.75"
            unit = "kg_CO2e/metric_ton" if is_tonne else "kg_CO2e/kg"
            du = "metric_ton" if is_tonne else "kg"
            return {
                "report_title": f"EPD {doc_id}",
                "product_variants": [
                    {
                        "variant_id": "v1",
                        "product_name_raw": self.safe_case["product_name"],
                        "citation_ids": ["c1"],
                    }
                ],
                "declared_units": [
                    {
                        "raw_text": f"1 {du}",
                        "quantity_raw": "1",
                        "quantity": "1",
                        "canonical_unit": du,
                        "unit_mapping_status": "mapped",
                        "functional_or_declared": "declared",
                        "epistemic_status": "reported",
                        "citation_ids": ["c1"],
                    }
                ],
                "conversion_properties": [],
                "lifecycle_values": [
                    {
                        "value_id": "val-1",
                        "indicator_raw": "GWP-total",
                        "indicator_canonical": "GWP-total",
                        "module_raw": "A1-A3",
                        "module_canonical": "A1-A3",
                        "value_raw": val_raw,
                        "value": val_raw,
                        "unit_raw": unit,
                        "unit_canonical": unit,
                        "product_variant_id": "v1",
                        "scenario_id": "s1",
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
                        "source_artifact_id": "art-1",
                        "page_number": 1,
                        "element_id": elem_id,
                        "text_excerpt": text[:160],
                    }
                ],
                "uncertainties": [],
                "composite_confidence": "0.99",
                "validation_status": "needs_review",
            }

    report = evaluate_pcfbench_split(
        tmp_path,
        split="cv",
        model_provider="mock",
        model_id="mock-opt",
        model_version="1.0",
        client_factory=InspectingClient,
    )
    assert report["total_evaluated"] == 6
    assert report["total_passed"] == 6
    assert report["average_fold_pass_rate"] == 1.0
    assert report["deterministic_conversions_used"] >= 1
    assert seen_requests

    # Explicit final locked test run
    test_report = evaluate_pcfbench_split(
        tmp_path,
        split="test",
        confirm_locked_test=True,
        model_provider="mock",
        model_id="mock-opt",
        model_version="1.0",
        client_factory=InspectingClient,
    )
    assert test_report["total_evaluated"] == 4
    assert test_report["total_passed"] == 4


def test_skill_archiving_version_bump_and_rollback(tmp_path: Path) -> None:
    skills_copy = tmp_path / "skills"
    shutil.copytree(Path("src/skills"), skills_copy)

    orig = select_skill_by_id("food_beverages", skills_dir=skills_copy)
    prior_archives = len(list_archived_skills("food_beverages", skills_dir=skills_copy))
    major, minor, patch = (int(p) for p in orig.version.split("."))
    expected_next = f"{major}.{minor}.{patch + 1}"

    raw = json.loads((skills_copy / "food_beverages.v1.json").read_text(encoding="utf-8"))
    raw["terminology_rules"].append("check table footnotes for packaging weight")
    _, archived = archive_and_update_skill("food_beverages", raw, skills_dir=skills_copy)
    assert archived.is_file()
    assert len(list_archived_skills("food_beverages", skills_dir=skills_copy)) == prior_archives + 1

    bumped = select_skill_by_id("food_beverages", skills_dir=skills_copy)
    assert bumped.version == expected_next
    assert bumped.sha256 != orig.sha256

    rollback_skill("food_beverages", skills_dir=skills_copy)
    restored = select_skill_by_id("food_beverages", skills_dir=skills_copy)
    assert restored.version == orig.version
    assert restored.sha256 == orig.sha256


def test_values_match_and_cli_pcfbench_commands() -> None:
    assert values_match(Decimal("1.7500"), 1.75) is True
    assert values_match(Decimal("1.752"), 1.75) is True
    assert values_match(Decimal("2.10"), 1.75) is False

    res = CliRunner().invoke(app, ["pcfbench", "--help"])
    assert res.exit_code == 0
    for cmd in ("fetch", "split", "evaluate", "archive-skill", "rollback-skill"):
        assert cmd in res.stdout


def test_deterministic_upstream_plus_core_aggregation_and_quarantined_conversion_prop(
    tmp_path: Path,
) -> None:
    from src.evaluation.pcfbench_cv import resolve_kgco2e_per_kg
    from src.extraction.client import MockExtractionClient, extract
    from src.extraction.profiles import ExtractionProfile
    from src.ingestion.parsers import LayoutBlock, ParsedDocument, ParsedPage

    doc_sha = "c" * 64
    doc = ParsedDocument(
        document_id="epd-disagg",
        document_sha256=doc_sha,
        parser_name="pymupdf",
        parser_version="1.0",
        configuration={},
        pages=(
            ParsedPage(
                1,
                "600",
                "800",
                0,
                (
                    LayoutBlock(
                        "p1-b1",
                        "text",
                        "Declared unit: 1 kg. Density: 1.10 g/cm3. GWP-fossil Upstream: 2.93 Core: 0.376 kg CO2e.",
                        1,
                    ),
                ),
            ),
        ),
    )
    payload = {
        "report_title": "Disaggregated Chemical EPD",
        "product_variants": [
            {"variant_id": "v1", "product_name_raw": "Resin", "citation_ids": ["c1"]}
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
        # Simulate unauthorized in-model density conversion (1.10 g/cm3 -> 1100 kg/m3)
        "conversion_properties": [
            {
                "property_id": "p1",
                "property_name_raw": "Density",
                "property_name_canonical": "density",
                "value_raw": "1.10",
                "value": "1100",
                "unit_raw": "g/cm3",
                "mapping_status": "mapped",
                "epistemic_status": "reported",
                "citation_ids": ["c1"],
            }
        ],
        "lifecycle_values": [
            {
                "value_id": "val-up",
                "indicator_raw": "GWP-fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Upstream",
                "module_canonical": "A1",
                "value_raw": "2.93",
                "value": "2.93",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "product_variant_id": "v1",
                "scenario_id": "s1",
                "citation_ids": ["c1"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            {
                "value_id": "val-core",
                "indicator_raw": "GWP-fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Core",
                "module_canonical": "A3",
                "value_raw": "0.376",
                "value": "0.376",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "product_variant_id": "v1",
                "scenario_id": "s1",
                "citation_ids": ["c1"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
        ],
        "citations": [
            {
                "citation_id": "c1",
                "document_id": "epd-disagg",
                "document_sha256": doc_sha,
                "source_artifact_id": "art-1",
                "page_number": 1,
                "element_id": "p1-b1",
                "text_excerpt": "Declared unit: 1 kg. Density: 1.10 g/cm3. GWP-fossil Upstream: 2.93 Core: 0.376 kg CO2e.",
            }
        ],
    }
    from src.models.config import ModelConfig

    skill = select_skill_by_id("chemical")
    profile = ExtractionProfile(
        profile_id="p",
        version="1.0.0",
        purpose="test",
        requested_fields=(
            "report_title",
            "product_variants",
            "declared_units",
            "conversion_properties",
            "lifecycle_values",
        ),
        decimal_separator=".",
        thousands_separator=",",
    )
    ext = extract(
        doc,
        profile,
        skill,
        ModelConfig(provider="mock", model_id="m", model_version="1"),
        client=MockExtractionClient(payload),
    )
    # Bad conversion_property was quarantined rather than trusted or crashing the GWP claim
    assert len(ext.conversion_properties) == 0
    assert any(u.code == "CONVERSION_PROPERTY_QUARANTINED" for u in ext.uncertainties)

    # Deterministic aggregator sums Upstream (2.93) + Core (0.376) = 3.306 kg CO2e/kg!
    val, tag, conv_used, err = resolve_kgco2e_per_kg(ext, prefer_indicator="GWP-fossil")
    assert err is None
    assert conv_used is True
    assert val == Decimal("3.306")


def test_module_raw_precedence_and_auxiliary_claim_quarantine() -> None:
    """Upstream/Core mislabeled as A1-A3 still sums A1+A3; bad auxiliary citation is quarantined."""
    from src.evaluation.pcfbench_cv import resolve_kgco2e_per_kg
    from src.extraction.client import MockExtractionClient, extract
    from src.extraction.profiles import ExtractionProfile
    from src.ingestion.parsers import LayoutBlock, ParsedDocument, ParsedPage
    from src.models.config import ModelConfig

    doc_sha = "c" * 64
    doc = ParsedDocument(
        document_id="epd-mislabeled",
        document_sha256=doc_sha,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(
                1,
                "100",
                "100",
                0,
                (
                    LayoutBlock(
                        "p1-b1",
                        "text",
                        "Declared unit: 1 kg. GWP-fossil Upstream: 1.02 Core: 0.0304 kg CO2e.",
                        1,
                    ),
                ),
            ),
        ),
    )
    payload = {
        "report_title": "Mislabeled Module + Bad Aux Citation EPD",
        "declared_units": [
            {
                "raw_text": "1 kg",
                "canonical_unit": "kg",
                "quantity_raw": "1",
                "quantity": "1",
                "unit_mapping_status": "mapped",
                "functional_or_declared": "declared",
                "citation_ids": ["c1"],
                "epistemic_status": "reported",
            }
        ],
        "lifecycle_values": [
            {
                "value_id": "v1",
                "indicator_raw": "GWP-fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Upstream",
                "module_canonical": "A1-A3",  # Deliberately mislabeled by LLM
                "value_raw": "1.02",
                "value": "1.02",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "product_variant_id": "var1",
                "scenario_id": "scen1",
                "citation_ids": ["c1"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            {
                "value_id": "v2",
                "indicator_raw": "GWP-fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Core",
                "module_canonical": "A1-A3",  # Deliberately mislabeled by LLM
                "value_raw": "0.0304",
                "value": "0.0304",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "product_variant_id": "var1",
                "scenario_id": "scen1",
                "citation_ids": ["c1"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            {
                "value_id": "v_aux_bad",
                "indicator_raw": "GWP-biogenic",
                "indicator_canonical": "GWP-biogenic",
                "module_raw": "Module D",
                "module_canonical": "D",
                "value_raw": "-0.999",
                "value": "-0.999",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "product_variant_id": "var1",
                "scenario_id": "scen1",
                "citation_ids": ["c_bad"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
        ],
        "citations": [
            {
                "citation_id": "c1",
                "document_id": "epd-mislabeled",
                "document_sha256": doc_sha,
                "source_artifact_id": "art-1",
                "page_number": 1,
                "element_id": "p1-b1",
                "text_excerpt": "Declared unit: 1 kg. GWP-fossil Upstream: 1.02 Core: 0.0304 kg CO2e.",
            },
            {
                "citation_id": "c_bad",
                "document_id": "epd-mislabeled",
                "document_sha256": doc_sha,
                "source_artifact_id": "art-1",
                "page_number": 1,
                "element_id": "p1-b1",
                "text_excerpt": "Hallucinated Module D row -0.999 not in PDF",
            },
        ],
    }
    skill = select_skill_by_id("chemical")
    profile = ExtractionProfile(
        profile_id="p",
        version="1.0.0",
        purpose="test",
        requested_fields=("report_title", "declared_units", "lifecycle_values"),
        decimal_separator=".",
        thousands_separator=",",
    )
    ext = extract(
        doc,
        profile,
        skill,
        ModelConfig(provider="mock", model_id="m", model_version="1"),
        client=MockExtractionClient(payload),
    )
    assert len(ext.lifecycle_values) == 2
    assert any(u.code == "LIFECYCLE_CLAIM_QUARANTINED" for u in ext.uncertainties)
    assert any(u.code == "CITATION_QUARANTINED" for u in ext.uncertainties)
    val, tag, conv_used, err = resolve_kgco2e_per_kg(ext, prefer_indicator="GWP-fossil")
    assert err is None
    assert val == Decimal("1.0504")
    assert "A1+A3" in (tag or "")


def test_multi_subcolumn_upstream_sum_and_gram_co2e_conversion() -> None:
    """Food PCR multi-subcolumn Upstream (e.g. Agriculture + Packaging) sums without bilingual duplication; g CO2 eq./kg converts cleanly."""
    from src.evaluation.pcfbench_cv import resolve_kgco2e_per_kg
    from src.extraction.client import MockExtractionClient, extract
    from src.extraction.profiles import ExtractionProfile
    from src.ingestion.parsers import LayoutBlock, ParsedDocument, ParsedPage
    from src.models.config import ModelConfig

    doc_sha = "f" * 64
    doc = ParsedDocument(
        document_id="epd-food-subcols",
        document_sha256=doc_sha,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(
                11,
                "100",
                "100",
                0,
                (
                    LayoutBlock(
                        "p11-b1",
                        "text",
                        "GWP Fossile: Grano 0.223 Ingredienti 1.399 Imballaggio 0.480 Core 0.283 kg CO2e/kg",
                        11,
                    ),
                ),
            ),
            ParsedPage(
                18,
                "100",
                "100",
                0,
                (
                    LayoutBlock(
                        "p18-b1",
                        "text",
                        "GWP Fossil: Wheat 0.223 Ingredients 1.399 Packaging 0.480 Croissant 0.283 kg CO2e/kg",
                        18,
                    ),
                ),
            ),
        ),
    )
    payload = {
        "report_title": "Bilingual Food EPD",
        "declared_units": [],
        "lifecycle_values": [
            # Italian p11 duplicate (should NOT be double-counted with English p18!)
            {
                "value_id": "it1",
                "indicator_raw": "GWP Fossile",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Upstream - Grano",
                "module_canonical": "A1",
                "value_raw": "0.223",
                "value": "0.223",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "citation_ids": ["c11"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            # English p18 full 4 sub-columns
            {
                "value_id": "en1",
                "indicator_raw": "GWP Fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Upstream - Wheat",
                "module_canonical": "A1",
                "value_raw": "0.223",
                "value": "0.223",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "citation_ids": ["c18"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            {
                "value_id": "en2",
                "indicator_raw": "GWP Fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Upstream - Ingredients",
                "module_canonical": "A1",
                "value_raw": "1.399",
                "value": "1.399",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "citation_ids": ["c18"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            {
                "value_id": "en3",
                "indicator_raw": "GWP Fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Upstream - Packaging",
                "module_canonical": "A1",
                "value_raw": "0.480",
                "value": "0.480",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "citation_ids": ["c18"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
            {
                "value_id": "en4",
                "indicator_raw": "GWP Fossil",
                "indicator_canonical": "GWP-fossil",
                "module_raw": "Core - Croissant",
                "module_canonical": "A3",
                "value_raw": "0.283",
                "value": "0.283",
                "unit_raw": "kg CO2e",
                "unit_canonical": "kg_CO2e",
                "citation_ids": ["c18"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            },
        ],
        "citations": [
            {
                "citation_id": "c11",
                "document_id": "epd-food-subcols",
                "document_sha256": doc_sha,
                "source_artifact_id": "art-1",
                "page_number": 11,
                "element_id": "p11-b1",
                "text_excerpt": "GWP Fossile: Grano 0.223 Ingredienti 1.399 Imballaggio 0.480 Core 0.283 kg CO2e/kg",
            },
            {
                "citation_id": "c18",
                "document_id": "epd-food-subcols",
                "document_sha256": doc_sha,
                "source_artifact_id": "art-1",
                "page_number": 18,
                "element_id": "p18-b1",
                "text_excerpt": "GWP Fossil: Wheat 0.223 Ingredients 1.399 Packaging 0.480 Croissant 0.283 kg CO2e/kg",
            },
        ],
    }
    skill = select_skill_by_id("food_beverages")
    profile = ExtractionProfile(
        profile_id="p",
        version="1.0.0",
        purpose="test",
        requested_fields=("report_title", "declared_units", "lifecycle_values"),
        decimal_separator=".",
        thousands_separator=",",
    )
    ext = extract(
        doc,
        profile,
        skill,
        ModelConfig(provider="mock", model_id="m", model_version="1"),
        client=MockExtractionClient(payload),
    )
    # Also verifies fallback_declared_unit="kilogram" resolves bare kg_CO2e -> kg_CO2e/kg
    val, tag, conv_used, err = resolve_kgco2e_per_kg(
        ext,
        prefer_indicator="GWP-fossil",
        fallback_declared_unit="kilogram",
        allow_multi_subcolumn=True,
    )
    assert err is None
    assert val == Decimal("2.385")

    # Non-food (allow_multi_subcolumn=False) keeps only primary A1 + A3 (0.223 + 0.283 = 0.506)
    val_single, _, _, err_single = resolve_kgco2e_per_kg(
        ext,
        prefer_indicator="GWP-fossil",
        fallback_declared_unit="kilogram",
        allow_multi_subcolumn=False,
    )
    assert err_single is None
    assert val_single == Decimal("0.506")

    # Verify g CO2 eq./kg deterministic conversion & bare g/kg numerator repair
    from src.calculator.units import convert_activity
    from src.evaluation.pcfbench_cv import _normalize_gwp_unit_numerator

    assert _normalize_gwp_unit_numerator("g/kg") == "g_CO2e/kg"
    assert _normalize_gwp_unit_numerator("kg_CO2e/kg", unit_raw="g CO2 eq.") == "g_CO2e/kg"
    assert convert_activity(Decimal("886"), "g CO2 eq.", "kg_CO2e") == Decimal("0.886")
    assert "A1+A3" in (tag or "")
