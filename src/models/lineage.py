"""Append-only decision event contract."""

from datetime import datetime

from pydantic import model_validator

from .common import Hash256, Id, StrictModel
from .enums import TriageState


class DecisionEvent(StrictModel):
    event_id: Id
    event_type: str
    case_id: Id
    project_id: Id
    actor_type: str
    actor_id: Id
    timestamp: datetime
    new_state_hash: Hash256
    reason_code: str
    rationale: str
    prior_state: TriageState | None = None
    resulting_state: TriageState | None = None

    @classmethod
    def _transition_allowed(cls, prior: TriageState, result: TriageState) -> bool:
        transitions = {
            TriageState.NEW: {
                TriageState.AUTO_PASSED,
                TriageState.NEEDS_REVIEW,
                TriageState.BLOCKED,
                TriageState.IN_REVIEW,
            },
            TriageState.AUTO_PASSED: {
                TriageState.BLOCKED,
                TriageState.IN_REVIEW,
                TriageState.CALCULATED,
            },
            TriageState.NEEDS_REVIEW: {TriageState.IN_REVIEW, TriageState.BLOCKED},
            TriageState.BLOCKED: {
                TriageState.IN_REVIEW,
                TriageState.REVIEWED_APPROVED,
                TriageState.REVIEWED_ABSTAINED,
            },
            TriageState.IN_REVIEW: {
                TriageState.REVIEWED_APPROVED,
                TriageState.REVIEWED_ABSTAINED,
                TriageState.BLOCKED,
            },
            TriageState.REVIEWED_APPROVED: {TriageState.CALCULATED, TriageState.BLOCKED},
            TriageState.REVIEWED_ABSTAINED: {TriageState.IN_REVIEW},
            TriageState.CALCULATED: set(),
        }
        return result in transitions[prior]

    @staticmethod
    def validate_transition(prior: TriageState | None, result: TriageState | None) -> None:
        if (
            prior is not None
            and result is not None
            and not DecisionEvent._transition_allowed(prior, result)
        ):
            raise ValueError(f"invalid triage transition: {prior} -> {result}")

    @model_validator(mode="after")
    def transition_is_valid(self) -> "DecisionEvent":
        self.validate_transition(self.prior_state, self.resulting_state)
        return self
