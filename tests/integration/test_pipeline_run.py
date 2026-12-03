from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from src.models.calculation import ActivityInput, SelectedMetric, ValidatedCalculationInput
from src.models.enums import CalculationMethod, ScopeCategory
from src.pipeline.runner import RunInput, run_case


def _clean_run_input(run_id: str) -> RunInput:
    doc_sha = "a" * 64
    handover = ValidatedCalculationInput(
        handover_id=f"handover-{run_id}",
        project_id="proj-1",
        activities=(
            ActivityInput(
                ledger_row_id="row-1",
                quantity_raw="5",
                quantity=Decimal("5"),
                purchase_unit_raw="kg",
                purchase_unit_canonical="kg",
                product_variant_id="var-1",
                document_id="doc-1",
                selected_metric=SelectedMetric(
                    value_id="val-1",
                    source_document_sha256=doc_sha,
                    source_value=Decimal("0.25"),
                    source_unit="kg_CO2e/kg",
                    canonical_unit="kg_CO2e/kg",
                    indicator_raw="GWP-total",
                    indicator_canonical="GWP-total",
                    boundary_raw="A1-A3",
                    boundary_canonical="cradle_to_gate",
                    scenario_id="scen-1",
                    product_id="prod-1",
                    product_variant_id="var-1",
                    citation_ids=("fixture-citation",),
                    selection_event_id="ev-sel-1",
                ),
                scope_category=ScopeCategory.CATEGORY_1,
                scope_category_event_id="ev-cat-1",
                calculation_method=CalculationMethod.SUPPLIER_SPECIFIC,
                calculation_method_event_id="ev-method-1",
                reporting_year=2025,
                method_rationale="Synthetic clean test",
                method_policy_version="1.0",
                factor_boundary_status="cradle_to_gate",
                factor_assurance_status="synthetic",
                included_module_ids=("A1-A3",),
                inclusion_event_ids=("ev-inc-1",),
            ),
        ),
        requested_aggregation_id="agg-1",
        aggregation_decision_event_id="ev-agg-1",
        skill_versions=("construction_epd@1.0.0",),
        schema_version="1.0.0",
        validator_version="1.0.0",
        created_at=datetime.now(UTC),
    )
    extraction = {
        "document_id": "doc-1",
        "document_sha256": doc_sha,
        "report_title": "Synthetic Clean EPD",
        "citations": [
            {
                "citation_id": "fixture-citation",
                "document_id": "doc-1",
                "document_sha256": doc_sha,
                "page_number": 1,
            }
        ],
        "lifecycle_values": [
            {
                "value_id": "val-1",
                "indicator_raw": "GWP-total",
                "indicator_canonical": "GWP-total",
                "module_raw": "A1-A3",
                "module_canonical": "A1-A3",
                "value_raw": "0.25",
                "value": "0.25",
                "unit_raw": "kg_CO2e/kg",
                "unit_canonical": "kg_CO2e/kg",
                "product_variant_id": "var-1",
                "scenario_id": "scen-1",
                "citation_ids": ["fixture-citation"],
                "mapping_status": "mapped",
            }
        ],
    }
    facts = {
        "declared_unit": True,
        "product_variant": True,
        "method_indicator_boundary": True,
        "lifecycle_completeness": True,
        "scenario_selection": True,
        "factor_data_quality": True,
        "hybrid_component_overlap": True,
        "category_policy": True,
        "acquisition_year": True,
        "spend_normalization": True,
        "dimensional_plausibility": True,
        "lineage_resolution": True,
        "table_cell_linkage": True,
        "distinction": True,
    }
    return RunInput(
        case_id="clean-a1-a3",
        project_id="proj-1",
        run_id=run_id,
        extraction=extraction,
        handover=handover,
        source_hashes=(doc_sha,),
        facts=facts,
        expected_source_sha256=doc_sha,
        required_fields=("report_title", "lifecycle_values"),
    )


def test_clean_pipeline_runs_offline_and_calculates() -> None:
    result = run_case(_clean_run_input("unit-clean"))
    assert result.state.value == "CALCULATED"
    assert result.result is not None
    assert str(result.result.total_kg_co2e) == "1.25"


def test_ambiguous_pipeline_abstains() -> None:
    run_input = _clean_run_input("unit-ambiguous")
    result = run_case(
        replace(
            run_input, extraction={**run_input.extraction, "ambiguities": ["AMBIGUOUS_SCENARIO"]}
        )
    )
    assert result.state.value == "NEEDS_REVIEW"
    assert result.result is None


def test_missing_evidence_routes_to_review_or_block() -> None:
    run_input = _clean_run_input("unit-missing-evidence")
    extraction = {**run_input.extraction, "citations": []}
    result = run_case(replace(run_input, extraction=extraction))
    assert result.state.value == "BLOCKED"
    assert result.result is None


def test_missing_calculator_dependency_is_structured_and_blocks() -> None:
    from src.pipeline.runner import DefaultServices

    def unavailable(_handover: object) -> object:
        raise RuntimeError("calculator runtime unavailable")

    result = run_case(
        _clean_run_input("unit-missing-runtime"),
        replace(DefaultServices(), calculate=unavailable),
    )
    assert result.state.value == "BLOCKED"
    assert result.failures[0]["type"] == "RuntimeError"
    assert "calculator runtime unavailable" not in result.failures[0]["message"]


def test_review_correction_requires_new_state_and_revalidation() -> None:
    import pytest
    from src.models.enums import TriageState
    from src.pipeline.state import transition

    approved = transition(TriageState.IN_REVIEW, TriageState.REVIEWED_APPROVED)
    assert approved.state == TriageState.REVIEWED_APPROVED
    with pytest.raises(ValueError, match="revalidation"):
        transition(TriageState.REVIEWED_APPROVED, TriageState.CALCULATED)
    assert transition(
        TriageState.REVIEWED_APPROVED, TriageState.CALCULATED, revalidated=True
    ).calculation_allowed


def test_reviewer_correction_is_appended_and_recalculated() -> None:
    run_input = _clean_run_input("unit-review-correction")
    assert run_input.handover is not None
    ambiguous = {**run_input.extraction, "ambiguities": ["AMBIGUOUS_SCENARIO"]}
    corrected_handover = run_input.handover.model_copy(
        update={"handover_id": "handover-review-correction-v2"}
    )
    reviewed = replace(
        run_input,
        extraction=ambiguous,
        reviewer_extraction=run_input.extraction,
        reviewer_handover=corrected_handover,
        reviewer_resolution={
            "actor_id": "reviewer-1",
            "reason_code": "SCENARIO_SELECTION",
            "rationale": "Source confirms the reported scenario.",
            "evidence_ids": ["fixture-citation"],
            "changed_field_paths": ["lifecycle_values[0].scenario_id"],
        },
    )
    result = run_case(reviewed)
    assert result.state.value == "CALCULATED"
    assert result.result is not None
    assert result.manifest["handover"]["handover_id"] == "handover-review-correction-v2"
    assert any(event.event_type == "human_override" for event in result.events)
    assert any(event.event_type == "review_revalidation" for event in result.events)
