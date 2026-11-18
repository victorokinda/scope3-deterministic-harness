from src.cli import app
from typer.testing import CliRunner


def test_version_and_contract_validation() -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["--version"]).exit_code == 0
    assert runner.invoke(app, ["contracts", "validate"]).exit_code == 0
