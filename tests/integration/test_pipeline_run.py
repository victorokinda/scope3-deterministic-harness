from dataclasses import replace

from src.cli import _pipeline_fixture
from src.pipeline.runner import run_case


def test_clean_pipeline_runs_offline_and_calculates() -> None:
    result = run_case(_pipeline_fixture("clean-a1-a3", "unit-clean"))
    assert result.state.value == "CALCULATED"
    assert result.result is not None
    assert str(result.result.total_kg_co2e) == "1.25"


def test_ambiguous_pipeline_abstains() -> None:
    run_input = _pipeline_fixture("clean-a1-a3", "unit-ambiguous")
    result = run_case(
        replace(
            run_input, extraction={**run_input.extraction, "ambiguities": ["AMBIGUOUS_SCENARIO"]}
        )
    )
    assert result.state.value == "NEEDS_REVIEW"
    assert result.result is None


def test_missing_evidence_routes_to_review_or_block() -> None:
    run_input = _pipeline_fixture("clean-a1-a3", "unit-missing-evidence")
    extraction = {**run_input.extraction, "citations": []}
    result = run_case(replace(run_input, extraction=extraction))
    assert result.state.value == "BLOCKED"
    assert result.result is None


def test_missing_calculator_dependency_is_structured_and_blocks() -> None:
    from src.pipeline.runner import DefaultServices

    def unavailable(_handover: object) -> object:
        raise RuntimeError("calculator runtime unavailable")

    result = run_case(
        _pipeline_fixture("clean-a1-a3", "unit-missing-runtime"),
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
    run_input = _pipeline_fixture("clean-a1-a3", "unit-review-correction")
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


def test_blocked_cli_run_returns_nonzero(tmp_path) -> None:
    from uuid import uuid4

    from src.cli import app
    from typer.testing import CliRunner

    result = CliRunner().invoke(
        app,
        [
            "run",
            "--offline",
            "--case",
            "missing-evidence",
            "--run-id",
            f"blocked-{tmp_path.name}-{uuid4().hex}",
            "--output",
            str(tmp_path / "blocked.json"),
        ],
    )
    assert result.exit_code == 1
    assert "state=BLOCKED" in result.output
