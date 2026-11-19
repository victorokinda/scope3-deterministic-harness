"""Explicit, fail-closed pipeline state transitions."""

from dataclasses import dataclass

from ..models.enums import TriageState


@dataclass(frozen=True)
class StateResult:
    state: TriageState
    calculation_allowed: bool
    reason_code: str


_ALLOWED = {
    TriageState.NEW: {TriageState.AUTO_PASSED, TriageState.NEEDS_REVIEW, TriageState.BLOCKED},
    TriageState.AUTO_PASSED: {TriageState.CALCULATED, TriageState.BLOCKED, TriageState.IN_REVIEW},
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


def transition(
    prior: TriageState, resulting: TriageState, *, revalidated: bool = False
) -> StateResult:
    if resulting not in _ALLOWED[prior]:
        raise ValueError(f"invalid pipeline transition: {prior.value} -> {resulting.value}")
    if (
        resulting == TriageState.CALCULATED
        and prior == TriageState.REVIEWED_APPROVED
        and not revalidated
    ):
        raise ValueError("review approval requires revalidation before calculation")
    if resulting == TriageState.CALCULATED and prior not in {
        TriageState.AUTO_PASSED,
        TriageState.REVIEWED_APPROVED,
    }:
        raise ValueError("blocked or unresolved state cannot calculate")
    return StateResult(resulting, resulting == TriageState.CALCULATED, "STATE_TRANSITION")
