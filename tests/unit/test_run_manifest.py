from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from src.models.evaluation import (
    EvaluationPurpose,
    EvaluationRunManifest,
    ExternalProcessingAuthorization,
    RunStatus,
    Split,
    SplitPermission,
)

NOW = datetime(2026, 11, 20, tzinfo=UTC)
HASH = "b" * 64


def manifest(**changes: object) -> EvaluationRunManifest:
    data: dict[str, object] = dict(
        run_id="run-1",
        manifest_sha256=HASH,
        project_id="project-1",
        project_purpose=EvaluationPurpose.CAPSTONE,
        created_at=NOW,
        code_revision="git:synthetic-fixture",
        runtime_name="python",
        runtime_version="3.11",
        lockfile_sha256=HASH,
        split=Split.DEVELOPMENT,
        status=RunStatus.COMPLETE,
        tier_id="frontier_high",
        tier_profile_sha256=HASH,
        input_manifest_sha256=HASH,
        parser_configuration_sha256=HASH,
        skill_sha256=HASH,
        prompt_sha256=HASH,
        rubric_sha256=HASH,
        calculator_sha256=HASH,
        analysis_plan_sha256=HASH,
        external_processing=ExternalProcessingAuthorization(enabled=False),
        stages=(),
    )
    data.update(changes)
    return EvaluationRunManifest(**data)


def test_partial_run_cannot_include_metrics() -> None:
    with pytest.raises(ValidationError):
        manifest(
            status=RunStatus.PARTIAL,
            metrics=(
                {
                    "name": "f1",
                    "status": "observed",
                    "value": "1",
                    "sample_count": 1,
                    "evidence_class": "synthetic",
                },
            ),
        )


def test_held_out_requires_final_frozen_action() -> None:
    with pytest.raises(ValidationError):
        manifest(split=Split.HELD_OUT_TEST)
    assert manifest(split=Split.HELD_OUT_TEST, held_out_final_action=True)


def test_iteration_permissions_shield_held_out_labels() -> None:
    assert SplitPermission(
        split=Split.HELD_OUT_TEST,
        iteration_allowed=False,
        label_retrieval_allowed=False,
        final_scoring_allowed=True,
    )
    with pytest.raises(ValidationError):
        SplitPermission(
            split=Split.HELD_OUT_TEST,
            iteration_allowed=True,
            label_retrieval_allowed=True,
            final_scoring_allowed=True,
        )


def test_complete_run_cannot_contain_error_records() -> None:
    with pytest.raises(ValidationError):
        manifest(
            errors=(
                {
                    "error_id": "e1",
                    "code": "stage_error",
                    "message": "failed",
                    "stage_id": "kie",
                    "retryable": False,
                    "occurred_at": NOW,
                },
            )
        )
