"""Append-only, hash-linked event helpers."""

from datetime import UTC, datetime
from typing import Any

from ..models.common import StrictModel
from ..models.lineage import DecisionEvent
from .canonicalize import canonical_hash


class LineageEvent(StrictModel):
    event_id: str
    event_type: str
    case_id: str
    project_id: str
    actor_type: str
    actor_id: str
    timestamp: datetime
    prior_event_id: str | None = None
    prior_state_hash: str | None = None
    new_state_hash: str
    reason_code: str
    rationale: str
    field_paths: tuple[str, ...] = ()
    prior_values: dict[str, Any] = {}
    new_values: dict[str, Any] = {}
    evidence_ids: tuple[str, ...] = ()
    parent_event_ids: tuple[str, ...] = ()
    versions: dict[str, str | None] = {}
    affected_outputs: tuple[str, ...] = ()
    event_hash: str


def make_event(
    *,
    event_id: str,
    event_type: str,
    case_id: str,
    project_id: str,
    actor_type: str = "system",
    actor_id: str = "scope3-harness",
    prior_event_id: str | None = None,
    prior_state_hash: str | None = None,
    new_state_hash: str | None = None,
    reason_code: str,
    rationale: str,
    field_paths: tuple[str, ...] = (),
    prior_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    evidence_ids: tuple[str, ...] = (),
    parent_event_ids: tuple[str, ...] = (),
    versions: dict[str, str | None] | None = None,
    affected_outputs: tuple[str, ...] = (),
    timestamp: datetime | None = None,
) -> LineageEvent:
    body = dict(
        event_id=event_id,
        event_type=event_type,
        case_id=case_id,
        project_id=project_id,
        actor_type=actor_type,
        actor_id=actor_id,
        timestamp=timestamp or datetime.now(UTC),
        prior_event_id=prior_event_id,
        prior_state_hash=prior_state_hash,
        new_state_hash=new_state_hash or canonical_hash(new_values or {}),
        reason_code=reason_code,
        rationale=rationale,
        field_paths=field_paths,
        prior_values=prior_values or {},
        new_values=new_values or {},
        evidence_ids=evidence_ids,
        parent_event_ids=parent_event_ids,
        versions=versions or {},
        affected_outputs=affected_outputs,
    )
    return LineageEvent(**body, event_hash=canonical_hash(body))


def from_decision_event(event: DecisionEvent) -> LineageEvent:
    return LineageEvent(
        **event.model_dump(),
        prior_event_id=None,
        prior_state_hash=None,
        field_paths=(),
        prior_values={},
        new_values={},
        evidence_ids=(),
        parent_event_ids=(),
        versions={},
        affected_outputs=(),
        event_hash=canonical_hash(event.model_dump()),
    )
