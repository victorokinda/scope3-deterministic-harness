from src.cli import app
from typer.testing import CliRunner


def test_ambiguous_fixture_routes_to_review_offline() -> None:
    result = CliRunner().invoke(
        app, ["validate-case", "tests/fixtures/synthetic/ambiguous_epd.json"]
    )
    assert result.exit_code == 0, result.output
    assert "NEEDS_REVIEW" in result.output
    assert "calculation_allowed=false" in result.output
