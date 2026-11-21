"""Acceptance coverage for project corpus, held-out, and iteration safeguards."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from src.cli import app
from src.evaluation.cache import RunCache
from src.evaluation.project import freeze_corpus_manifest, load_project_corpus
from src.evaluation.reporting import generate_comparison, generate_run_reports, verify_run_artifacts
from src.ui.workspace import append_annotation, create_project, ingest_document, save_project
from typer.testing import CliRunner


def _project(
    root: Path,
    *,
    split: str,
    annotation_passes: list[tuple[int, str]] | None = None,
    with_tiers: bool = False,
) -> tuple[dict, dict]:
    project = create_project(root, "governance fixture")
    document = ingest_document(
        root,
        Path("tests/fixtures/synthetic/clean_epd.pdf"),
        category="construction_epd",
        rights_status="unknown",
        access_basis="owner_provided",
        evaluation_eligible=True,
        restrictions="local synthetic test fixture",
        source_reference="synthetic fixture",
        authorization_id="local-test-owner",
    )
    document.update({"evidence_class": "synthetic", "case_id": document["document_id"]})
    project["documents"].append(document)
    project["annotation_protocol"] = {
        "required_pass_numbers": [number for number, _ in (annotation_passes or [(1, "owner")])],
        "require_independent_annotator": len(annotation_passes or []) > 1,
    }
    if with_tiers:
        project["tiers"] = {
            tier: {
                "tier_id": tier,
                "display_name": tier,
                "provider": "mock",
                "model_id": f"fixture-{tier}",
                "model_version": "fixture-v1",
                "runtime_name": "deterministic-fake",
                "runtime_version": "1",
                "endpoint_class": "mock",
                "explicit_classification": True,
                "controls_supported": [],
                "controls_configured": {},
            }
            for tier in ("frontier_high", "mid", "low")
        }
    assignments = [{"case_id": document["case_id"], "family_id": "family-1", "split": split}]
    split_bytes = json.dumps(
        {"version": "1", "assignments": assignments},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    split_hash = hashlib.sha256(split_bytes).hexdigest()
    split_path = root / "splits" / f"{split_hash}.json"
    split_path.parent.mkdir(parents=True, exist_ok=True)
    split_path.write_bytes(split_bytes)
    project.update(
        {
            "split_assignments": assignments,
            "split_frozen": True,
            "split_manifest_sha256": split_hash,
            "split_manifest_path": str(split_path.relative_to(root)),
        }
    )
    save_project(root, project, event_type="test_setup", summary={})
    if annotation_passes:
        labels = {
            "identity": {"status": "unknown", "claims": []},
            "product_variants": [],
            "declared_units": [],
            "conversion_properties": [],
            "lifecycle_values": [],
            "citations": [],
            "scenario": {"status": "unknown", "claims": []},
            "requires_review": False,
            "abstain": False,
        }
        for number, annotator in annotation_passes:
            append_annotation(
                root,
                case_id=document["case_id"],
                source_id=document["document_id"],
                source_sha256=document["sha256"],
                annotator_id=annotator,
                labels=labels,
                pass_number=number,
                blind_to_predictions=True,
                guideline_sha256="a" * 64,
            )
    return project, document


def _freeze_corpus(root: Path) -> dict:
    project = json.loads((root / "project.json").read_text(encoding="utf-8"))
    freeze_corpus_manifest(root, project)
    save_project(root, project, event_type="corpus_snapshot", summary={})
    return project


def test_run_cache_isolated_by_run_and_all_inference_identities(tmp_path):
    first = RunCache(tmp_path, "run-a")
    second = RunCache(tmp_path, "run-b")
    base = {"case": "c", "model": "m", "skill": "s1", "prompt": "p"}
    first_key = first.key("inference", base)
    assert first_key != first.key("inference", {**base, "skill": "s2"})
    assert first_key != first.key("inference", {**base, "prompt": "p2"})
    path_a = first.put("inference", first_key, {"value": 1})
    path_b = second.put("inference", first_key, {"value": 2})
    assert path_a != path_b
    assert first.get("inference", first_key) == {"value": 1}
    assert second.get("inference", first_key) == {"value": 2}


def test_corpus_loader_enforces_declared_annotation_passes_without_free_use_rights(tmp_path):
    root = tmp_path / "project"
    project, _ = _project(root, split="validation", annotation_passes=[(1, "owner")])
    project["annotation_protocol"] = {
        "required_pass_numbers": [1, 2],
        "require_independent_annotator": True,
    }
    save_project(root, project, event_type="annotation_protocol", summary={})

    with pytest.raises(ValueError, match="annotation passes are incomplete"):
        load_project_corpus(root, _freeze_corpus(root), "validation")

    append_annotation(
        root,
        case_id=project["documents"][0]["case_id"],
        source_id=project["documents"][0]["document_id"],
        source_sha256=project["documents"][0]["sha256"],
        annotator_id="reviewer",
        labels={
            "identity": {"status": "unknown", "claims": []},
            "product_variants": [],
            "declared_units": [],
            "conversion_properties": [],
            "lifecycle_values": [],
            "citations": [],
            "scenario": {"status": "unknown", "claims": []},
            "requires_review": False,
            "abstain": False,
        },
        pass_number=2,
        blind_to_predictions=True,
        guideline_sha256="a" * 64,
    )
    current = _freeze_corpus(root)
    loaded = load_project_corpus(root, current, "validation")
    assert loaded["cases"][0]["case_id"] == project["documents"][0]["case_id"]
    assert current["documents"][0]["rights_record"]["rights_status"] == "unknown"


def test_held_out_requires_plan_then_consumes_exact_plan_once(tmp_path):
    root = tmp_path / "heldout-project"
    _project(
        root,
        split="held_out_test",
        annotation_passes=[(1, "owner")],
        with_tiers=True,
    )
    _freeze_corpus(root)
    runner = CliRunner()
    plan = runner.invoke(
        app,
        [
            "evaluate",
            "plan",
            "freeze",
            "--project",
            str(root),
            "--split",
            "held_out_test",
            "--mode",
            "primary",
            "--tier",
            "frontier_high",
            "--tier",
            "mid",
            "--tier",
            "low",
            "--skill",
            "construction_epd",
            "--metric",
            "field_exact_match",
        ],
    )
    assert plan.exit_code == 0, plan.output
    run_args = [
        "evaluate",
        "run",
        "--project",
        str(root),
        "--split",
        "held_out_test",
        "--final-intent",
        "--tier",
        "frontier_high",
        "--tier",
        "mid",
        "--tier",
        "low",
        "--skill",
        "construction_epd",
    ]
    first = runner.invoke(app, run_args)
    assert first.exit_code == 0, first.output
    assert json.loads(first.output)["status"] == "complete"
    second = runner.invoke(app, run_args)
    assert second.exit_code == 1
    assert json.loads(second.output)["status"] == "failed"
    bypass = runner.invoke(
        app,
        [
            "evaluate",
            "plan",
            "freeze",
            "--project",
            str(root),
            "--split",
            "held_out_test",
            "--mode",
            "primary",
            "--tier",
            "frontier_high",
            "--tier",
            "mid",
            "--tier",
            "low",
            "--skill",
            "construction_epd",
            "--metric",
            "field_exact_match",
        ],
    )
    assert bypass.exit_code == 2
    assert "already consumed" in bypass.output

    project = json.loads((root / "project.json").read_text(encoding="utf-8"))
    assignments = project["split_assignments"]
    assignments[0]["family_id"] = "family-corrected-v2"
    assignments_path = root / "approved-split-v2.json"
    assignments_path.write_text(json.dumps(assignments), encoding="utf-8")
    amended_split = runner.invoke(
        app,
        [
            "evaluate",
            "split",
            "amend",
            "--project",
            str(root),
            "--assignments",
            str(assignments_path),
            "--reason",
            "Corrected an approved family assignment.",
        ],
    )
    assert amended_split.exit_code == 0, amended_split.output
    amended_plan = runner.invoke(
        app,
        [
            "evaluate",
            "plan",
            "amend",
            "--project",
            str(root),
            "--split",
            "held_out_test",
            "--mode",
            "primary",
            "--tier",
            "frontier_high",
            "--tier",
            "mid",
            "--tier",
            "low",
            "--skill",
            "construction_epd",
            "--metric",
            "field_exact_match",
            "--reason",
            "Corrected the approved family split version.",
        ],
    )
    assert amended_plan.exit_code == 0, amended_plan.output
    rescored = runner.invoke(app, run_args)
    assert rescored.exit_code == 0, rescored.output


def test_legacy_project_migration_preserves_original_and_creates_copy(tmp_path):
    from src.evaluation.cli_commands import migrate_project_copy

    legacy_root = tmp_path / "legacy-project"
    project = create_project(legacy_root, "legacy fixture")
    project["contract_version"] = "0.2.0"
    project["evaluation_contract"]["contract_version"] = "0.2.0"
    legacy_path = legacy_root / "project.json"
    legacy_path.write_text(json.dumps(project, sort_keys=True, indent=2) + "\n")
    original = legacy_path.read_bytes()
    target = tmp_path / "migrated-project"

    result = migrate_project_copy(legacy_root, target)
    migrated = json.loads((target / "project.json").read_text(encoding="utf-8"))
    assert result["project"] == str(target / "project.json")
    assert migrated["contract_version"] == "0.2.1"
    assert migrated["migration_history"][0]["from"] == "0.2.0"
    assert legacy_path.read_bytes() == original


def test_held_out_iteration_refusal_does_not_read_labels(tmp_path, monkeypatch):
    from src.evaluation import project_runner

    root = tmp_path / "heldout-refusal"
    _project(root, split="held_out_test", annotation_passes=[(1, "owner")])
    _freeze_corpus(root)
    calls = 0

    def deny_label_read(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise AssertionError("held-out label read without a valid final plan")

    monkeypatch.setattr(project_runner, "_annotation_labels", deny_label_read)
    result = project_runner.execute_project_evaluation(
        root,
        mode="Primary comparison (all three tiers)",
        split="held_out_test",
        selected_tiers=["frontier_high", "mid", "low"],
        skills=["construction_epd"],
        final_intent=True,
    )
    assert calls == 0
    assert result["run_dirs"]


def test_fake_provider_failures_skill_snapshots_cost_na_and_iteration_pairing(
    tmp_path, monkeypatch
):
    from src.evaluation.project_runner import execute_project_evaluation
    from src.extraction import skills as skill_registry

    root = tmp_path / "iteration-project"
    project, document = _project(
        root,
        split="validation",
        annotation_passes=[(1, "owner")],
        with_tiers=True,
    )
    skill_root = tmp_path / "skills"
    skill_root.mkdir()
    shutil.copyfile("src/skills/climate_core.v1.json", skill_root / "climate_core.v1.json")
    skill_path = skill_root / "construction_epd.v1.json"
    shutil.copyfile("src/skills/construction_epd.v1.json", skill_path)
    monkeypatch.setattr(skill_registry, "_ROOT", skill_root)
    fixture_path = root / "mock_provider.json"
    fixture_path.write_text(
        json.dumps(
            {
                "cases": {
                    document["case_id"]: {
                        "tiers": {
                            "frontier_high": {"response": {}, "usage": {"input_tokens": 12}},
                            "mid": {"response": {}},
                            "low": {"failure": "synthetic timeout"},
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    for profile in project["tiers"].values():
        profile["mock_fixture"] = "mock_provider.json"
    save_project(root, project, event_type="fixture_profiles", summary={})
    _freeze_corpus(root)

    first = execute_project_evaluation(
        root,
        mode="Primary comparison (all three tiers)",
        split="validation",
        selected_tiers=["frontier_high", "mid", "low"],
        skills=["construction_epd"],
    )
    first_manifests = [
        json.loads((path / "run_manifest.json").read_text(encoding="utf-8"))
        for path in first["run_dirs"]
    ]
    assert [item["status"] for item in first_manifests] == ["complete", "complete", "failed"]
    high_metrics = json.loads((first["run_dirs"][0] / "metrics.json").read_text())
    assert (
        next(item for item in high_metrics["metrics"] if item["name"] == "model_cost")["status"]
        == "na"
    )
    high_manifest = first_manifests[0]
    assert high_manifest["skill_snapshots"]
    assert high_manifest["mock_fixture_snapshots"]
    assert high_manifest["cache_hashes"]
    assert verify_run_artifacts(first["run_dirs"][0])["manifest_integrity"] == "verified"

    first_skill_hash = first_manifests[0]["skill_hashes"]
    changed_skill = json.loads(skill_path.read_text(encoding="utf-8"))
    changed_skill["version"] = "synthetic-iteration-2"
    skill_path.write_text(json.dumps(changed_skill), encoding="utf-8")
    second = execute_project_evaluation(
        root,
        mode="Primary comparison (all three tiers)",
        split="validation",
        selected_tiers=["frontier_high", "mid", "low"],
        skills=["construction_epd"],
    )
    second_manifest = json.loads((second["run_dirs"][0] / "run_manifest.json").read_text())
    assert second_manifest["skill_hashes"] != first_skill_hash
    assert first_manifests[0]["run_id"] != second_manifest["run_id"]

    comparison = generate_comparison(
        tmp_path / "skill-iteration-comparison",
        [first["run_dirs"][0], second["run_dirs"][0]],
        iteration=True,
    )
    paired = json.loads(comparison["metrics"].read_text(encoding="utf-8"))
    assert paired["comparison_kind"] == "skill_iteration"
    assert paired["paired_metrics_status"] == "available"
    before_report = (first["run_dirs"][0] / "report.md").read_bytes()
    generate_run_reports(first["run_dirs"][0])
    assert (first["run_dirs"][0] / "report.md").read_bytes() == before_report
