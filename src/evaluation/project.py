"""Strict local corpus/project manifest loader for evaluation."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Any

from ..models.evaluation import AnalysisDimensions, EvaluationPurpose


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def load_project(root: Path, split: str, *, include_labels: bool = True) -> dict[str, Any]:
    """Load a project.json and validate its source, ledger, label and family split refs.

    Paths are project-relative and manifests are JSON. Labels are never opened for
    held-out iteration (include_labels=False).
    """
    root = root.resolve()
    project_path = root / "project.json"
    project = json.loads(project_path.read_text(encoding="utf-8"))
    if project.get("schema_version") != "evaluation-project-v1":
        raise ValueError("project.json schema_version must be evaluation-project-v1")
    try:
        EvaluationPurpose(project["purpose"])
    except (KeyError, ValueError) as exc:
        raise ValueError("project purpose must be default, capstone, or optimization") from exc
    if split not in {"development", "validation", "held_out_test"}:
        raise ValueError("split must be development, validation, or held_out_test")
    if not project.get("retention") or not project["retention"].get("access_control"):
        raise ValueError("project retention and access-control metadata are required")
    if not project["retention"].get("outside_git", False):
        raise ValueError("source workspace must be outside Git")
    if not project.get("tiers") or set(project["tiers"]) != {"frontier_high", "mid", "low"}:
        raise ValueError("tiers must explicitly map frontier_high, mid, and low")
    taxonomy_version = project.get("complexity_taxonomy_version")
    taxonomy_classes = project.get("complexity_classes")
    if not taxonomy_version or not isinstance(taxonomy_classes, list) or not taxonomy_classes:
        raise ValueError("project must freeze a versioned complexity taxonomy")
    cases = project.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("project requires nonempty cases")
    seen: set[str] = set()
    family_splits: dict[str, str] = {}
    selected = []
    for case in cases:
        cid, family, assigned = case.get("case_id"), case.get("family_id"), case.get("split")
        if not cid or cid in seen or not family:
            raise ValueError("case IDs must be unique and each case needs a family_id")
        seen.add(cid)
        prior = family_splits.setdefault(family, assigned)
        if prior != assigned:
            raise ValueError(f"family {family} is assigned to multiple splits")
        source_path = (root / case["source_manifest"]).resolve()
        ledger_path = (root / case["ledger_manifest"]).resolve()
        if root not in source_path.parents or root not in ledger_path.parents:
            raise ValueError("manifest paths must remain inside the project")
        source = json.loads(source_path.read_text(encoding="utf-8"))
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        for manifest, kind in ((source, "source"), (ledger, "ledger")):
            if manifest.get("manifest_type") != kind or not manifest.get("sha256"):
                raise ValueError(f"invalid {kind} manifest for case {cid}")
        if not source.get("rights_status") or not source.get("access_basis"):
            raise ValueError(f"rights/access metadata missing for case {cid}")
        if not source.get("retention_reference"):
            raise ValueError(f"retention reference missing for case {cid}")
        try:
            raw_dimensions = case["analysis_dimensions"]
            required_dimensions = {
                "document_type",
                "source_format",
                "rendering_class",
                "complexity_class",
                "complexity_taxonomy_version",
            }
            if not required_dimensions.issubset(raw_dimensions):
                raise ValueError("dimensions must explicitly contain every declared value")
            dimensions = AnalysisDimensions.model_validate({**raw_dimensions, "split": assigned})
            if dimensions.complexity_taxonomy_version != taxonomy_version:
                raise ValueError("case complexity taxonomy version differs from project")
            if dimensions.complexity_class not in taxonomy_classes:
                raise ValueError("case complexity class is absent from the frozen taxonomy")
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(
                f"case {cid} needs explicit, valid analysis_dimensions; values are never inferred"
            ) from exc
        if assigned == split:
            item = {
                "case": case,
                "dimensions": dimensions.model_dump(mode="json"),
                "source": source,
                "ledger": ledger,
                "source_manifest_sha256": digest(source_path),
                "ledger_manifest_sha256": digest(ledger_path),
            }
            if include_labels:
                labels_path = (root / case["labels"]).resolve()
                if root not in labels_path.parents:
                    raise ValueError("label paths must remain inside project")
                labels = json.loads(labels_path.read_text(encoding="utf-8"))
                if labels.get("case_id") != cid or not labels.get("annotation_passes"):
                    raise ValueError(f"labels or annotation passes incomplete for {cid}")
                for annotation_pass in labels["annotation_passes"]:
                    if not annotation_pass.get("completed_at") or not annotation_pass.get(
                        "annotation_sha256"
                    ):
                        raise ValueError(f"annotation pass incomplete for {cid}")
                item["labels"] = labels
                item["labels_sha256"] = digest(labels_path)
            selected.append(item)
    if not selected:
        raise ValueError(f"project has no cases in split {split}")
    return {
        "root": root,
        "project": project,
        "project_sha256": digest(project_path),
        "split": split,
        "cases": selected,
    }
