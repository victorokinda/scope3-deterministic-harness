from datetime import UTC, datetime
from decimal import Decimal

from src.models.enums import TriageState
from src.triage.router import route_case, transition_case
from src.verification.rubric import DEFAULT_RUBRIC, score_rubric
from src.verification.validators import ValidationCheck, ValidationReport


def test_auto_pass_requires_score_and_all_hard_gates() -> None:
    score = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    report = ValidationReport(
        checks=(ValidationCheck(check_id="hard", passed=False, hard_gate=True),)
    )
    decision = route_case(score, report)
    assert decision.state == TriageState.BLOCKED
    assert not decision.calculation_allowed


def test_threshold_edge_routes_below_and_passes_at_ninety_percent() -> None:
    full_score = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    validation = ValidationReport(checks=(ValidationCheck(check_id="hard", passed=True),))
    below = route_case(full_score.model_copy(update={"theta": Decimal("0.89")}), validation)
    edge = route_case(full_score.model_copy(update={"theta": Decimal("0.90")}), validation)
    assert below.state == TriageState.NEEDS_REVIEW
    assert not below.calculation_allowed
    assert edge.state == TriageState.AUTO_PASSED
    assert edge.calculation_allowed


def test_transition_is_evented_and_uses_auto_pass_contract_name() -> None:
    event = transition_case(
        case_id="case",
        project_id="project",
        prior_state=TriageState.NEW,
        resulting_state=TriageState.AUTO_PASSED,
        actor_type="system",
        actor_id="judge",
        reason_code="GATES_PASSED",
        rationale="All gates passed.",
        prior_state_hash="a" * 64,
        input_hash="b" * 64,
        rubric_version="1.0",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )
    assert event.resulting_state == TriageState.AUTO_PASSED
    assert event.input_hash == "b" * 64
