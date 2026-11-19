"""Tamper and linkage verification for locally exported manifests."""

import json
from pathlib import Path
from typing import Any

from .canonicalize import CANONICALIZATION, canonical_hash
from .manifest import CONTEXT


def verify_manifest(value: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = {
        "@context",
        "@id",
        "@type",
        "manifestVersion",
        "createdAt",
        "runId",
        "caseId",
        "projectId",
        "state",
        "sourceHashes",
        "events",
        "eventChainHead",
        "handover",
        "handoverHash",
        "result",
        "failures",
        "canonicalization",
        "manifestSha256",
    }
    if not required.issubset(value):
        errors.append("manifest schema required fields are missing")
    if value.get("@type") != "CalculationRun" or value.get("manifestVersion") != "1.0.0":
        errors.append("manifest schema type or version is invalid")
    if not isinstance(value.get("events"), list) or not isinstance(value.get("failures"), list):
        errors.append("manifest schema events/failures must be arrays")
    if any(not isinstance(item, str) or len(item) != 64 for item in value.get("sourceHashes", [])):
        errors.append("manifest schema source hash is invalid")
    if value.get("@context") != CONTEXT:
        errors.append("unknown or mismatched JSON-LD context")
    if value.get("canonicalization") != CANONICALIZATION:
        errors.append("unsupported canonicalization algorithm")
    expected = canonical_hash({k: v for k, v in value.items() if k != "manifestSha256"})
    if value.get("manifestSha256") != expected:
        errors.append("manifest hash mismatch")
    events = value.get("events", [])
    previous = None
    previous_hash = None
    seen: set[str] = set()
    for event in events:
        calculated = canonical_hash({k: v for k, v in event.items() if k != "event_hash"})
        if event.get("event_hash") != calculated:
            errors.append(f"event hash mismatch: {event.get('event_id')}")
        if event.get("prior_event_id") != previous:
            errors.append(f"event chain link mismatch: {event.get('event_id')}")
        if event.get("prior_state_hash") != previous_hash:
            errors.append(f"event state hash link mismatch: {event.get('event_id')}")
        if event.get("event_id") in seen:
            errors.append(f"duplicate event ID: {event.get('event_id')}")
        seen.add(event.get("event_id"))
        previous = event.get("event_id")
        previous_hash = event.get("new_state_hash")
    if value.get("eventChainHead") != (events[-1].get("event_hash") if events else None):
        errors.append("event chain head mismatch")
    if value.get("handover") is not None and value.get("handoverHash") != canonical_hash(
        value["handover"]
    ):
        errors.append("handover hash mismatch")
    return errors


def verify_file(path: Path) -> list[str]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"manifest unreadable: {type(exc).__name__}"]
    if not isinstance(value, dict):
        return ["manifest root must be an object"]
    return verify_manifest(value)
