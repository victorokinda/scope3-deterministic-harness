"""Unit tests for official Watershed-Climate PCFBench EPD scoring (epd.py)."""

from __future__ import annotations

import math

import pytest
from src.evaluation.pcfbench_scoring import (
    is_within_factor,
    run_mean_relative_error,
    run_median_abs_relative_error,
    run_within_factor_2,
    run_within_factor_5,
    score_relative_error,
    summarize_pcfbench_scores,
)


def test_score_relative_error_edge_cases() -> None:
    assert score_relative_error(None, 10.0) is None
    assert score_relative_error(10.0, None) is None
    assert score_relative_error(10.0, 0.0) is None
    assert score_relative_error(10.0, 10.0) == pytest.approx(0.0)
    assert score_relative_error(12.5, 10.0) == pytest.approx(0.25)
    assert score_relative_error(5.0, 10.0) == pytest.approx(-0.5)
    # Sub-0.5% delta is preserved unsnapped (e.g. 0.3% diff -> +0.003, never 0.0)
    assert score_relative_error(10.03, 10.0) == pytest.approx(0.003)


def test_symmetric_within_factor_bounds() -> None:
    # Strict symmetric 2x: 0.5 < pred/truth < 2.0 (rel_err in (-0.5, +1.0))
    assert is_within_factor(None, 2.0) is None
    assert is_within_factor(0.0, 2.0) is True
    assert is_within_factor(-0.49, 2.0) is True  # ratio = 0.51 > 0.5
    assert is_within_factor(0.99, 2.0) is True  # ratio = 1.99 < 2.0
    # Exact boundary (|log2(0.5)| == 1.0 and |log2(2.0)| == 1.0) is NOT strictly < log2(2)
    assert is_within_factor(-0.5, 2.0) is False
    assert is_within_factor(1.0, 2.0) is False
    # Asymmetric trap: pred = 0.1 * truth -> rel_err = -0.9 -> ratio = 0.1 (10x off!), NOT within 2x or 5x
    assert is_within_factor(-0.9, 2.0) is False
    assert is_within_factor(-0.9, 5.0) is False
    # Non-positive predicted ratio (pred <= 0 -> rel_err <= -1.0) is always False
    assert is_within_factor(-1.0, 5.0) is False
    assert is_within_factor(-1.5, 5.0) is False
    # Strict symmetric 5x: 0.2 < pred/truth < 5.0 (rel_err in (-0.8, +4.0))
    assert is_within_factor(-0.79, 5.0) is True  # ratio = 0.21
    assert is_within_factor(3.99, 5.0) is True  # ratio = 4.99
    assert is_within_factor(-0.8, 5.0) is False
    assert is_within_factor(4.0, 5.0) is False

    with pytest.raises(ValueError):
        is_within_factor(0.0, 1.0)


def test_upstream_aggregate_functions_and_empty_behavior() -> None:
    # Empty / all-None returns 0.0 verbatim per upstream epd.py
    assert run_median_abs_relative_error([]) == 0.0
    assert run_median_abs_relative_error([None, None]) == 0.0
    assert run_mean_relative_error([None]) == 0.0
    assert run_within_factor_2([None]) == 0.0
    assert run_within_factor_5([None]) == 0.0

    # Mixed list with None: None dropped from upstream epd.py denominators
    # rel_errs: 0.0 (ratio 1.0 -> 2x & 5x), 0.5 (ratio 1.5 -> 2x & 5x),
    #           2.0 (ratio 3.0 -> 5x only), -0.9 (ratio 0.1 -> neither)
    vals = [0.0, 0.5, 2.0, -0.9, None]
    assert run_median_abs_relative_error(vals) == pytest.approx((0.5 + 0.9) / 2.0)
    assert run_mean_relative_error(vals) == pytest.approx((0.0 + 0.5 + 2.0 - 0.9) / 4.0)
    assert run_within_factor_2(vals) == pytest.approx(2 / 4)
    assert run_within_factor_5(vals) == pytest.approx(3 / 4)


def test_summarize_pcfbench_scores_reports_coverage_and_full_corpus_penalty() -> None:
    # 2 exact matches, 2 abstentions (None): epd.py Within 2x = 1.0, Full-Corpus = 0.5
    s = summarize_pcfbench_scores([0.0, 0.003, None, None])
    assert s["total_items"] == 4
    assert s["scored_items"] == 2
    assert s["coverage_pct"] == 50.0
    assert s["median_abs_re"] == pytest.approx(0.0015)
    assert s["mean_re"] == pytest.approx(0.0015)
    assert s["within_2x"] == pytest.approx(1.0)
    assert s["within_5x"] == pytest.approx(1.0)
    assert s["within_2x_count"] == 2
    assert s["within_2x_full_corpus"] == pytest.approx(0.5)
    assert s["within_5x_full_corpus"] == pytest.approx(0.5)

    # All-None summary safely reports None for evaluated-only metrics and 0.0 for full-corpus
    empty_s = summarize_pcfbench_scores([None, None])
    assert empty_s["scored_items"] == 0
    assert empty_s["coverage_pct"] == 0.0
    assert empty_s["median_abs_re"] is None
    assert empty_s["within_2x"] is None
    assert empty_s["within_2x_full_corpus"] == 0.0
    assert math.isfinite(empty_s["within_5x_full_corpus"])


def test_raw_unsnapped_kgco2e_preserves_sub_half_percent_delta() -> None:
    from pathlib import Path

    from src.evaluation.modes import (
        _extract_normalized_comparable_fields,
        _extract_raw_normalized_kgco2e,
    )
    from src.extraction.skills import load_skill
    from src.models.extraction import EPDExtractionResult

    ext = EPDExtractionResult.model_validate(
        {
            "extraction_id": "ext-unsnap",
            "document_id": "doc-unsnap",
            "document_sha256": "a" * 64,
            "category": "construction_epd",
            "decision_purpose": "benchmark_evaluation",
            "extraction_profile_id": "v2-test",
            "extraction_profile_version": "1.0.0",
            "schema_version": "2.0.0",
            "skill_id": "chemical",
            "skill_version": "1.0.0",
            "skill_sha256": "b" * 64,
            "model_provider": "offline",
            "model_id": "offline-test",
            "model_version_or_digest": "1.0",
            "inference_parameters": {"temperature": 0},
            "generated_at": "2026-11-30T00:00:00Z",
            "attempt_number": 1,
            "report_title": "Test EPD",
            "product_variants": [
                {"variant_id": "v1", "product_name_raw": "Acid", "citation_ids": ["c1"]}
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
                    "value_raw": "10.03",
                    "value": "10.03",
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
                    "document_id": "doc-unsnap",
                    "document_sha256": "a" * 64,
                    "source_artifact_id": "a1",
                    "page_number": 1,
                    "element_id": "p1-b0",
                    "text_excerpt": "GWP-total A1-A3: 10.03 kg CO2e/kg",
                }
            ],
            "uncertainties": [],
            "composite_confidence": "0.95",
            "validation_status": "validated",
        }
    )
    skill = load_skill(Path("src/skills/chemical.v1.json"))
    exp = {"gwp_value": "10.0", "gwp_unit": "kg_CO2e/kg"}

    # Comparable fields snap 10.03 -> "10.0" within 0.5% tolerance for F1 TP counting
    comp = _extract_normalized_comparable_fields(ext, exp, skill)
    assert comp["gwp_value"] == "10.0"

    # Official PCFBench raw extraction NEVER snaps: preserves 10.03 -> rel_err = +0.003
    raw_val = _extract_raw_normalized_kgco2e(ext, exp, skill)
    assert raw_val == pytest.approx(10.03)
    assert score_relative_error(raw_val, 10.0) == pytest.approx(0.003)
