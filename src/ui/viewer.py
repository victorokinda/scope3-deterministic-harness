"""Offline source and citation presentation helpers."""

from pathlib import Path
from typing import Any


def citation_location(citation: dict[str, Any]) -> str:
    return ":".join(
        str(citation.get(key, "?")) for key in ("document_id", "page_number", "element_id")
    )


def local_source(path: Path) -> bytes:
    if not path.is_file():
        raise FileNotFoundError(path)
    return path.read_bytes()
