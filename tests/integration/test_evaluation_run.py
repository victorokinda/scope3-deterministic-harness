from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import pytest
from src.evaluation.dataset import load_dataset
from src.evaluation.runner import evaluate
from src.evaluation.workflow import compare_saved_runs, report_run, run, verify_run


def test_offline_synthetic_evaluation_is_labeled():
    dataset = load_dataset("synthetic")
    result = evaluate("B", dataset)
    assert result["split"] == "synthetic"
    assert result["evidence_class"] == "synthetic_only"
    assert result["case_count"] > 0


def test_three_tier_run_creates_immutable_paired_artifacts():
    with TemporaryDirectory() as temporary:
        project = Path(temporary) / "project"
        copytree(
            Path("tests/fixtures/evaluation_project"),
            project,
            ignore=lambda _directory, names: ["artifacts"] if "artifacts" in names else [],
        )
        result = run(project, "development", "all", "test", True)
        assert len(result["runs"]) == 3
        assert result["comparison"]["comparison_id"]
        for item in result["runs"]:
            run_path = Path(item["artifact_path"])
            assert verify_run(run_path)["status"] == "verified"
            assert (run_path / "run_manifest.json").exists()
            assert not (run_path / "report.md").exists()
            assert (run_path / "optimization_report.json").exists()
            metrics = __import__("json").loads((run_path / "metrics.json").read_text())
            assert metrics["aggregates"][0]["dimensions"]["document_type"] == "construction_epd"


def test_skill_hash_change_creates_distinct_run_identity():
    with TemporaryDirectory() as temporary:
        project = Path(temporary) / "project"
        copytree(
            Path("tests/fixtures/evaluation_project"),
            project,
            ignore=lambda _directory, names: ["artifacts"] if "artifacts" in names else [],
        )
        first = run(project, "development", "low", "first", True)["runs"][0]
        skill = project / "skills/extraction.json"
        skill.write_text(skill.read_text() + "\n")
        second = run(project, "development", "low", "second", True)["runs"][0]
        assert first["run_id"] != second["run_id"]
        import json

        first_manifest = json.loads(
            (Path(first["artifact_path"]) / "run_manifest.json").read_text()
        )
        second_manifest = json.loads(
            (Path(second["artifact_path"]) / "run_manifest.json").read_text()
        )
        assert first_manifest["skill_sha256"] != second_manifest["skill_sha256"]


def test_capstone_project_gets_report_profile_only():
    import json

    with TemporaryDirectory() as temporary:
        project = Path(temporary) / "project"
        copytree(
            Path("tests/fixtures/evaluation_project"),
            project,
            ignore=lambda _directory, names: ["artifacts"] if "artifacts" in names else [],
        )
        config_path = project / "project.json"
        config = json.loads(config_path.read_text())
        config["purpose"] = "capstone"
        config_path.write_text(json.dumps(config))
        result = run(project, "development", "low", "capstone", True)
        run_path = Path(result["runs"][0]["artifact_path"])
        assert (run_path / "report.md").exists()
        assert not (run_path / "optimization_report.json").exists()
        regenerated = report_run(run_path, "json")
        assert regenerated["artifact_path"].endswith("report.json")


def test_default_project_keeps_only_core_run_artifacts():
    import json

    with TemporaryDirectory() as temporary:
        project = Path(temporary) / "project"
        copytree(
            Path("tests/fixtures/evaluation_project"),
            project,
            ignore=lambda _directory, names: ["artifacts"] if "artifacts" in names else [],
        )
        config_path = project / "project.json"
        config = json.loads(config_path.read_text())
        config["purpose"] = "default"
        config_path.write_text(json.dumps(config))
        result = run(project, "development", "all", "daily", True)
        run_path = Path(result["runs"][0]["artifact_path"])
        assert (run_path / "run_manifest.json").exists()
        assert (run_path / "predictions.jsonl").exists()
        assert (run_path / "stage_events.jsonl").exists()
        assert (run_path / "calculations.jsonl").exists()
        assert (run_path / "metrics.json").exists()
        assert not (run_path / "score_records.jsonl").exists()
        assert not (run_path / "report.md").exists()
        assert not (run_path / "optimization_report.json").exists()
        comparison = json.loads(
            (Path(result["comparison"]["artifact_path"]) / "paired_metrics.json").read_text()
        )
        assert comparison["aggregate_deltas"]
        report = report_run(run_path, "json")
        assert report["generated"] is False
        assert report["artifact_path"].endswith("metrics.json")
        config["purpose"] = "capstone"
        config_path.write_text(json.dumps(config))
        with pytest.raises(ValueError, match="purpose is immutable"):
            run(project, "development", "low", "changed-purpose", True)


def test_optimization_report_regenerates_paired_skill_metrics():
    import json

    with TemporaryDirectory() as temporary:
        project = Path(temporary) / "project"
        copytree(
            Path("tests/fixtures/evaluation_project"),
            project,
            ignore=lambda _directory, names: ["artifacts"] if "artifacts" in names else [],
        )
        first = run(project, "development", "low", "before", True)["runs"][0]
        skill = project / "skills/extraction.json"
        skill.write_text(skill.read_text() + "\n")
        second = run(project, "development", "low", "after", True)["runs"][0]
        comparison = compare_saved_runs(project / "artifacts", [first["run_id"], second["run_id"]])
        report = json.loads(
            (Path(comparison["artifact_path"]) / "optimization_report.json").read_text()
        )
        delta = report["paired_scores"][0]
        assert delta["left_skill_sha256"] != delta["right_skill_sha256"]
        assert delta["f1_delta"] == 0
        assert report["paired_case_count"] == 1
