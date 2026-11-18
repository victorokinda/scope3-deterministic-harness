from pathlib import Path

from src.contracts import build_json_schemas, validate_contract_bundle


def test_schema_generation_is_deterministic(tmp_path: Path) -> None:
    first = build_json_schemas(tmp_path)
    before = {path.name: path.read_bytes() for path in first}
    build_json_schemas(tmp_path)
    assert before == {path.name: path.read_bytes() for path in first}
    assert validate_contract_bundle(tmp_path).valid
