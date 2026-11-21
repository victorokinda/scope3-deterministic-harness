"""Versioned contracts for evaluation projects, runs, and saved evidence."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import Field, model_validator

from .common import Hash256, Id, StrictModel


class Split(StrEnum):
    SYNTHETIC = "synthetic"
    DEVELOPMENT = "development"
    VALIDATION = "validation"
    HELD_OUT_TEST = "held_out_test"


class CorpusManifest(StrictModel):
    """Immutable, source-free index of the corpus version used by evaluation."""

    contract_version: str = "0.2.1"
    project_id: Id
    data_version: str
    created_at: datetime
    source_manifest_sha256: Hash256
    ledger_manifest_sha256: Hash256 | None = None
    pairing_manifest_sha256: Hash256 | None = None
    annotation_manifest_sha256: Hash256
    retention_policy_sha256: Hash256
    split_manifest_sha256: Hash256 | None = None
    case_ids: tuple[Id, ...]
    family_ids: tuple[Id, ...] = ()
    evidence_class: str

    @model_validator(mode="after")
    def unique_cases(self) -> CorpusManifest:
        if len(set(self.case_ids)) != len(self.case_ids):
            raise ValueError("corpus case IDs must be unique")
        return self


class AnalysisPlan(StrictModel):
    """Frozen complete scoring configuration for a reproducible evaluation."""

    contract_version: str = "0.2.1"
    plan_id: Id
    version: int = Field(ge=1)
    project_id: Id
    corpus_manifest_sha256: Hash256
    split: Split
    split_manifest_sha256: Hash256
    case_ids: tuple[Id, ...]
    mode: str
    tiers: dict[str, dict[str, str | int | float | bool | None]]
    skill_sha256: dict[str, Hash256]
    prompt_sha256: Hash256
    parser_sha256: Hash256
    rubric_sha256: Hash256
    code_sha256: Hash256
    schema_sha256: Hash256
    calculator_sha256: Hash256
    metrics: tuple[str, ...]
    frozen_at: datetime | None = None
    supersedes_plan_sha256: Hash256 | None = None
    amendment_reason: str | None = None

    @model_validator(mode="after")
    def plan_consistency(self) -> AnalysisPlan:
        if not self.case_ids or len(set(self.case_ids)) != len(self.case_ids):
            raise ValueError("analysis plan requires a non-empty unique case cohort")
        if self.mode not in {"primary", "ablation"}:
            raise ValueError("analysis plan mode must be primary or ablation")
        expected_tiers = {"frontier_high", "mid", "low"}
        if self.mode == "primary" and set(self.tiers) != expected_tiers:
            raise ValueError("primary plan must pin all three explicit model tiers")
        if self.mode == "ablation" and len(self.tiers) != 1:
            raise ValueError("ablation plan must pin exactly one reference tier")
        if not self.metrics:
            raise ValueError("analysis plan must declare metrics")
        if self.supersedes_plan_sha256 and not self.amendment_reason:
            raise ValueError("an amended plan must document its reason")
        return self


class PlanAmendment(StrictModel):
    contract_version: str = "0.2.1"
    amendment_id: Id
    prior_plan_sha256: Hash256
    new_plan_sha256: Hash256
    prior_corpus_sha256: Hash256
    new_corpus_sha256: Hash256
    prior_split_sha256: Hash256
    new_split_sha256: Hash256
    reason: str
    created_at: datetime

    @model_validator(mode="after")
    def new_data_version(self) -> PlanAmendment:
        if self.prior_corpus_sha256 == self.new_corpus_sha256:
            raise ValueError("held-out rescore requires a new approved corpus/data version")
        if self.prior_split_sha256 == self.new_split_sha256:
            raise ValueError("held-out rescore requires a new approved split version")
        if not self.reason.strip():
            raise ValueError("amendment reason is required")
        return self


class EvaluationDocumentType(StrEnum):
    CONSTRUCTION_EPD = "construction_epd"
    IT_EQUIPMENT_PCF = "it_equipment_pcf"
    IT_EQUIPMENT_PER = "it_equipment_per"
    UNKNOWN = "unknown"


class RenderingClass(StrEnum):
    NATIVE = "native"
    SCANNED = "scanned"
    UNKNOWN = "unknown"


class AnalysisDimensions(StrictModel):
    document_type: EvaluationDocumentType
    field: str | None = None
    tier: str | None = None
    split: Split | None = None
    source_format: str
    rendering_class: RenderingClass = RenderingClass.UNKNOWN
    complexity_class: str
    complexity_taxonomy_version: str


class SplitPermission(StrictModel):
    split: Split
    iteration_allowed: bool
    label_retrieval_allowed: bool
    final_scoring_allowed: bool

    @model_validator(mode="after")
    def held_out_is_shielded(self) -> SplitPermission:
        if self.split == Split.HELD_OUT_TEST and (
            self.iteration_allowed or self.label_retrieval_allowed or not self.final_scoring_allowed
        ):
            raise ValueError(
                "held-out labels are shielded from iteration and reserved for final scoring"
            )
        if self.split in {Split.DEVELOPMENT, Split.VALIDATION} and (
            not self.iteration_allowed
            or not self.label_retrieval_allowed
            or self.final_scoring_allowed
        ):
            raise ValueError("development/validation allow iteration and prohibit final scoring")
        return self


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    BLOCKED = "blocked"


class RightsStatus(StrEnum):
    OPEN = "open"
    RESTRICTED = "restricted"
    UNRESOLVED = "unresolved"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class AccessBasis(StrEnum):
    OWNER_PROVIDED = "owner_provided"
    PUBLICLY_ACCESSIBLE = "publicly_accessible"
    LICENSED = "licensed"
    CONTRACTUAL = "contractual"
    OTHER_AUTHORIZED = "other_authorized"


class RetentionPolicy(StrictModel):
    workspace_uri: str
    outside_git: bool
    access_control_description: str
    retention_days: int | None = Field(default=None, ge=1)
    retain_while_replayable: bool
    owner_disposition_required_before_purge: bool
    export_source_bytes_by_default: bool = False

    @model_validator(mode="after")
    def safe_storage(self) -> RetentionPolicy:
        if not self.outside_git or self.export_source_bytes_by_default:
            raise ValueError("sources must stay outside Git and exports exclude bytes by default")
        if self.retention_days is None and not self.owner_disposition_required_before_purge:
            raise ValueError("configure retention or require explicit owner disposition")
        return self


class SourceRightsRecord(StrictModel):
    source_id: Id
    source_sha256: Hash256
    rights_status: RightsStatus
    access_basis: AccessBasis
    source_reference: str
    terms_reference: str | None = None
    terms_sha256: Hash256 | None = None
    restrictions: tuple[str, ...] = ()
    project_authorization_id: Id
    evaluation_eligible: bool


class ExternalProcessingAuthorization(StrictModel):
    enabled: bool
    authorized_by: Id | None = None
    authorized_at: datetime | None = None
    scope: str | None = None

    @model_validator(mode="after")
    def authorization_is_complete(self) -> ExternalProcessingAuthorization:
        if self.enabled and not all((self.authorized_by, self.authorized_at, self.scope)):
            raise ValueError("enabled external processing needs actor, time, and scope")
        return self


class AnnotationProtocol(StrictModel):
    required_pass_numbers: tuple[int, ...] = (1,)
    require_independent_annotator: bool = False

    @model_validator(mode="after")
    def ordered_unique_passes(self) -> AnnotationProtocol:
        if not self.required_pass_numbers or tuple(sorted(set(self.required_pass_numbers))) != (
            self.required_pass_numbers
        ):
            raise ValueError("annotation pass numbers must be non-empty, sorted, and unique")
        if self.required_pass_numbers[0] != 1:
            raise ValueError("annotation protocol must begin with pass 1")
        if self.require_independent_annotator and len(self.required_pass_numbers) < 2:
            raise ValueError("independent annotation requires at least two passes")
        return self


class EvaluationProject(StrictModel):
    contract_version: str = "0.2.1"
    project_id: Id
    name: str
    created_at: datetime
    retention_policy: RetentionPolicy
    external_processing: ExternalProcessingAuthorization
    source_rights: tuple[SourceRightsRecord, ...] = ()
    primary_tiers: tuple[str, ...] = ("frontier_high", "mid", "low")
    ablation_reference_tier: str | None = None
    complexity_taxonomy_version: str | None = None
    complexity_classes: tuple[str, ...] = ()
    annotation_protocol: AnnotationProtocol = Field(default_factory=lambda: AnnotationProtocol())

    @model_validator(mode="after")
    def tier_plan(self) -> EvaluationProject:
        if set(self.primary_tiers) != {"frontier_high", "mid", "low"}:
            raise ValueError("primary comparison must explicitly configure all three named tiers")
        if (
            self.ablation_reference_tier is not None
            and self.ablation_reference_tier not in self.primary_tiers
        ):
            raise ValueError("A-D reference tier must be one preregistered primary tier")
        if len(set(self.complexity_classes)) != len(self.complexity_classes):
            raise ValueError("complexity classes must be unique")
        if any(not item.strip() for item in self.complexity_classes):
            raise ValueError("complexity classes cannot be empty")
        if bool(self.complexity_classes) != bool(self.complexity_taxonomy_version):
            raise ValueError("complexity classes and taxonomy version must be configured together")
        return self


class CostSchedule(StrictModel):
    source_reference: str
    source_sha256: Hash256
    effective_date: date
    currency: str
    input_per_million: Decimal | None = Field(default=None, ge=0)
    output_per_million: Decimal | None = Field(default=None, ge=0)


class TierProfile(StrictModel):
    tier_id: str
    display_name: str
    provider: str
    model_id: str
    model_version: str
    runtime_name: str
    runtime_version: str
    endpoint_class: str
    explicit_classification: bool
    controls_supported: tuple[str, ...] = ()
    controls_configured: dict[str, str | int | float | bool | None] = {}
    mock_fixture: str | None = None
    cost_schedule: CostSchedule | None = None

    @model_validator(mode="after")
    def profile_is_pinned(self) -> TierProfile:
        if self.tier_id not in {"frontier_high", "mid", "low"} or not self.explicit_classification:
            raise ValueError("tier must be explicitly classified as frontier_high, mid, or low")
        values = (
            self.provider,
            self.model_id,
            self.model_version,
            self.runtime_name,
            self.runtime_version,
        )
        if any(not x.strip() or x.casefold() == "latest" for x in values):
            raise ValueError("scored tier provider/model/runtime identifiers must be pinned")
        if not set(self.controls_configured).issubset(self.controls_supported):
            raise ValueError("configured controls must be declared as supported")
        return self


class TierRegistry(StrictModel):
    profiles: tuple[TierProfile, ...] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def complete_unique_tiers(self) -> TierRegistry:
        tiers = [profile.tier_id for profile in self.profiles]
        if set(tiers) != {"frontier_high", "mid", "low"} or len(set(tiers)) != 3:
            raise ValueError(
                "tier registry must contain exactly one explicit profile for each tier"
            )
        return self


class AnnotationPass(StrictModel):
    pass_number: int = Field(ge=1)
    annotator_id: Id
    started_at: datetime
    completed_at: datetime | None = None
    blind_to_predictions: bool
    annotation_sha256: Hash256


class AnnotationRecord(StrictModel):
    annotation_id: Id
    case_id: Id
    source_id: Id
    source_sha256: Hash256
    annotation_version: str
    guideline_sha256: Hash256
    passes: tuple[AnnotationPass, ...] = Field(min_length=1)
    adjudication_reference: str | None = None
    labels_sha256: Hash256


class ModelPredictionRecord(StrictModel):
    prediction_id: Id
    case_id: Id
    source_id: Id
    source_sha256: Hash256
    annotation_id: Id | None = None
    tier_id: str
    payload_reference: str
    payload_sha256: Hash256
    generated_at: datetime


class OperationalHITLDecision(StrictModel):
    decision_id: Id
    case_id: Id
    prediction_id: Id
    actor_id: Id
    decision_reference: str
    decision_sha256: Hash256
    created_at: datetime


class StageOutput(StrictModel):
    stage_id: str
    status: RunStatus
    input_references: tuple[str, ...] = ()
    output_reference: str | None = None
    output_sha256: Hash256 | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_ids: tuple[Id, ...] = ()


class EvaluationError(StrictModel):
    error_id: Id
    code: str
    message: str
    stage_id: str
    retryable: bool
    occurred_at: datetime
    details_reference: str | None = None
    details_sha256: Hash256 | None = None


class MetricValue(StrictModel):
    name: str
    status: str
    value: Decimal | None = None
    numerator: int | None = Field(default=None, ge=0)
    denominator: int | None = Field(default=None, ge=0)
    sample_count: int = Field(ge=0)
    evidence_class: str
    dimensions: AnalysisDimensions | None = None

    @model_validator(mode="after")
    def metric_is_evidenced(self) -> MetricValue:
        if self.status in {"na", "not_run"} and self.value is not None:
            raise ValueError("NA/NOT RUN metrics cannot have numeric values")
        if self.status == "observed" and self.value is None:
            raise ValueError("observed metrics require a value")
        if (
            self.numerator is not None
            and self.denominator is not None
            and self.numerator > self.denominator
        ):
            raise ValueError("metric numerator cannot exceed denominator")
        return self


class DeterministicResultReference(StrictModel):
    result_id: Id
    prediction_id: Id
    hitl_decision_id: Id | None = None
    handover_reference: str
    handover_sha256: Hash256
    result_reference: str
    result_sha256: Hash256


class EvaluationRunManifest(StrictModel):
    contract_version: str = "0.2.0"
    run_id: Id
    manifest_sha256: Hash256
    project_id: Id
    created_at: datetime
    code_revision: str
    runtime_name: str
    runtime_version: str
    lockfile_sha256: Hash256
    split: Split
    status: RunStatus
    tier_id: str
    tier_profile_sha256: Hash256
    input_manifest_sha256: Hash256
    source_rights: tuple[SourceRightsRecord, ...] = ()
    ledger_hashes: tuple[Hash256, ...] = ()
    parser_configuration_sha256: Hash256
    annotation_manifest_sha256: Hash256 | None = None
    skill_sha256: Hash256
    prompt_sha256: Hash256
    rubric_sha256: Hash256
    calculator_sha256: Hash256
    analysis_plan_sha256: Hash256
    external_processing: ExternalProcessingAuthorization
    stages: tuple[StageOutput, ...]
    errors: tuple[EvaluationError, ...] = ()
    metrics: tuple[MetricValue, ...] = ()
    predictions: tuple[ModelPredictionRecord, ...] = ()
    deterministic_results: tuple[DeterministicResultReference, ...] = ()
    capstone_artifacts: tuple[CapstoneArtifactReference, ...] = ()
    held_out_final_action: bool = False

    @model_validator(mode="after")
    def run_status_consistent(self) -> EvaluationRunManifest:
        if self.status != RunStatus.COMPLETE and self.metrics:
            raise ValueError("partial/failed/blocked runs cannot contain scored metrics")
        if self.split == Split.HELD_OUT_TEST and not self.held_out_final_action:
            raise ValueError("held-out scoring requires the one-time frozen final action")
        if self.status == RunStatus.COMPLETE and self.errors:
            raise ValueError("complete run cannot contain errors")
        return self


class HeldOutScoringState(StrictModel):
    split_manifest_sha256: Hash256
    analysis_plan_sha256: Hash256
    consumed_at: datetime | None = None
    consumed_by_run_id: Id | None = None

    @model_validator(mode="after")
    def consumed_pair(self) -> HeldOutScoringState:
        if (self.consumed_at is None) != (self.consumed_by_run_id is None):
            raise ValueError("held-out consumption time and run ID must be set together")
        return self


class ComparisonManifest(StrictModel):
    contract_version: str = "0.2.0"
    comparison_id: Id
    project_id: Id
    created_at: datetime
    run_ids: tuple[Id, ...] = Field(min_length=1)
    run_manifest_hashes: tuple[Hash256, ...] = Field(min_length=1)
    comparison_sha256: Hash256

    @model_validator(mode="after")
    def paired_runs(self) -> ComparisonManifest:
        if len(self.run_ids) != len(self.run_manifest_hashes) or len(set(self.run_ids)) != len(
            self.run_ids
        ):
            raise ValueError("comparison requires one unique hash for every constituent run")
        return self


class CapstoneArtifactReference(StrictModel):
    artifact_id: Id
    run_id: Id
    kind: str
    artifact_reference: str
    artifact_sha256: Hash256
    template_version: str
