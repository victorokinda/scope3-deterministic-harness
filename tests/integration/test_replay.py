from src.calculator.engine import calculate_project
from src.calculator.results import canonical_hash
from src.cli import _pipeline_fixture
from src.models.calculation import ValidatedCalculationInput
from src.pipeline.runner import run_case


def test_handover_replay_is_byte_stable() -> None:
    run = run_case(_pipeline_fixture("clean-a1-a3", "unit-replay"))
    handover = ValidatedCalculationInput.model_validate(run.manifest["handover"])
    replay = calculate_project(handover)
    assert canonical_hash(replay) == canonical_hash(run.result)


def test_tampered_manifest_is_rejected() -> None:
    from src.lineage.verify import verify_manifest

    run = run_case(_pipeline_fixture("clean-a1-a3", "unit-tamper"))
    altered = {**run.manifest, "state": "BLOCKED"}
    assert any("manifest hash mismatch" in item for item in verify_manifest(altered))
