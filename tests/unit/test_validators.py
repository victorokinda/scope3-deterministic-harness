from src.verification.validators import ValidationContext, validate_extraction

CONTEXT_GATES = (
    "declared_unit",
    "product_variant",
    "method_indicator_boundary",
    "lifecycle_completeness",
    "scenario_selection",
    "factor_data_quality",
    "hybrid_component_overlap",
    "category_policy",
    "acquisition_year",
    "spend_normalization",
    "dimensional_plausibility",
    "lineage_resolution",
    "table_cell_linkage",
    "distinction",
)


def test_validation_checks_source_integrity_and_detects_ambiguity() -> None:
    report = validate_extraction(
        {
            "document_id": "doc",
            "document_sha256": "a" * 64,
            "required_fields": ["lifecycle_values"],
            "lifecycle_values": [{"value": "1.2", "value_raw": "1.2", "citation_ids": ["c"]}],
            "citations": [{"citation_id": "c", "document_id": "doc", "document_sha256": "a" * 64}],
            "ambiguities": ["AMBIGUOUS_SCENARIO"],
        },
        ValidationContext(),
    )
    assert report.by_id("source_integrity").passed
    assert report.ambiguities == ("AMBIGUOUS_SCENARIO",)


def test_hard_failure_prevents_calculation() -> None:
    report = validate_extraction({"document_id": "doc", "lifecycle_values": []})
    assert not report.calculation_allowed
    assert any(not item.passed for item in report.checks if item.hard_gate)


def test_every_context_gate_fails_closed_when_fact_is_missing() -> None:
    report = validate_extraction({"document_id": "doc", "lifecycle_values": []})
    assert all(not report.by_id(gate).passed for gate in CONTEXT_GATES)
    complete = validate_extraction(
        {"document_id": "doc", "lifecycle_values": []},
        ValidationContext(facts=dict.fromkeys(CONTEXT_GATES, True)),
    )
    assert all(complete.by_id(gate).passed for gate in CONTEXT_GATES)


def test_numeric_fidelity_accepts_european_comma_scientific_notation() -> None:
    report = validate_extraction(
        {
            "document_id": "doc-eu",
            "document_sha256": "b" * 64,
            "required_fields": ["lifecycle_values"],
            "lifecycle_values": [
                {"value": "56.3", "value_raw": "5,63E+01", "citation_ids": ["c1"]},
                {"value": "1234.56", "value_raw": "1,234.56", "citation_ids": ["c1"]},
            ],
            "citations": [
                {"citation_id": "c1", "document_id": "doc-eu", "document_sha256": "b" * 64}
            ],
        },
        ValidationContext(facts=dict.fromkeys(CONTEXT_GATES, True)),
    )
    assert report.by_id("numeric_fidelity").passed
    assert report.calculation_allowed


def test_numeric_fidelity_rejects_mismatched_values() -> None:
    report = validate_extraction(
        {
            "document_id": "doc-bad",
            "document_sha256": "c" * 64,
            "required_fields": ["lifecycle_values"],
            "lifecycle_values": [
                {"value": "56.4", "value_raw": "5,63E+01", "citation_ids": ["c1"]},
            ],
            "citations": [
                {"citation_id": "c1", "document_id": "doc-bad", "document_sha256": "c" * 64}
            ],
        },
        ValidationContext(facts=dict.fromkeys(CONTEXT_GATES, True)),
    )
    assert not report.by_id("numeric_fidelity").passed
    assert not report.calculation_allowed


def test_two_tier_soft_gates_and_evidence_anchored_severity_gating() -> None:
    from decimal import Decimal

    from src.triage.router import route_case
    from src.verification.judge import judge_extraction

    base_extraction = {
        "document_id": "doc-soft",
        "document_sha256": "d" * 64,
        "report_title": "IT PCF",
        "required_fields": ["report_title", "lifecycle_values"],
        "lifecycle_values": [{"value": "137", "value_raw": "137", "citation_ids": ["c1"]}],
        "citations": [{"citation_id": "c1", "document_id": "doc-soft", "document_sha256": "d" * 64}],
        "uncertainties": [
            {
                "code": "AMBIGUOUS_VARIANT",
                "severity": "low",
                "message": "Minor DRAM config alias on single-product breakdown.",
            }
        ],
    }
    facts = {**dict.fromkeys(CONTEXT_GATES, True), "claim_support": True}

    # Low-severity AMBIGUOUS_VARIANT on uniquely grounded claim -> soft partial, not hard abstention
    judged_low = judge_extraction(
        base_extraction,
        context=ValidationContext(
            facts=facts,
            soft_grades={"product_variant": "partial"},
            soft_gates=frozenset({"claim_support", "product_variant", "distinction"}),
            has_unique_grounded_claim=True,
            expected_document_sha256="d" * 64,
        ),
    )
    assert judged_low.validation.ambiguities == ()
    assert judged_low.validation.calculation_allowed
    assert judged_low.rubric.theta == Decimal("0.941667")
    assert route_case(judged_low.rubric, judged_low.validation).state == "AUTO_PASSED"

    # Without unique grounded claim, even low-severity AMBIGUOUS_VARIANT stays a hard abstention
    judged_ungrounded = judge_extraction(
        base_extraction,
        context=ValidationContext(
            facts=facts,
            has_unique_grounded_claim=False,
            expected_document_sha256="d" * 64,
        ),
    )
    assert judged_ungrounded.validation.ambiguities == ("AMBIGUOUS_VARIANT",)
    assert not judged_ungrounded.validation.calculation_allowed

    # High-severity AMBIGUOUS_VARIANT always triggers hard abstention even with unique claim
    high_extraction = {
        **base_extraction,
        "uncertainties": [
            {
                "code": "AMBIGUOUS_VARIANT",
                "severity": "high",
                "message": "Multiple incompatible SKUs.",
            }
        ],
    }
    judged_high = judge_extraction(
        high_extraction,
        context=ValidationContext(
            facts=facts,
            has_unique_grounded_claim=True,
            expected_document_sha256="d" * 64,
        ),
    )
    assert judged_high.validation.ambiguities == ("AMBIGUOUS_VARIANT",)
    assert not judged_high.validation.calculation_allowed
