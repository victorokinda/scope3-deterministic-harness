import json
import shutil

from src.cli import app
from typer.testing import CliRunner


def test_version_and_contract_validation() -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["--version"]).exit_code == 0
    assert runner.invoke(app, ["contracts", "validate"]).exit_code == 0


def test_evaluation_cli_optimization_commands(tmp_path) -> None:
    runner = CliRunner()
    project = tmp_path / "optimization-project"
    shutil.copytree("tests/fixtures/evaluation_project", project)
    command = [
        "evaluate",
        "run",
        "--project",
        str(project),
        "--split",
        "development",
        "--tiers",
        "low",
        "--offline",
    ]
    first = runner.invoke(app, command)
    assert first.exit_code == 0, first.output
    first_payload = json.loads(first.output)
    first_id = first_payload["runs"][0]["run_id"]
    skill_path = project / "skills/extraction.json"
    skill_path.write_text(skill_path.read_text() + "\n")
    second = runner.invoke(app, command)
    assert second.exit_code == 0, second.output
    second_id = json.loads(second.output)["runs"][0]["run_id"]

    comparison = runner.invoke(
        app,
        [
            "evaluate",
            "compare",
            "--project",
            str(project),
            "--run-id",
            first_id,
            "--run-id",
            second_id,
        ],
    )
    assert comparison.exit_code == 0, comparison.output
    assert json.loads(comparison.output)["status"] == "complete"
    listed = runner.invoke(app, ["evaluate", "list", "--project", str(project)])
    assert listed.exit_code == 0
    assert len(json.loads(listed.output)["runs"]) == 2
    verified = runner.invoke(
        app,
        ["evaluate", "verify", "--project", str(project), "--run-id", first_id],
    )
    assert verified.exit_code == 0
    assert json.loads(verified.output)["status"] == "verified"
    report = runner.invoke(
        app,
        [
            "evaluate",
            "report",
            "--project",
            str(project),
            "--run-id",
            first_id,
            "--format",
            "json",
        ],
    )
    assert report.exit_code == 0
    assert json.loads(report.output)["artifact_path"].endswith("optimization_report.json")
