"""Offline-first injectable end-to-end pipeline runner."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

from ..calculator.engine import calculate_project
from ..calculator.results import canonical_hash
from ..lineage.events import LineageEvent, make_event
from ..lineage.manifest import create_manifest
from ..models.calculation import ProjectResult, ValidatedCalculationInput
from ..models.enums import TriageState
from ..triage.router import route_case
from ..verification.judge import judge_extraction
from ..verification.validators import ValidationContext
from .state import transition


def _safe_payload(value: Any) -> Any:
    """Redact credential-shaped fields before lineage persistence."""
    if isinstance(value, dict):
        secret_terms = (
            "secret",
            "password",
            "credential",
            "api_key",
            "access_token",
            "authorization",
        )
        return {
            str(key): (
                "[REDACTED]"
                if any(term in str(key).casefold() for term in secret_terms)
                else _safe_payload(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_safe_payload(item) for item in value]
    return value


@dataclass(frozen=True)
class RunInput:
    case_id: str
    project_id: str
    run_id: str
    extraction: dict[str, Any]
    handover: ValidatedCalculationInput | None = None
    source_hashes: tuple[str, ...] = ()
    facts: dict[str, bool] = field(default_factory=dict)
    required_fields: tuple[str, ...] = ()
    reviewer_resolution: dict[str, Any] | None = None
    reviewer_extraction: dict[str, Any] | None = None
    reviewer_handover: ValidatedCalculationInput | None = None
    expected_source_sha256: str | None = None
    calculation_optional: bool = False
    route_threshold: Decimal = Decimal("0.90")


class PipelineServices(Protocol):
    def parse(self, run_input: RunInput) -> Any: ...
    def extract(self, run_input: RunInput, parsed: Any) -> dict[str, Any]: ...
    def judge(
        self,
        extraction: dict[str, Any],
        facts: dict[str, bool],
        required_fields: tuple[str, ...],
        expected_source_sha256: str | None,
    ) -> Any: ...
    def calculate(self, handover: ValidatedCalculationInput) -> ProjectResult: ...
    def persist(self, run_id: str, manifest: dict[str, Any]) -> None: ...


@dataclass(frozen=True)
class DefaultServices:
    parse: Callable[[RunInput], Any] = lambda run_input: {"source_hashes": run_input.source_hashes}
    extract: Callable[[RunInput, Any], dict[str, Any]] = lambda run_input, parsed: (
        run_input.extraction
    )
    judge: Callable[[dict[str, Any], dict[str, bool], tuple[str, ...], str | None], Any] = (
        lambda extraction, facts, required, expected_sha: judge_extraction(
            extraction,
            context=ValidationContext(
                facts=facts,
                required_fields=required,
                expected_document_sha256=expected_sha,
            ),
        )
    )
    calculate: Callable[[ValidatedCalculationInput], ProjectResult] = calculate_project
    persist: Callable[[str, dict[str, Any]], None] = lambda run_id, manifest: None


@dataclass(frozen=True)
class RunResult:
    run_id: str
    state: TriageState
    result: ProjectResult | None
    events: tuple[LineageEvent, ...]
    manifest: dict[str, Any]
    failures: tuple[dict[str, Any], ...]


def run_case(input: RunInput, services: PipelineServices | None = None) -> RunResult:
    active_services: PipelineServices = services if services is not None else DefaultServices()
    events: list[LineageEvent] = []
    failures: list[dict[str, Any]] = []
    result: ProjectResult | None = None
    state = TriageState.NEW
    prior_id: str | None = None
    prior_hash: str | None = None

    def event(
        kind: str,
        rationale: str,
        values: dict[str, Any],
        *,
        reason: str = "PIPELINE_STAGE",
        actor_type: str = "system",
        actor_id: str = "scope3-harness",
    ) -> None:
        nonlocal prior_id, prior_hash
        item = make_event(
            event_id=f"{input.run_id}-event-{len(events) + 1}",
            event_type=kind,
            case_id=input.case_id,
            project_id=input.project_id,
            actor_type=actor_type,
            actor_id=actor_id,
            prior_event_id=prior_id,
            prior_state_hash=prior_hash,
            new_state_hash=canonical_hash(values),
            reason_code=reason,
            rationale=rationale,
            new_values=values,
            timestamp=datetime.now(UTC),
        )
        events.append(item)
        prior_id, prior_hash = item.event_id, item.new_state_hash

    try:
        parsed = active_services.parse(input)
        event(
            "source_parse",
            "Offline parser stage completed.",
            {
                "source_hashes": list(input.source_hashes),
                "parser": parsed.get("parser") if isinstance(parsed, dict) else None,
                "parser_version": parsed.get("parser_version")
                if isinstance(parsed, dict)
                else None,
            },
        )
        extraction = active_services.extract(input, parsed)
        event(
            "extraction",
            "Extraction output retained with source references.",
            {"raw_extraction": _safe_payload(extraction)},
        )
        judged = active_services.judge(
            extraction,
            input.facts,
            input.required_fields,
            input.expected_source_sha256,
        )
        decision = route_case(judged.rubric, judged.validation, threshold=input.route_threshold)
        state = transition(TriageState.NEW, TriageState(decision.state)).state
        event(
            "validation_judge",
            decision.reason_code,
            {
                "state": state.value,
                "theta": str(decision.theta),
                "judge_result": judged.model_dump(mode="json"),
            },
            reason=decision.reason_code,
        )
        handover = input.handover
        if not decision.calculation_allowed and input.reviewer_resolution is not None:
            resolution = input.reviewer_resolution
            required_resolution = {
                "actor_id",
                "reason_code",
                "rationale",
                "evidence_ids",
                "changed_field_paths",
            }
            if not required_resolution.issubset(resolution) or not resolution["rationale"]:
                raise ValueError(
                    "review resolution lacks actor, reason, rationale, evidence, or changed paths"
                )
            if input.reviewer_extraction is None or input.reviewer_handover is None:
                raise ValueError("review resolution requires corrected extraction and handover")
            if state not in {TriageState.NEEDS_REVIEW, TriageState.BLOCKED}:
                raise ValueError("review resolution supplied for a case that does not need review")
            state = transition(state, TriageState.IN_REVIEW).state
            event(
                "review_assignment",
                "Case entered reviewer handling.",
                {"state": state.value},
            )
            event(
                "human_override",
                str(resolution["rationale"]),
                {
                    "reason_code": resolution["reason_code"],
                    "evidence_ids": resolution["evidence_ids"],
                    "changed_field_paths": resolution["changed_field_paths"],
                    "extraction": _safe_payload(input.reviewer_extraction),
                },
                reason=str(resolution["reason_code"]),
                actor_type="reviewer",
                actor_id=str(resolution["actor_id"]),
            )
            handover = input.reviewer_handover
            reviewed = active_services.judge(
                input.reviewer_extraction,
                input.facts,
                input.required_fields,
                input.expected_source_sha256,
            )
            decision = route_case(
                reviewed.rubric, reviewed.validation, threshold=input.route_threshold
            )
            event(
                "review_revalidation",
                decision.reason_code,
                {
                    "state": decision.state,
                    "theta": str(decision.theta),
                    "judge_result": reviewed.model_dump(mode="json"),
                },
                reason=decision.reason_code,
            )
            if decision.calculation_allowed:
                state = transition(state, TriageState.REVIEWED_APPROVED).state
            else:
                state = transition(state, TriageState.BLOCKED).state
        if decision.calculation_allowed:
            if handover is None:
                if input.calculation_optional:
                    event(
                        "calculation_not_run",
                        "No approved validated handover was registered for this evaluation case.",
                        {"state": state.value, "calculation_status": "NOT RUN"},
                        reason="NO_VALIDATED_HANDOVER",
                    )
                    handover = None
                else:
                    raise ValueError("validated case has no calculation handover")
            if handover is not None:
                for activity in handover.activities:
                    event(
                        "handover_decision",
                        activity.method_rationale or "Validated handover decision.",
                        {
                            "ledger_row_id": activity.ledger_row_id,
                            "scope_category": str(activity.scope_category),
                            "method": str(activity.calculation_method),
                            "reporting_year": activity.reporting_year,
                            "selected_metric": activity.selected_metric.model_dump(mode="json")
                            if activity.selected_metric
                            else None,
                            "bridges": list(activity.bridge_property_ids),
                            "reviewer_events": list(activity.reviewer_decision_event_ids),
                        },
                        reason="VALIDATED_HANDOVER",
                    )
                result = active_services.calculate(handover)
                state = transition(
                    state,
                    TriageState.CALCULATED,
                    revalidated=state == TriageState.REVIEWED_APPROVED,
                ).state
                event(
                    "calculation",
                    "Deterministic calculator completed from validated handover.",
                    {"result": result.model_dump(mode="json")},
                    reason="CALCULATION_COMPLETE",
                )
        else:
            event(
                "abstention",
                "Calculation withheld by validation or ambiguity gate.",
                {"state": state.value, "ambiguities": list(decision.ambiguities)},
                reason=decision.reason_code,
            )
    except Exception as exc:
        failures.append(
            {"type": type(exc).__name__, "message": "pipeline stage failed; calculation blocked"}
        )
        state = TriageState.BLOCKED
        event(
            "failure",
            "Pipeline stage failed; calculation blocked.",
            failures[-1],
            reason="PIPELINE_FAILURE",
        )
    saved_handover = (
        handover.model_dump(mode="json")
        if "handover" in locals() and handover
        else input.handover.model_dump(mode="json")
        if input.handover
        else None
    )
    manifest = create_manifest(
        run_id=input.run_id,
        case_id=input.case_id,
        project_id=input.project_id,
        state=state.value,
        events=[item.model_dump(mode="json") for item in events],
        handover=saved_handover,
        result=result.model_dump(mode="json") if result else None,
        failures=failures,
        source_hashes=list(input.source_hashes),
    )
    try:
        active_services.persist(input.run_id, manifest)
    except Exception as exc:
        failures.append({"type": type(exc).__name__, "message": "run persistence failed"})
        raise
    return RunResult(input.run_id, state, result, tuple(events), manifest, tuple(failures))
