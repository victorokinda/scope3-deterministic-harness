from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from src.models.evaluation import (
    AccessBasis,
    EvaluationProject,
    ExternalProcessingAuthorization,
    MetricValue,
    RetentionPolicy,
    RightsStatus,
    SourceRightsRecord,
    TierProfile,
    TierRegistry,
)

HASH = "a" * 64
NOW = datetime(2026, 11, 20, tzinfo=UTC)


def test_rights_status_does_not_determine_evaluation_eligibility() -> None:
    record = SourceRightsRecord(
        source_id="doc-1",
        source_sha256=HASH,
        rights_status=RightsStatus.UNRESOLVED,
        access_basis=AccessBasis.PUBLICLY_ACCESSIBLE,
        source_reference="local://source/doc-1",
        terms_reference="https://example.invalid/terms",
        project_authorization_id="auth-1",
        evaluation_eligible=True,
    )
    assert record.evaluation_eligible
    assert record.rights_status == RightsStatus.UNRESOLVED


def test_project_requires_safe_retention_and_explicit_three_tier_plan() -> None:
    project = EvaluationProject(
        project_id="p1",
        name="synthetic",
        created_at=NOW,
        retention_policy=RetentionPolicy(
            workspace_uri="/private/workspace",
            outside_git=True,
            access_control_description="owner only",
            retention_days=90,
            retain_while_replayable=True,
            owner_disposition_required_before_purge=False,
        ),
        external_processing=ExternalProcessingAuthorization(enabled=False),
    )
    assert project.ablation_reference_tier is None
    project_with_taxonomy = EvaluationProject(
        project_id="p-taxonomy",
        name="synthetic taxonomy",
        created_at=NOW,
        retention_policy=project.retention_policy,
        external_processing=project.external_processing,
        complexity_taxonomy_version="project-v1",
        complexity_classes=("low", "high"),
    )
    assert project_with_taxonomy.complexity_taxonomy_version == "project-v1"
    with pytest.raises(ValidationError):
        EvaluationProject(
            project_id="p-taxonomy-invalid",
            name="missing taxonomy version",
            created_at=NOW,
            retention_policy=project.retention_policy,
            external_processing=project.external_processing,
            complexity_classes=("low", "high"),
        )
    with pytest.raises(ValidationError):
        EvaluationProject(
            project_id="p2",
            name="bad",
            created_at=NOW,
            retention_policy=project.retention_policy,
            external_processing=project.external_processing,
            primary_tiers=("mid",),
        )


def test_tier_registry_rejects_latest_and_unsupported_controls() -> None:
    base = dict(
        tier_id="mid",
        display_name="Mid",
        provider="provider",
        model_id="model",
        model_version="v1",
        runtime_name="runtime",
        runtime_version="1",
        endpoint_class="hosted",
        explicit_classification=True,
    )
    assert TierProfile(**base).tier_id == "mid"
    with pytest.raises(ValidationError):
        TierProfile(**{**base, "model_id": "latest"})
    with pytest.raises(ValidationError):
        TierProfile(**{**base, "controls_configured": {"seed": 1}})
    profiles = [
        TierProfile(**{**base, "tier_id": tier}) for tier in ("frontier_high", "mid", "low")
    ]
    assert len(TierRegistry(profiles=tuple(profiles)).profiles) == 3
    with pytest.raises(ValidationError):
        TierRegistry(profiles=tuple([profiles[0], profiles[1], profiles[1]]))


def test_external_processing_requires_project_authorization() -> None:
    with pytest.raises(ValidationError):
        ExternalProcessingAuthorization(enabled=True)


def test_metrics_do_not_encode_na_as_zero() -> None:
    metric = MetricValue(name="f1", status="not_run", sample_count=0, evidence_class="synthetic")
    assert metric.value is None
    with pytest.raises(ValidationError):
        MetricValue(
            name="f1", status="not_run", value=0, sample_count=0, evidence_class="synthetic"
        )
