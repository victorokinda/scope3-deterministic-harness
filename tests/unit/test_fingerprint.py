from pathlib import Path

from src.ingestion.fingerprint import sha256_file


def test_sha256_streams_file_and_returns_lowercase(tmp_path: Path) -> None:
    path = tmp_path / "payload.bin"
    path.write_bytes(b"scope3" * 20000)
    assert sha256_file(path) == "af827b7a95b2de9d331597dbe0786d0d35762bb22af4f1ca1281ed82c1c39e84"
