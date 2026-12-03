from src import __version__
from src.cli import app
from typer.testing import CliRunner

runner = CliRunner()


def test_version_option() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_help_lists_v2_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in (
        "ingest-docs",
        "ingest-ledger",
        "run",
        "optimize",
        "capstone",
        "calc",
        "ui",
        "ui-smoke",
    ):
        assert cmd in result.stdout
