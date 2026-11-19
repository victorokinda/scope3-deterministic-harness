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
