"""Content-addressed immutable parse-artifact cache."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from .parsers import ParsedDocument


class ParseCache:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def cache_key(
        document_sha256: str,
        parser_name: str,
        parser_version: str,
        configuration: str | dict[str, Any],
        ocr_configuration: str | dict[str, Any],
    ) -> str:
        payload = json.dumps(
            {
                "document_sha256": document_sha256,
                "parser_name": parser_name,
                "parser_version": parser_version,
                "configuration": configuration,
                "ocr_configuration": ocr_configuration,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.root / f"{key}.json"
        if not path.is_file():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("cached parse artifact must be a JSON object")
        return cast(dict[str, Any], payload)

    def put(self, key: str, artifact: dict[str, Any]) -> Path:
        path = self.root / f"{key}.json"
        serialized = json.dumps(artifact, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        if path.exists():
            existing = path.read_text(encoding="utf-8")
            if existing != serialized:
                raise ValueError(
                    "parse cache entries are immutable; use a new parser/configuration key"
                )
            return path
        temporary = path.with_suffix(".tmp")
        temporary.write_text(serialized, encoding="utf-8")
        temporary.replace(path)
        return path


def build_parse_artifact(
    parsed: ParsedDocument,
    artifact_id: str,
    *,
    ocr_configuration: dict[str, str],
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """Add immutable run metadata and content digests to the parser payload."""
    artifact: dict[str, Any] = parsed.to_dict()
    artifact["artifact_id"] = artifact_id
    artifact["schema_version"] = "1.0.0"
    artifact["created_at"] = (created_at or datetime.now(UTC)).isoformat()
    artifact["configuration_sha256"] = hashlib.sha256(
        json.dumps(
            {
                "configuration": parsed.configuration,
                "ocr_configuration": ocr_configuration,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    artifact["artifact_sha256"] = hashlib.sha256(
        json.dumps(artifact, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()
    return artifact
