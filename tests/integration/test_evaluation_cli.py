import json
from pathlib import Path

from src.cli import app
from typer.testing import CliRunner


def test_report_verify_and_help_use_saved_runs_only(tmp_path):
    run_dir = tmp_path / "runs" / "r1"
    run_dir.mkdir(parents=True)
    (run_dir / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": "r1",
                "status": "blocked",
                "split": "synthetic",
                "evidence_class": "synthetic_only",
                "tier_id": "NA",
                "external_processing": {"enabled": False},
                "stages": [],
                "errors": [],
            }
        ),
        encoding="utf-8",
    )
    runner = CliRunner()
    assert runner.invoke(app, ["evaluate", "report", "--help"]).exit_code == 0
    assert runner.invoke(app, ["evaluate", "verify", "--help"]).exit_code == 0
    report = runner.invoke(app, ["evaluate", "report", "r1", "--project", str(tmp_path)])
    verify = runner.invoke(app, ["evaluate", "verify", "r1", "--project", str(tmp_path)])
    assert report.exit_code == 0, report.output
    assert verify.exit_code == 0, verify.output
    assert (run_dir / "report.md").exists()


def test_project_run_and_list_commands_return_machine_readable_artifacts(tmp_path, monkeypatch):
    from src import cli

    run_dir = tmp_path / "runs" / "run-1"
    run_dir.mkdir(parents=True)
    manifest = {
        "run_id": "run-1",
        "status": "complete",
        "tier_id": "mid",
        "split": "development",
    }
    (run_dir / "run_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def fake_execute(root: Path, **kwargs):
        assert root == tmp_path
        assert kwargs["selected_tiers"] == ["mid"]
        assert kwargs["skills"] == ["construction_epd"]
        return {"run_dirs": [run_dir], "comparison": {}}

    monkeypatch.setattr("src.evaluation.project_runner.execute_project_evaluation", fake_execute)
    runner = CliRunner()
    result = runner.invoke(
        cli.app,
        [
            "evaluate",
            "run",
            "--project",
            str(tmp_path),
            "--split",
            "development",
            "--tier",
            "mid",
            "--skill",
            "construction_epd",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "complete"
    assert payload["runs"][0]["run_id"] == "run-1"
    assert payload["artifact_paths"] == [str(run_dir)]

    listed = runner.invoke(cli.app, ["evaluate", "list", "--project", str(tmp_path)])
    assert listed.exit_code == 0, listed.output
    assert json.loads(listed.output)["runs"][0]["run_id"] == "run-1"


def test_project_cli_synthetic_attempt_persists_blocked_runs_and_exits_nonzero(tmp_path):
    from src.ui.workspace import create_project

    project = tmp_path / "synthetic-project"
    create_project(project, "synthetic CLI gate")
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "evaluate",
            "run",
            "--project",
            str(project),
            "--split",
            "synthetic",
            "--tier",
            "frontier_high",
            "--tier",
            "mid",
            "--tier",
            "low",
            "--skill",
            "construction_epd",
        ],
    )
    assert result.exit_code == 1, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "failed"
    assert len(payload["runs"]) == 3
    assert {record["status"] for record in payload["runs"]} == {"blocked"}
    assert all(
        (Path(record["artifact_path"]) / "run_manifest.json").is_file()
        for record in payload["runs"]
    )


def test_project_cli_runs_all_tiers_with_synthetic_mock_profiles(tmp_path):
    from src.ui.workspace import append_annotation, create_project, ingest_document, save_project

    project_root = tmp_path / "mock-project"
    project = create_project(project_root, "synthetic mock run")
    source = Path("tests/fixtures/synthetic/clean_epd.pdf")
    document = ingest_document(
        project_root,
        source,
        category="construction_epd",
        rights_status="not_applicable",
        access_basis="owner_provided",
        evaluation_eligible=True,
        restrictions="synthetic fixture only",
        source_reference="synthetic fixture",
        authorization_id="local-test-owner",
    )
    document["evidence_class"] = "synthetic"
    document["complexity_class"] = "simple-fixture"
    project["documents"].append(document)
    project["complexity_taxonomy_version"] = "synthetic-fixture-v1"
    project["complexity_classes"] = ["simple-fixture"]
    project["tiers"] = {
        tier: {
            "tier_id": tier,
            "display_name": tier,
            "provider": "mock",
            "model_id": f"synthetic-{tier}",
            "model_version": "fixture-v1",
            "runtime_name": "explicit-mock",
            "runtime_version": "1",
            "endpoint_class": "mock",
            "explicit_classification": True,
            "controls_supported": [],
            "controls_configured": {},
        }
        for tier in ("frontier_high", "mid", "low")
    }
    save_project(project_root, project, event_type="synthetic_mock_setup", summary={})
    append_annotation(
        project_root,
        case_id=document["document_id"],
        source_id=document["document_id"],
        source_sha256=document["sha256"],
        annotator_id="synthetic-owner",
        labels={
            "identity": {"status": "unknown", "claims": []},
            "product_variants": [],
            "declared_units": [],
            "conversion_properties": [],
            "lifecycle_values": [],
            "citations": [],
            "scenario": {"status": "unknown", "claims": []},
            "requires_review": True,
            "abstain": False,
        },
        pass_number=1,
        blind_to_predictions=True,
        guideline_sha256="a" * 64,
    )

    result = CliRunner().invoke(
        app,
        [
            "evaluate",
            "run",
            "--project",
            str(project_root),
            "--split",
            "synthetic",
            "--tier",
            "frontier_high",
            "--tier",
            "mid",
            "--tier",
            "low",
            "--skill",
            "construction_epd",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "complete"
    assert len(payload["runs"]) == 3
    assert {item["status"] for item in payload["runs"]} == {"complete"}
    assert payload["comparison_id"]
    metrics_path = Path(payload["runs"][0]["artifact_path"]) / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert "pdf" in metrics["breakdowns"]["by_format"]
    assert "simple-fixture" in metrics["breakdowns"]["by_complexity"]
    comparison_manifest = next(
        (project_root / "comparisons").glob("*/paired_metrics.json")
    )
    paired = json.loads(comparison_manifest.read_text(encoding="utf-8"))
    assert paired["paired_metrics_status"] == "available"
    assert paired["paired_deltas"]
    assert all(item["exact_match_delta"] == "0" for item in paired["paired_deltas"])
