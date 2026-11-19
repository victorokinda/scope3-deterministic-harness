"""Stable JSON serialization used for lineage hashes."""

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

CANONICALIZATION = "scope3-json-c14n-v1"


def _plain(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        rendered = value.isoformat()
        return rendered[:-6] + "Z" if rendered.endswith("+00:00") else rendered
    if isinstance(value, Decimal):
        return format(value, "f")
    if hasattr(value, "model_dump"):
        return _plain(value.model_dump(mode="python"))
    if isinstance(value, dict):
        return {str(key): _plain(val) for key, val in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    if hasattr(value, "value"):
        return value.value
    return value


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        _plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()
