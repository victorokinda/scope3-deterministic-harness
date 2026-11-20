import json

from src.cli import app
from typer.testing import CliRunner


def test_report_and_verify_commands_use_saved_runs_only(tmp_path):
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
