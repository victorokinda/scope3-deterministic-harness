"""Validation and loading for local evaluation project corpora."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from ..models.evaluation import AnnotationRecord, CorpusManifest, SourceRightsRecord


def parser_identity_hash(root: Path, project: dict[str, Any], case_ids: set[str]) -> str:
    records: list[dict[str, Any]] = []
    case_to_document: dict[str, str] = {}
    pairing = project.get("pairing")
    pairing_payload: dict[str, Any] = {}
    if isinstance(pairing, dict) and pairing.get("path"):
        pairing_path = root / str(pairing["path"])
        if pairing_path.is_file():
            pairing_payload = json.loads(pairing_path.read_text(encoding="utf-8"))
            case_to_document = {
                str(item["ledger_row_id"]): str(item["document_id"])
                for item in pairing_payload.get("pairs", [])
                if item.get("ledger_row_id") and item.get("document_id")
            }
    for document in project.get("documents", []):
        document_id = str(document.get("document_id", ""))
        related_cases = {
            case
            for case in case_ids
            if case == document.get("case_id", document_id)
            or case_to_document.get(case) == document_id
        }
        if not related_cases or not document.get("parse_artifact"):
            continue
        path = root / str(document["parse_artifact"])
        payload = json.loads(path.read_text(encoding="utf-8"))
        records.extend(
            {
                "case_id": case_id,
                "source_sha256": document.get("sha256"),
                "parser_name": document.get("parser_name"),
                "parser_version": document.get("parser_version"),
                "configuration": payload.get("configuration", {}),
                "configuration_sha256": payload.get("configuration_sha256"),
            }
            for case_id in sorted(related_cases)
        )
    return canonical_hash(sorted(records, key=lambda item: item["case_id"]))


def code_identity_hash(repository_root: Path) -> str:
    tracked_paths = sorted((repository_root / "src").rglob("*.py"))
    tracked_paths.extend(
        path
        for path in (repository_root / "pyproject.toml", repository_root / "uv.lock")
        if path.is_file()
    )
    identities = {
        path.relative_to(repository_root).as_posix(): _digest(path)
        for path in tracked_paths
        if "__pycache__" not in path.parts
    }
    return canonical_hash(identities)


def canonical_hash(payload: Any) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def freeze_corpus_manifest(root: Path, project: dict[str, Any]) -> tuple[Path, CorpusManifest]:
    """Write an immutable source-free corpus index and point the workspace at it."""
    documents = [item for item in project.get("documents", []) if isinstance(item, dict)]
    assignments = project.get("split_assignments", [])
    pairing = project.get("pairing")
    paired_case_ids: list[str] = []
    if isinstance(pairing, dict) and pairing.get("path"):
        pairing_path = root / str(pairing["path"])
        if pairing_path.is_file():
            paired_case_ids = sorted(
                {
                    str(row["ledger_row_id"])
                    for row in json.loads(pairing_path.read_text(encoding="utf-8")).get("pairs", [])
                    if row.get("state") == "paired" and row.get("ledger_row_id")
                }
            )
    cases = paired_case_ids or sorted(
        str(item.get("case_id", item.get("document_id"))) for item in documents
    )
    family_ids = sorted(
        {
            str(
                next(
                    (row.get("family_id") for row in assignments if row.get("case_id") == case),
                    case,
                )
            )
            for case in cases
        }
    )
    annotation_hashes = []
    for path in sorted((root / "annotations" / "records").glob("*/*.json")):
        annotation_hashes.append(_digest(path))
    pairing_path = root / str((project.get("pairing") or {}).get("path", ""))
    pairing_hash = _digest(pairing_path) if pairing_path.is_file() else None
    retention_hash = canonical_hash(project.get("retention_policy", {}))
    payload = {
        "contract_version": "0.2.1",
        "project_id": project["project_id"],
        "data_version": "sha256:"
        + canonical_hash(
            {
                "sources": [
                    {
                        key: doc.get(key)
                        for key in ("document_id", "sha256", "parse_artifact", "rights_record")
                    }
                    for doc in documents
                ],
                "ledger": project.get("ledger"),
                "pairing": project.get("pairing"),
                "pairing_sha256": pairing_hash,
                "annotations": annotation_hashes,
                "split": project.get("split_manifest_sha256"),
                "retention_sha256": retention_hash,
            }
        ),
        "created_at": datetime.now(UTC).isoformat(),
        "source_manifest_sha256": canonical_hash(documents),
        "ledger_manifest_sha256": canonical_hash(
            {
                key: project.get("ledger", {}).get(key)
                for key in ("source_sha256", "mapping_id", "mapping_version", "status")
            }
        )
        if project.get("ledger")
        else None,
        "pairing_manifest_sha256": pairing_hash,
        "annotation_manifest_sha256": canonical_hash(annotation_hashes),
        "retention_policy_sha256": retention_hash,
        "split_manifest_sha256": project.get("split_manifest_sha256"),
        "case_ids": cases,
        "family_ids": family_ids,
        "evidence_class": "synthetic_only"
        if documents and all(doc.get("evidence_class") == "synthetic" for doc in documents)
        else "mixed_or_real",
    }
    active_path = project.get("active_corpus_manifest")
    if active_path:
        prior_path = root / str(active_path)
        if prior_path.is_file():
            actual_prior_hash = _digest(prior_path)
            expected_prior_hash = project.get("active_corpus_manifest_sha256")
            if expected_prior_hash and actual_prior_hash != expected_prior_hash:
                raise ValueError("active corpus manifest was modified after it was frozen")
            if prior_path.stem != f"manifest-{actual_prior_hash}":
                raise ValueError("active corpus manifest path is not content-addressed")
            prior = CorpusManifest.model_validate_json(prior_path.read_text(encoding="utf-8"))
            if prior.data_version == payload["data_version"]:
                return prior_path, prior
    manifest = CorpusManifest.model_validate(payload)
    manifest_bytes = (
        json.dumps(
            manifest.model_dump(mode="json"), sort_keys=True, indent=2, ensure_ascii=False
        ).encode()
        + b"\n"
    )
    digest = sha256(manifest_bytes).hexdigest()
    path = root / "corpus" / f"manifest-{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != manifest_bytes:
        raise ValueError("corpus manifests are immutable")
    if not path.exists():
        path.write_bytes(manifest_bytes)
    project["active_corpus_manifest"] = str(path.relative_to(root))
    project["active_corpus_manifest_sha256"] = _digest(path)
    return path, manifest


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def load_project_corpus(
    root: Path, project: dict[str, Any], split: str, *, inspect_labels: bool = True
) -> dict[str, Any]:
    """Validate persisted corpus references and return cases for one family split.

    Rights status is provenance only: eligibility requires a recorded access basis and
    explicit evaluation decision, never a particular license value.
    """
    errors: list[str] = []
    active_manifest = project.get("active_corpus_manifest")
    active_manifest_hash = project.get("active_corpus_manifest_sha256")
    if active_manifest:
        active_path = root / str(active_manifest)
        if not active_path.is_file() or _digest(active_path) != active_manifest_hash:
            errors.append("active corpus manifest is missing or its hash does not verify")
    retention = project.get("retention_policy")
    if not isinstance(retention, dict) or not retention.get("workspace_uri"):
        errors.append("project retention policy/workspace reference is missing")
    else:
        if Path(str(retention["workspace_uri"])).expanduser().resolve() != root.resolve():
            errors.append("retention policy workspace reference does not match the project root")
    documents = project.get("documents", [])
    if not isinstance(documents, list):
        raise ValueError("project documents must be a list")
    for doc in documents:
        if not isinstance(doc, dict):
            errors.append("source manifest contains a non-object entry")
            continue
        if not doc.get("document_id") or not doc.get("sha256"):
            errors.append("source manifest entry lacks document ID or SHA-256")
        rights = doc.get("rights_record")
        if not isinstance(rights, dict) or not rights.get("access_basis"):
            errors.append(f"source {doc.get('document_id', 'unknown')} lacks access metadata")
        elif doc.get("evaluation_eligible"):
            try:
                SourceRightsRecord.model_validate(rights)
            except ValueError as exc:
                errors.append(f"source {doc.get('document_id')} rights record is invalid: {exc}")
        if doc.get("evaluation_eligible") and not doc.get("parse_artifact"):
            errors.append(f"eligible source {doc.get('document_id')} lacks parse reference")
        if doc.get("evaluation_eligible") and not doc.get("artifact_uri"):
            errors.append(
                f"eligible source {doc.get('document_id')} lacks source artifact reference"
            )
        if doc.get("parse_artifact"):
            parsed_path = root / str(doc["parse_artifact"])
            if not parsed_path.is_file():
                errors.append(f"source {doc.get('document_id')} parse artifact is missing")
        artifact_uri = doc.get("artifact_uri")
        if artifact_uri:
            source_path = root / "sources" / "registry" / str(artifact_uri)
            if not source_path.is_file() or _digest(source_path) != doc.get("sha256"):
                errors.append(f"source {doc.get('document_id')} source hash does not verify")
    ledger = project.get("ledger")
    if ledger:
        reference = ledger.get("data_path") or ledger.get("path") or ledger.get("rows_path")
        if reference and not (root / str(reference)).is_file():
            errors.append("ledger manifest references a missing artifact")
        digest = ledger.get("source_sha256")
        source_ref = ledger.get("source_reference")
        if not digest or not source_ref:
            errors.append("ledger source manifest lacks source hash or source reference")
        if source_ref and digest:
            ledger_source = root / str(source_ref)
            if not ledger_source.is_file() or _digest(ledger_source) != digest:
                errors.append("ledger source manifest hash does not verify")
    pairing = project.get("pairing")
    pairing_payload: dict[str, Any] = {}
    registered_cases = {
        str(doc.get("case_id", doc.get("document_id", "")))
        for doc in documents
        if isinstance(doc, dict)
    }
    if pairing:
        pairing_path = root / str(pairing.get("path", ""))
        if not pairing_path.is_file():
            errors.append("pairing manifest reference is missing")
        else:
            pairing_payload = json.loads(pairing_path.read_text(encoding="utf-8"))
            registered_cases.update(
                str(item["ledger_row_id"])
                for item in pairing_payload.get("pairs", [])
                if item.get("state") == "paired" and item.get("ledger_row_id")
            )
    assignments = project.get("split_assignments", [])
    split_map: dict[str, dict[str, Any]] = {}
    family_splits: dict[str, set[str]] = {}
    assigned_case_ids: set[str] = set()
    for assignment in assignments:
        if not isinstance(assignment, dict) or not assignment.get("case_id"):
            errors.append("split manifest contains an invalid assignment")
            continue
        case_id = str(assignment["case_id"])
        if case_id in assigned_case_ids:
            errors.append(f"split manifest duplicates case {case_id}")
        assigned_case_ids.add(case_id)
        if not assignment.get("family_id"):
            errors.append(f"split assignment for {case_id} lacks a family ID")
        if assignment.get("split") not in {"development", "validation", "held_out_test"}:
            errors.append(f"split assignment for {case_id} has an invalid split")
        if registered_cases and case_id not in registered_cases:
            errors.append(f"split manifest assigns unregistered case {case_id}")
        split_map[case_id] = assignment
        family = str(assignment.get("family_id") or case_id)
        family_splits.setdefault(family, set()).add(str(assignment.get("split")))
    if any(len(values) > 1 for values in family_splits.values()):
        errors.append("family-level split leakage detected")
    if split != "synthetic" and not project.get("split_frozen"):
        errors.append("family split manifest is not frozen")
    if project.get("split_frozen") and project.get("split_manifest_sha256"):
        split_path = project.get("split_manifest_path")
        if not split_path or not (root / str(split_path)).is_file():
            errors.append("frozen split manifest reference is missing")
        elif _digest(root / str(split_path)) != project["split_manifest_sha256"]:
            errors.append("frozen split manifest hash does not verify")
    cases = []
    if isinstance(pairing, dict) and pairing.get("path"):
        pairing_path = root / str(pairing["path"])
        if pairing_path.is_file():
            pairing_payload = json.loads(pairing_path.read_text(encoding="utf-8"))
    docs_by_id = {
        str(doc.get("document_id")): doc
        for doc in documents
        if isinstance(doc, dict) and doc.get("document_id")
    }
    candidates: list[tuple[str, dict[str, Any]]] = []
    if pairing_payload:
        for pair in pairing_payload.get("pairs", []):
            if pair.get("state") != "paired":
                continue
            source_doc = docs_by_id.get(str(pair.get("document_id")))
            case_id = str(pair.get("ledger_row_id", ""))
            if source_doc is None or not case_id:
                errors.append("paired case references a missing source or ledger row")
                continue
            candidates.append((case_id, source_doc))
    else:
        candidates = [
            (str(doc.get("case_id", doc.get("document_id", ""))), doc)
            for doc in documents
            if isinstance(doc, dict)
        ]
    for case_id, doc in candidates:
        if not isinstance(doc, dict) or not doc.get("evaluation_eligible"):
            continue
        assignment = split_map.get(case_id)
        if split == "synthetic":
            if doc.get("evidence_class") != "synthetic":
                continue
        elif not assignment or assignment.get("split") != split:
            continue
        if inspect_labels and split in {"development", "validation", "held_out_test"}:
            case_key = sha256(case_id.encode()).hexdigest()[:24]
            records_dir = root / "annotations" / "records" / case_key
            records = sorted(records_dir.glob("*.json")) if records_dir.is_dir() else []
            if not records:
                errors.append(f"case {case_id} has no annotation pass")
                continue
            record = max(
                (json.loads(path.read_text(encoding="utf-8")) for path in records),
                key=lambda item: max(
                    (int(row.get("pass_number", 0)) for row in item.get("passes", [])),
                    default=0,
                ),
            )
            try:
                AnnotationRecord.model_validate(record)
            except ValueError as exc:
                errors.append(f"case {case_id} annotation record is invalid: {exc}")
                continue
            if record.get("source_id") != doc.get("document_id") or record.get(
                "source_sha256"
            ) != doc.get("sha256"):
                errors.append(f"case {case_id} annotation source identity does not match")
                continue
            passes = record.get("passes", [])
            protocol = project.get("annotation_protocol", {})
            required_passes = set(protocol.get("required_pass_numbers", [1]))
            observed_passes = {int(item.get("pass_number", 0)) for item in passes}
            if (
                not passes
                or not required_passes.issubset(observed_passes)
                or any(not item.get("completed_at") for item in passes)
            ):
                errors.append(f"case {case_id} annotation passes are incomplete")
                continue
            if protocol.get("require_independent_annotator"):
                annotators = {int(item["pass_number"]): item.get("annotator_id") for item in passes}
                selected_annotators = {annotators.get(number) for number in required_passes}
                if None in selected_annotators or len(selected_annotators) != len(required_passes):
                    errors.append(f"case {case_id} annotation passes are not independent")
                    continue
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
            pass_records = {
                max(int(row.get("pass_number", 0)) for row in item.get("passes", [])): item
                for item in (json.loads(path.read_text(encoding="utf-8")) for path in records)
            }
            for pass_number in required_passes:
                pass_record = pass_records.get(pass_number)
                if not pass_record:
                    errors.append(f"case {case_id} pass {pass_number} record is missing")
                    continue
                labels_path = (
                    root
                    / "annotations"
                    / "labels"
                    / f"{case_key}-{pass_record.get('annotation_version')}.json"
                )
                if not labels_path.is_file():
                    errors.append(f"case {case_id} pass {pass_number} labels are missing")
                    continue
                labels = json.loads(labels_path.read_text(encoding="utf-8"))
                if not isinstance(labels, dict) or not required.issubset(labels):
                    errors.append(f"case {case_id} pass {pass_number} labels are incomplete")
                elif sha256(
                    json.dumps(
                        labels, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    ).encode()
                ).hexdigest() != pass_record.get("labels_sha256"):
                    errors.append(f"case {case_id} pass {pass_number} label hash does not verify")
        cases.append(
            {
                **doc,
                "case_id": case_id,
                "family_id": (assignment or {}).get("family_id", case_id),
            }
        )
    if split != "synthetic" and not cases:
        errors.append(f"no cases are registered in split {split}")
    if errors:
        raise ValueError("invalid project corpus: " + "; ".join(errors))
    return {
        "split": split,
        "cases": cases,
        "split_sha256": project.get("split_manifest_sha256", "NA"),
    }
