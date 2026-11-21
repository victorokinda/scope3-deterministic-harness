"""Confidence routing and auditable triage state transitions."""

import hashlib
import json
from datetime import datetime
from decimal import Decimal

from ..models.enums import TriageState
from ..models.lineage import DecisionEvent
from ..models.verification import RubricScore, TransitionEvent, TriageDecision, ValidationReport


def route_case(
    score: RubricScore,
    validation: ValidationReport,
    *,
    threshold: Decimal = Decimal("0.90"),
) -> TriageDecision:
    failures = tuple(
        check.check_id for check in validation.checks if check.hard_gate and not check.passed
    )
    allowed = score.theta >= threshold and validation.calculation_allowed
    if failures:
        state, reason = TriageState.BLOCKED, "HARD_VALIDATION_FAILURE"
    elif validation.ambiguities:
        state, reason = TriageState.NEEDS_REVIEW, "UNRESOLVED_AMBIGUITY"
    elif score.theta < threshold:
        state, reason = TriageState.NEEDS_REVIEW, "BELOW_ENGINEERING_THRESHOLD"
    else:
        state, reason = TriageState.AUTO_PASSED, "GATES_PASSED"
    return TriageDecision(
        state=state.value,
        reason_code=reason,
        calculation_allowed=allowed,
        theta=score.theta,
        hard_failures=failures,
        ambiguities=validation.ambiguities,
    )


def _state_hash(prior: str, resulting: str, reason: str, input_hash: str, rubric: str) -> str:
    payload = json.dumps(
        {
            "prior": prior,
            "resulting": resulting,
            "reason": reason,
            "input": input_hash,
            "rubric": rubric,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def transition_case(
    *,
    case_id: str,
    project_id: str,
    prior_state: TriageState,
    resulting_state: TriageState,
    actor_type: str,
    actor_id: str,
    reason_code: str,
    rationale: str,
    prior_state_hash: str,
    input_hash: str,
    rubric_version: str,
    timestamp: datetime,
) -> TransitionEvent:
    DecisionEvent.validate_transition(prior_state, resulting_state)
    new_hash = _state_hash(
        prior_state_hash, resulting_state.value, reason_code, input_hash, rubric_version
    )
    event_id = hashlib.sha256(
        f"{case_id}:{prior_state_hash}:{new_hash}:{timestamp.isoformat()}".encode()
    ).hexdigest()
    return TransitionEvent(
        event_id=event_id,
        case_id=case_id,
        project_id=project_id,
        actor_type=actor_type,
        actor_id=actor_id,
        prior_state=prior_state.value,
        resulting_state=resulting_state.value,
        prior_state_hash=prior_state_hash,
        new_state_hash=new_hash,
        input_hash=input_hash,
        rubric_version=rubric_version,
        reason_code=reason_code,
        rationale=rationale,
        timestamp=timestamp.isoformat(),
    )
