"""Versioned contracts for deterministic validation and hierarchical judging."""

from decimal import Decimal
from typing import Literal

from pydantic import Field

from .common import Hash256, Id, StrictModel


class ValidationCheck(StrictModel):
    check_id: Id
    passed: bool
    hard_gate: bool = True
    message: str = ""
    evidence_ids: tuple[str, ...] = ()


class ValidationReport(StrictModel):
    checks: tuple[ValidationCheck, ...]
    ambiguities: tuple[str, ...] = ()

    @property
    def calculation_allowed(self) -> bool:
        return (
            all(check.passed for check in self.checks if check.hard_gate) and not self.ambiguities
        )

    def by_id(self, check_id: str) -> ValidationCheck:
        return next(check for check in self.checks if check.check_id == check_id)


class CriterionResult(StrictModel):
    criterion_id: Id
    component: Literal["M", "B", "F"]
    status: Literal["pass", "partial", "fail", "uncertain"]
    citation_ids: tuple[str, ...] = ()
    issue_code: str | None = None
    critique: str = ""
    repair_instruction: str | None = None


class RubricScore(StrictModel):
    rubric_version: str
    weights: dict[str, Decimal]
    component_scores: dict[str, Decimal]
    theta: Decimal = Field(ge=0, le=1)
    criteria: tuple[CriterionResult, ...]


class JudgeResult(StrictModel):
    judge_version: str
    rubric: RubricScore
    validation: ValidationReport
    criteria: tuple[CriterionResult, ...]
    retryable: bool
    abstention_codes: tuple[str, ...] = ()


class TriageDecision(StrictModel):
    state: str
    reason_code: str
    calculation_allowed: bool
    theta: Decimal
    hard_failures: tuple[str, ...] = ()
    ambiguities: tuple[str, ...] = ()


class TransitionEvent(StrictModel):
    event_id: Id
    event_type: str = "state_change"
    case_id: Id
    project_id: Id
    actor_type: str
    actor_id: str
    prior_state: str
    resulting_state: str
    prior_state_hash: Hash256
    new_state_hash: Hash256
    input_hash: Hash256
    rubric_version: str
    reason_code: str
    rationale: str
    timestamp: str
