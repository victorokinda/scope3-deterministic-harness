"""Versioned JSON-LD audit manifest and local immutable run store."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from .canonicalize import CANONICALIZATION, canonical_hash

CONTEXT = json.loads((Path(__file__).parent / "context.v1.json").read_text(encoding="utf-8"))


def create_manifest(
    *,
    run_id: str,
    case_id: str,
    project_id: str,
    state: str,
    events: list[dict[str, Any]],
    handover: dict[str, Any] | None,
    result: dict[str, Any] | None,
    failures: list[dict[str, Any]],
    source_hashes: list[str] | None = None,
) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "@context": CONTEXT,
        "@id": f"urn:scope3:run:{run_id}",
        "@type": "CalculationRun",
        "manifestVersion": "1.0.0",
        "createdAt": datetime.now(UTC).isoformat(),
        "runId": run_id,
        "caseId": case_id,
        "projectId": project_id,
        "state": state,
        "sourceHashes": source_hashes or [],
        "events": events,
        "eventChainHead": events[-1]["event_hash"] if events else None,
        "handover": handover,
        "handoverHash": canonical_hash(handover) if handover else None,
        "result": result,
        "failures": failures,
        "canonicalization": CANONICALIZATION,
        "manifestSha256": "",
    }
    manifest["manifestSha256"] = canonical_hash(
        {k: v for k, v in manifest.items() if k != "manifestSha256"}
    )
    return manifest


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )


class RunStore:
    """Local content-preserving run store; IDs are never overwritten."""

    def __init__(self, root: Path = Path("data/runs")) -> None:
        self.root = root

    def path(self, run_id: str) -> Path:
        return self.root / f"{run_id}.json"

    def save(self, run_id: str, manifest: dict[str, Any]) -> Path:
        path = self.path(run_id)
        if path.exists():
            raise FileExistsError(f"run already exists: {run_id}")
        write_manifest(path, manifest)
        return path

    def load(self, run_id: str) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(self.path(run_id).read_text(encoding="utf-8")))
