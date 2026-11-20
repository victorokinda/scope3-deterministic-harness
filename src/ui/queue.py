"""Local HITL queue and append-only reviewer event store."""

import copy
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from ..calculator.engine import calculate_project
from ..lineage.canonicalize import canonical_hash
from ..models.calculation import ValidatedCalculationInput

REASONS = {
    "SOURCE_CORRECTION",
    "VARIANT_SELECTION",
    "SCENARIO_SELECTION",
    "UNIT_MAPPING",
    "BOUNDARY_MAPPING",
    "INDICATOR_MAPPING",
    "BRIDGE_PROPERTY",
    "CATEGORY_CLASSIFICATION",
    "METHOD_SELECTION",
    "ALLOCATION_BASIS",
    "INCLUSION_EXCLUSION",
    "OTHER",
}


@dataclass(frozen=True)
class ReviewCase:
    case_id: str
    project_id: str
    state: str
    version: int
    payload: dict[str, Any] | None = None
    category: str = "unknown"
    severity: str = "unknown"
    reason: str = "unknown"
    assignee: str = "unassigned"


@dataclass(frozen=True)
class ReviewAction:
    actor_id: str
    action: Literal["accept", "edit", "select", "abstain"]
    reason_code: str
    rationale: str
    evidence_ids: tuple[str, ...] = ()
    no_additional_evidence: bool = False
    field_path: str | None = None
    value: Any = None


class ReviewStore:
    def __init__(self, path: Path = Path("data/review_events.jsonl")) -> None:
        self.path = path

    def events(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        events = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
        for event in events:
            expected = canonical_hash(
                {key: value for key, value in event.items() if key != "event_hash"}
            )
            if expected != event.get("event_hash"):
                raise ValueError(f"review event hash mismatch: {event.get('event_id', 'unknown')}")
        return events

    def open_case(
        self, case: ReviewCase, actor_id: str, *, timestamp: datetime | None = None
    ) -> ReviewCase:
        if not actor_id.strip():
            raise ValueError("reviewer ID is required to open a case")
        if case.state not in {"NEEDS_REVIEW", "BLOCKED", "REVIEWED_ABSTAINED"}:
            raise ValueError(f"case cannot enter review from {case.state}")
        prior_events = [item for item in self.events() if item.get("case_id") == case.case_id]
        if prior_events and max(int(item["new_version"]) for item in prior_events) != case.version:
            raise ValueError("stale review version; reload the latest immutable case state")
        target = "IN_REVIEW"
        now = timestamp or datetime.now(UTC)
        offset = now.utcoffset()
        if offset is None or offset.total_seconds() != 0:
            raise ValueError("review timestamp must be UTC")
        body = {
            "event_id": str(uuid4()),
            "event_type": "review_opened",
            "case_id": case.case_id,
            "project_id": case.project_id,
            "actor_type": "reviewer",
            "actor_id": actor_id,
            "timestamp": now.isoformat(),
            "prior_state": case.state,
            "resulting_state": target,
            "prior_version": case.version,
            "new_version": case.version + 1,
            "reason_code": "REVIEW_STARTED",
            "rationale": "Reviewer opened case.",
            "evidence_ids": [],
            "parent_event_ids": [],
        }
        if prior_events:
            body["parent_event_ids"] = [prior_events[-1]["event_id"]]
            body["prior_event_id"] = prior_events[-1]["event_id"]
        body["prior_state_hash"] = (
            prior_events[-1]["new_state_hash"]
            if prior_events
            else canonical_hash({"state": case.state, "version": case.version})
        )
        body["new_state_hash"] = canonical_hash({"state": target, "version": case.version + 1})
        body["event_hash"] = canonical_hash(body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(body, sort_keys=True) + "\n")
        return ReviewCase(case.case_id, case.project_id, target, case.version + 1, case.payload)

    def apply(
        self, case: ReviewCase, action: ReviewAction, *, timestamp: datetime | None = None
    ) -> ReviewCase:
        if not action.actor_id.strip() or not action.rationale.strip():
            raise ValueError("local reviewer attribution ID and free-text rationale are required")
        if action.reason_code not in REASONS:
            raise ValueError("review reason must use the controlled reason enum")
        if not action.evidence_ids and not action.no_additional_evidence:
            raise ValueError(
                "provide evidence citations or explicitly state no additional evidence"
            )
        if action.action in {"edit", "select"} and not action.field_path:
            raise ValueError("edit/select requires a changed field path")
        prior_events = [item for item in self.events() if item.get("case_id") == case.case_id]
        if prior_events and max(int(item["new_version"]) for item in prior_events) != case.version:
            raise ValueError("stale review version; reload the latest immutable case state")
        allowed = {"IN_REVIEW", "BLOCKED"}
        if case.state not in allowed:
            raise ValueError(f"review action not allowed from {case.state}")
        target = "REVIEWED_ABSTAINED" if action.action == "abstain" else "REVIEWED_APPROVED"
        version_payload: dict[str, Any] | None = None
        old_value: Any = None
        result_payload: dict[str, Any] | None = None
        if action.action != "abstain":
            if case.payload is None or not isinstance(case.payload.get("handover"), dict):
                raise ValueError("approval requires a stored calculation handover for revalidation")
            source = copy.deepcopy(case.payload)
            if action.action in {"edit", "select"}:
                if not action.field_path or not action.field_path.startswith("/handover/"):
                    raise ValueError("edits must target a JSON Pointer within /handover")
                parts = [
                    part.replace("~1", "/").replace("~0", "~")
                    for part in action.field_path.strip("/").split("/")
                ]
                target_value: Any = source
                for part in parts[:-1]:
                    target_value = (
                        target_value[int(part)]
                        if isinstance(target_value, list)
                        else target_value[part]
                    )
                leaf = parts[-1]
                if isinstance(target_value, list):
                    old_value = target_value[int(leaf)]
                    target_value[int(leaf)] = action.value
                else:
                    old_value = target_value.get(leaf)
                    target_value[leaf] = action.value
            handover = ValidatedCalculationInput.model_validate(source["handover"])
            result = calculate_project(handover)
            source["handover"] = handover.model_dump(mode="json")
            result_payload = result.model_dump(mode="json")
            version_payload = {
                "review_version": case.version + 2,
                "handover": source["handover"],
                "calculation": result_payload,
                "prior_calculation_hash": canonical_hash(case.payload.get("result")),
                "preserved_original_extraction": source.get("extraction"),
            }
        now = timestamp or datetime.now(UTC)
        offset = now.utcoffset()
        if offset is None or offset.total_seconds() != 0:
            raise ValueError("review timestamp must be UTC")
        body = {
            "event_id": str(uuid4()),
            "event_type": "reviewer_decision",
            "case_id": case.case_id,
            "project_id": case.project_id,
            "actor_type": "reviewer",
            "actor_id": action.actor_id,
            "timestamp": now.isoformat(),
            "prior_state": case.state,
            "resulting_state": target,
            "prior_version": case.version,
            "new_version": case.version + 1,
            "field_path": action.field_path,
            "prior_value": old_value,
            "new_value": action.value if action.action in {"edit", "select"} else None,
            "action": action.action,
            "reason_code": action.reason_code,
            "rationale": action.rationale,
            "evidence_ids": list(action.evidence_ids),
            "no_additional_evidence": action.no_additional_evidence,
            "parent_event_ids": [prior_events[-1]["event_id"]] if prior_events else [],
            "prior_event_id": prior_events[-1]["event_id"] if prior_events else None,
            "prior_state_hash": (
                prior_events[-1]["new_state_hash"]
                if prior_events
                else canonical_hash({"state": case.state, "version": case.version})
            ),
        }
        body["new_state_hash"] = canonical_hash(
            {
                "state": target,
                "version": case.version + 1,
                "payload": case.payload,
                "event": body["event_id"],
            }
        )
        body["event_hash"] = canonical_hash(body)
        decision_body = body
        if version_payload is not None and result_payload is not None:
            decision_body["new_values"] = {"review_decision": action.action}
            decision_body["new_state_hash"] = canonical_hash(
                {"state": target, "version": case.version + 1, "event": body["event_id"]}
            )
            decision_body["event_hash"] = canonical_hash(
                {key: value for key, value in decision_body.items() if key != "event_hash"}
            )
            calculation_body = {
                "event_id": str(uuid4()),
                "event_type": "revalidation_calculation",
                "case_id": case.case_id,
                "project_id": case.project_id,
                "actor_type": "system",
                "actor_id": "scope3-harness",
                "timestamp": now.isoformat(),
                "prior_state": target,
                "resulting_state": "CALCULATED",
                "prior_version": case.version + 1,
                "new_version": case.version + 2,
                "prior_state_hash": decision_body["new_state_hash"],
                "new_state_hash": canonical_hash(
                    {
                        "state": "CALCULATED",
                        "version": case.version + 2,
                        "calculation": result_payload,
                    }
                ),
                "reason_code": "REVIEW_REVALIDATED",
                "rationale": (
                    "Corrected handover passed schema validation and deterministic recalculation."
                ),
                "evidence_ids": list(action.evidence_ids),
                "parent_event_ids": [decision_body["event_id"]],
                "new_values": version_payload,
            }
            calculation_body["event_hash"] = canonical_hash(calculation_body)
            body = calculation_body
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(decision_body, sort_keys=True, default=str) + "\n")
            if body is not decision_body:
                stream.write(json.dumps(body, sort_keys=True, default=str) + "\n")
        if body is not decision_body:
            return ReviewCase(
                case.case_id, case.project_id, "CALCULATED", case.version + 2, case.payload
            )
        return ReviewCase(case.case_id, case.project_id, target, case.version + 1, case.payload)

    def cases(self) -> list[ReviewCase]:
        """Load synthetic or persisted case records; each manifest is surfaced without mutation."""
        root = Path("data/runs")
        output = []
        if root.exists():
            for path in sorted(root.glob("*.json")):
                manifest = json.loads(path.read_text(encoding="utf-8"))
                output.append(
                    ReviewCase(
                        str(manifest.get("caseId", path.stem)),
                        str(manifest.get("projectId", "unknown")),
                        str(manifest.get("state", "BLOCKED")),
                        1,
                        manifest,
                        str(manifest.get("category", "unknown")),
                        str(manifest.get("severity", "unknown")),
                        str(manifest.get("reason", "unknown")),
                        str(manifest.get("assignee", "unassigned")),
                    )
                )
        latest: dict[str, dict[str, Any]] = {}
        for event in self.events():
            latest[event["case_id"]] = event
        return [
            ReviewCase(
                case.case_id,
                case.project_id,
                latest[case.case_id]["resulting_state"],
                int(latest[case.case_id]["new_version"]),
                case.payload,
                case.category,
                case.severity,
                case.reason,
                case.assignee,
            )
            if case.case_id in latest
            else case
            for case in output
        ]
