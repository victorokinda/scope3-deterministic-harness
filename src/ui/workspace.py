"""Local project workspace operations used by the Streamlit workbench."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..ingestion.cache import ParseCache, build_parse_artifact
from ..ingestion.fingerprint import sha256_file
from ..ingestion.ledger import load_ledger
from ..ingestion.parsers import DoclingParser, PyMuPDFParser
from ..ingestion.registry import DocumentRegistryStore
from ..ingestion.sources import read_captured_html, read_xlsx

MAX_DOCUMENT_BYTES = 100 * 1024 * 1024
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DOCUMENT_MEDIA = {
    ".pdf": "application/pdf",
    ".html": "text/html",
    ".htm": "text/html",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def default_workspace_path() -> Path:
    """Return a per-user local application directory outside the repository."""
    return Path.home() / ".local" / "share" / "scope3-harness" / "projects" / "default"


def _assert_outside_git(root: Path) -> Path:
    resolved = root.expanduser().resolve()
    if (resolved / ".git").exists() or any(
        (parent / ".git").exists() for parent in resolved.parents
    ):
        raise ValueError("project workspaces must be outside Git repositories")
    return resolved


def _atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
    if os.name == "posix":
        path.chmod(0o600)


def append_event(root: Path, event_type: str, values: dict[str, Any]) -> dict[str, Any]:
    """Append a content-hashed local project event without source/ledger values."""
    body = {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "timestamp": datetime.now(UTC).isoformat(),
        "values": values,
    }
    body["event_sha256"] = sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    path = root / "events" / "project_events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(body, sort_keys=True, default=str) + "\n")
    if os.name == "posix":
        path.chmod(0o600)
    return body


def create_project(root: Path, name: str, *, retention_days: int | None = None) -> dict[str, Any]:
    root = _assert_outside_git(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        root.chmod(0o700)
    config_path = root / "project.json"
    if config_path.exists():
        return load_project(root)
    for directory in (
        "raw_documents",
        "sources",
        "ledger/source",
        "ledger/rows",
        "pairings",
        "annotations/records",
        "annotations/labels",
        "predictions",
        "hitl",
        "calculations",
        "runs",
        "comparisons",
        "exports",
        "events",
        "corpus",
        "plans",
        "splits",
        "cache/runs",
        "held_out/consumed",
    ):
        (root / directory).mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            (root / directory).chmod(0o700)
    project: dict[str, Any] = {
        "contract_version": "0.2.1",
        "project_id": str(uuid4()),
        "name": name.strip() or root.name,
        "created_at": datetime.now(UTC).isoformat(),
        "workspace_uri": str(root),
        "retention_policy": {
            "workspace_uri": str(root),
            "outside_git": True,
            "access_control_description": (
                "Local owner-controlled directory with restrictive POSIX permissions "
                "when supported."
            ),
            "retain_while_replayable": True,
            "owner_disposition_required_before_purge": True,
            "retention_days": retention_days,
            "export_source_bytes_by_default": False,
        },
        "external_processing": {"enabled": False},
        "source_rights": [],
        "source_dispositions": [],
        "primary_tiers": ["frontier_high", "mid", "low"],
        "ablation_reference_tier": None,
        "complexity_taxonomy_version": None,
        "complexity_classes": [],
        "annotation_protocol": {
            "required_pass_numbers": [1],
            "require_independent_annotator": False,
        },
        "tiers": {},
        "annotators": {"owner_id": "", "additional_ids": []},
        "annotation_delay_days": None,
        "documents": [],
        "ledger": None,
        "ledger_imports": [],
        "pairing": None,
        "cases": [],
        "split_assignments": [],
        "split_frozen": False,
        "runs": [],
        "comparisons": [],
    }
    project["evaluation_contract"] = {
        "contract_version": project["contract_version"],
        "project_id": project["project_id"],
        "name": project["name"],
        "created_at": project["created_at"],
        "retention_policy": project["retention_policy"],
        "external_processing": project["external_processing"],
        "source_rights": [],
        "primary_tiers": project["primary_tiers"],
        "ablation_reference_tier": project["ablation_reference_tier"],
        "complexity_taxonomy_version": project.get("complexity_taxonomy_version"),
        "complexity_classes": project.get("complexity_classes", []),
        "annotation_protocol": project.get("annotation_protocol", {}),
    }
    _atomic_json(config_path, project)
    append_event(root, "project_created", {"project_id": project["project_id"]})
    return project


def load_project(root: Path) -> dict[str, Any]:
    root = _assert_outside_git(root)
    payload = json.loads((root / "project.json").read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("contract_version") not in {"0.2.0", "0.2.1"}:
        raise ValueError("unsupported or invalid local project manifest")
    from ..models.evaluation import EvaluationProject, TierProfile

    EvaluationProject.model_validate(payload.get("evaluation_contract", {}))
    for tier_profile in payload.get("tiers", {}).values():
        TierProfile.model_validate(
            {
                key: value
                for key, value in tier_profile.items()
                if key not in {"endpoint", "api_key_env"}
            }
        )
    return payload


def save_project(
    root: Path, project: dict[str, Any], *, event_type: str, summary: dict[str, Any]
) -> None:
    config_path = root / "project.json"
    if config_path.is_file():
        prior = json.loads(config_path.read_text(encoding="utf-8"))
        if prior.get("split_frozen") and any(
            prior.get(key) != project.get(key)
            for key in ("complexity_taxonomy_version", "complexity_classes")
        ):
            raise ValueError("frozen split locks the project complexity taxonomy")
    project["evaluation_contract"] = {
        "contract_version": project["contract_version"],
        "project_id": project["project_id"],
        "name": project["name"],
        "created_at": project["created_at"],
        "retention_policy": project["retention_policy"],
        "external_processing": project["external_processing"],
        "source_rights": project.get("source_rights", []),
        "primary_tiers": project["primary_tiers"],
        "ablation_reference_tier": project["ablation_reference_tier"],
        "complexity_taxonomy_version": project.get("complexity_taxonomy_version"),
        "complexity_classes": project.get("complexity_classes", []),
        "annotation_protocol": project.get("annotation_protocol", {}),
    }
    from ..models.evaluation import EvaluationProject

    EvaluationProject.model_validate(project["evaluation_contract"])
    configured_classes = set(project.get("complexity_classes", []))
    if configured_classes:
        unrecognized = {
            str(document["complexity_class"])
            for document in project.get("documents", [])
            if document.get("complexity_class")
            and document["complexity_class"] not in configured_classes
        }
        if unrecognized:
            raise ValueError("document complexity class must be in the versioned project taxonomy")
    _atomic_json(root / "project.json", project)
    append_event(root, event_type, summary)


def _capture_for_file(
    path: Path,
    *,
    document_id: str,
    document_sha256: str,
    parser_name: str,
    category: str,
    source_url: str,
    retrieved_at: str,
) -> tuple[dict[str, Any], str, str]:
    media = DOCUMENT_MEDIA[path.suffix.casefold()]
    if media == "application/pdf":
        parser = DoclingParser() if parser_name == "docling" else PyMuPDFParser()
        parsed = parser.parse(path, document_id=document_id, document_sha256=document_sha256)
        key = ParseCache.cache_key(
            document_sha256,
            parser.name,
            parser.version,
            parser.configuration,
            {"ocr_enabled": str(parser_name == "docling").lower()},
        )
        return (
            build_parse_artifact(
                parsed,
                key,
                ocr_configuration={"ocr_enabled": str(parser_name == "docling").lower()},
            ),
            parser.name,
            parser.version,
        )
    if media == "text/html":
        captured = read_captured_html(path, source_url=source_url, retrieved_at=retrieved_at)
        key = ParseCache.cache_key(
            document_sha256,
            "captured-html",
            "1.0.0",
            {"source_url": source_url, "retrieved_at": retrieved_at},
            {},
        )
        return ({"artifact_id": key, "capture": asdict(captured)}, "captured-html", "1.0.0")
    captured_xlsx = read_xlsx(path)
    key = ParseCache.cache_key(document_sha256, "captured-xlsx", "1.0.0", {"mode": "read_only"}, {})
    return ({"artifact_id": key, "capture": asdict(captured_xlsx)}, "captured-xlsx", "1.0.0")


def ingest_document(
    root: Path,
    source: Path,
    *,
    category: str,
    rights_status: str,
    access_basis: str,
    evaluation_eligible: bool,
    restrictions: str,
    source_reference: str,
    authorization_id: str,
    terms_reference: str = "",
    terms_sha256: str = "",
    source_url: str = "",
    retrieved_at: str = "",
    parser_name: str = "pymupdf",
) -> dict[str, Any]:
    """Register/copy one explicit source and write a content-addressed local parse result."""
    if not source.is_file() or source.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("source is missing or exceeds the 100 MiB intake limit")
    media = DOCUMENT_MEDIA.get(source.suffix.casefold())
    if media is None:
        raise ValueError("unsupported document format")
    root = root.expanduser().resolve()
    registry = DocumentRegistryStore(root / "sources" / "registry")
    record, created = registry.register(
        source,
        media_type=media,
        document_category=category,
        source_uri=source_url or None,
        upload_actor="local_project_owner",
        parser_name="pending",
        parser_version="pending",
    )
    stored_source = registry.source_path(record)
    if os.name == "posix":
        stored_source.chmod(0o600)
    parse_error: str | None = None
    artifact: dict[str, Any] | None = None
    parser_actual, parser_version = "unparsed", "unavailable"
    try:
        capture, parser_actual, parser_version = _capture_for_file(
            stored_source,
            document_id=record.document_id,
            document_sha256=record.sha256,
            parser_name=parser_name,
            category=category,
            source_url=source_url,
            retrieved_at=retrieved_at,
        )
        key = str(capture.get("artifact_id", uuid4()))
        capture.update(
            {
                "document_id": record.document_id,
                "document_sha256": record.sha256,
                "parser_name": parser_actual,
                "parser_version": parser_version,
            }
        )
        artifact_path = root / "sources" / "parsed" / f"{key}.json"
        if not artifact_path.exists():
            _atomic_json(artifact_path, capture)
        artifact = capture
    except Exception as exc:  # Persist a visible failure state with a non-sensitive message.
        parse_error = f"{type(exc).__name__}: parsing failed; source retained for review"
    record_payload = record.model_dump(mode="json")
    record_payload.update(
        {
            "category": category,
            "parse_status": "parsed" if artifact else "failed",
            "parser_name": parser_actual,
            "parser_version": parser_version,
            "parse_artifact": str(
                (root / "sources" / "parsed" / f"{artifact['artifact_id']}.json").relative_to(root)
            )
            if artifact
            else None,
            "parse_error": parse_error,
            "source_reference": source_reference or source.name,
            "terms_reference": terms_reference or None,
            "terms_sha256": terms_sha256 or None,
            "rights_status": rights_status,
            "access_basis": access_basis,
            "evaluation_eligible": evaluation_eligible,
            "restrictions": restrictions,
            "ingested_at": datetime.now(UTC).isoformat(),
            "duplicate": not created,
        }
    )
    record_payload["rights_record"] = {
        "source_id": record.document_id,
        "source_sha256": record.sha256,
        "rights_status": rights_status,
        "access_basis": access_basis,
        "source_reference": source_reference or source.name,
        "terms_reference": terms_reference or None,
        "terms_sha256": terms_sha256 or None,
        "restrictions": [item.strip() for item in restrictions.split(",") if item.strip()],
        "project_authorization_id": authorization_id,
        "evaluation_eligible": evaluation_eligible,
    }
    return record_payload


def import_ledger(root: Path, source: Path, mapping_path: Path) -> dict[str, Any]:
    if source.suffix.casefold() not in {".csv", ".json"}:
        raise ValueError("ledger file must be CSV or JSON")
    digest = sha256_file(source)
    destination = root / "ledger" / "source" / digest / source.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        shutil.copyfile(source, destination)
        if os.name == "posix":
            destination.chmod(0o600)
    result = load_ledger(destination, mapping_path=mapping_path)
    payload = {
        "source_filename": source.name,
        "source_sha256": digest,
        "source_reference": str(destination.relative_to(root)),
        "mapping_id": result.mapping_id,
        "mapping_version": result.mapping_version,
        "imported_at": datetime.now(UTC).isoformat(),
        "rows": [row.model_dump(mode="json") for row in result.rows],
        "errors": [error.__dict__ for error in result.errors],
        "status": "imported_with_errors" if result.errors else "imported",
    }
    _atomic_json(root / "ledger" / "rows" / f"{digest}.json", payload)
    return payload


def purge_source(
    root: Path,
    project: dict[str, Any],
    *,
    document_id: str,
    owner_id: str,
    disposition: str,
    confirmation: str,
) -> dict[str, Any]:
    """Remove one source and parsed text after explicit local owner disposition."""
    configured_owner = str(project.get("annotators", {}).get("owner_id", ""))
    if not configured_owner or owner_id.strip() != configured_owner:
        raise ValueError("disposition must be attributed to the configured local project owner")
    if not disposition.strip():
        raise ValueError("a written owner disposition is required before purge")
    if confirmation != "PURGE":
        raise ValueError('type "PURGE" to confirm source and parsed-evidence removal')
    record = next(
        (item for item in project.get("documents", []) if item.get("document_id") == document_id),
        None,
    )
    if record is None:
        raise ValueError("document is not registered in this project")
    if record.get("source_purged"):
        raise ValueError("source has already been purged")
    root = root.expanduser().resolve()
    registry_path = (root / "sources" / "registry" / str(record["artifact_uri"])).resolve()
    parsed_path = (
        (root / str(record.get("parse_artifact"))).resolve()
        if record.get("parse_artifact")
        else None
    )
    if not registry_path.is_relative_to(root) or (
        parsed_path is not None and not parsed_path.is_relative_to(root)
    ):
        raise ValueError("registered source paths must remain inside the project workspace")
    disposition_record = {
        "document_id": document_id,
        "source_sha256": record["sha256"],
        "owner_id": owner_id.strip(),
        "disposition": disposition.strip(),
        "disposed_at": datetime.now(UTC).isoformat(),
        "source_bytes_removed": registry_path.is_file(),
        "parsed_evidence_removed": bool(parsed_path and parsed_path.is_file()),
    }
    registry_path.unlink(missing_ok=True)
    if parsed_path is not None:
        parsed_path.unlink(missing_ok=True)
    for item in project.get("documents", []):
        if item.get("document_id") == document_id:
            item["source_purged"] = True
    project.setdefault("source_dispositions", []).append(disposition_record)
    save_project(
        root,
        project,
        event_type="source_purged_by_owner_disposition",
        summary={
            "document_id": document_id,
            "source_sha256": record["sha256"],
            "disposition_sha256": sha256(disposition.strip().encode()).hexdigest(),
        },
    )
    return disposition_record


def append_annotation(
    root: Path,
    *,
    case_id: str,
    source_id: str,
    source_sha256: str,
    annotator_id: str,
    labels: dict[str, Any],
    pass_number: int,
    blind_to_predictions: bool,
    guideline_sha256: str,
) -> dict[str, Any]:
    from ..models.evaluation import AnnotationPass, AnnotationRecord

    if not annotator_id.strip():
        raise ValueError("annotator ID is required (local attribution only)")
    required = {
        "identity",
        "product_variants",
        "declared_units",
        "conversion_properties",
        "lifecycle_values",
        "citations",
        "scenario",
        "requires_review",
        "abstain",
    }
    missing = required - set(labels)
    if missing:
        raise ValueError(f"gold labels need all extraction fields; missing {sorted(missing)}")
    if labels["requires_review"] is not None and not isinstance(labels["requires_review"], bool):
        raise ValueError("requires_review must be true, false, or null/unknown")
    if not isinstance(labels["abstain"], bool):
        raise ValueError("abstain must be true or false")
    canonical = json.dumps(labels, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    labels_hash = sha256(canonical.encode()).hexdigest()
    pass_hash = labels_hash
    now = datetime.now(UTC)
    annotation_pass = AnnotationPass(
        pass_number=pass_number,
        annotator_id=annotator_id,
        started_at=now,
        completed_at=now,
        blind_to_predictions=blind_to_predictions,
        annotation_sha256=pass_hash,
    )
    case_key = sha256(case_id.encode("utf-8")).hexdigest()[:24]
    record_dir = root / "annotations" / "records" / case_key
    record_dir.mkdir(parents=True, exist_ok=True)
    existing_records = [
        json.loads(path.read_text(encoding="utf-8")) for path in record_dir.glob("*.json")
    ]
    latest: dict[str, Any] = max(
        existing_records,
        key=lambda item: max(
            (int(entry.get("pass_number", 0)) for entry in item.get("passes", [])),
            default=0,
        ),
        default={},
    )
    prior_passes = latest.get("passes", [])
    expected_number = max((int(item.get("pass_number", 0)) for item in prior_passes), default=0) + 1
    if pass_number != expected_number:
        raise ValueError(f"annotation pass must be appended in order; expected {expected_number}")
    if existing_records:
        project = load_project(root)
        if project.get("annotation_protocol", {}).get("require_independent_annotator") and any(
            item.get("annotator_id") == annotator_id for item in prior_passes
        ):
            raise ValueError("annotation protocol requires a distinct annotator for this pass")
    annotation = AnnotationRecord(
        annotation_id=str(uuid4()),
        case_id=case_id,
        source_id=source_id,
        source_sha256=source_sha256,
        annotation_version=f"pass-{pass_number}-{labels_hash[:12]}",
        guideline_sha256=guideline_sha256,
        passes=tuple(
            [AnnotationPass.model_validate(item) for item in prior_passes] + [annotation_pass]
        ),
        labels_sha256=labels_hash,
    )
    path = record_dir / f"{annotation.annotation_version}.json"
    if path.exists():
        raise ValueError("this exact annotation version already exists; edits append a new pass")
    _atomic_json(path, annotation.model_dump(mode="json"))
    labels_path = (
        root / "annotations" / "labels" / f"{case_key}-{annotation.annotation_version}.json"
    )
    _atomic_json(labels_path, labels)
    append_event(
        root,
        "gold_annotation_pass",
        {
            "case_id": case_id,
            "annotation_id": annotation.annotation_id,
            "annotation_version": annotation.annotation_version,
            "pass_number": pass_number,
            "labels_sha256": labels_hash,
            "annotator_id": annotator_id,
            "blind_to_predictions": blind_to_predictions,
        },
    )
    return annotation.model_dump(mode="json")


def immutable_run(root: Path, run_id: str, payload: dict[str, Any]) -> Path:
    destination = root / "runs" / run_id
    if destination.exists():
        raise ValueError("run IDs are immutable and cannot be reused")
    destination.mkdir(parents=True)
    if os.name == "posix":
        destination.chmod(0o700)
    _atomic_json(destination / "run_manifest.json", payload)
    return destination
