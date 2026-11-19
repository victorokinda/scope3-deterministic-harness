from src.lineage.manifest import create_manifest
from src.lineage.verify import verify_manifest


def test_manifest_tamper_is_rejected() -> None:
    value = create_manifest(
        run_id="r",
        case_id="c",
        project_id="p",
        state="BLOCKED",
        events=[],
        handover=None,
        result=None,
        failures=[],
    )
    value["state"] = "CALCULATED"
    assert any("manifest hash mismatch" in error for error in verify_manifest(value))


def test_tamper_verify_command_returns_nonzero(tmp_path) -> None:
    import json

    from src.cli import app
    from typer.testing import CliRunner

    value = create_manifest(
        run_id="r-cli",
        case_id="c",
        project_id="p",
        state="BLOCKED",
        events=[],
        handover=None,
        result=None,
        failures=[],
    )
    value["state"] = "CALCULATED"
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    result = CliRunner().invoke(app, ["verify", str(path)])
    assert result.exit_code == 1
