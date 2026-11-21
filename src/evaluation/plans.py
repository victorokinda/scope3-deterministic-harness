"""Immutable analysis plan creation and verification."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..extraction.prompts import prompt_hash
from ..extraction.skills import select_skill
from ..models.enums import DocumentCategory
from ..models.evaluation import AnalysisPlan, Split
from .project import code_identity_hash, freeze_corpus_manifest, parser_identity_hash


def _hash_file(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def freeze_analysis_plan(
    root: Path,
    project: dict[str, Any],
    *,
    split: str,
    mode: str,
    tiers: list[str],
    skills: list[str],
    metrics: list[str],
    reason: str | None = None,
    prior_plan_sha256: str | None = None,
) -> tuple[Path, AnalysisPlan, str]:
    corpus_path, corpus = freeze_corpus_manifest(root, project)
    split_hash = project.get("split_manifest_sha256")
    if split in {"development", "validation", "held_out_test"} and not split_hash:
        raise ValueError("development, validation, and held-out plans require a frozen split")
    if split_hash is None:
        split_hash = sha256(b"synthetic").hexdigest()
    if split == "held_out_test":
        consumed_versions = project.get("held_out_consumptions", {}).values()
        corpus_hash = _hash_file(corpus_path)
        if any(
            item.get("split_sha256") == split_hash
            and (
                item.get("corpus_data_version") == corpus.data_version
                or item.get("corpus_manifest_sha256") == corpus_hash
            )
            for item in consumed_versions
        ):
            raise ValueError(
                "this held-out corpus/split was already consumed; create an approved new "
                "corpus and split version, then amend the plan"
            )
    if len(set(tiers)) != len(tiers) or len(set(skills)) != len(skills):
        raise ValueError("plan tiers and skills must be unique")
    profile_snapshots = {}
    for tier in tiers:
        profile = project.get("tiers", {}).get(tier)
        if not profile:
            raise ValueError(f"analysis plan tier profile is missing: {tier}")
        profile_snapshots[tier] = {
            "profile_sha256": sha256(
                json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
        }
    skill_categories = {
        "construction_epd": DocumentCategory.CONSTRUCTION_EPD,
        "it_equipment_pcf": DocumentCategory.IT_EQUIPMENT_PCF,
    }
    if not skills or set(skills) - set(skill_categories):
        raise ValueError("analysis plan requires explicitly supported extraction skills")
    skills_map = {skill_id: select_skill(skill_categories[skill_id]).sha256 for skill_id in skills}
    cohort = tuple(
        case_id
        for case_id in corpus.case_ids
        if split == "synthetic"
        or any(
            row.get("case_id") == case_id and row.get("split") == split
            for row in project.get("split_assignments", [])
        )
    )
    if not cohort:
        raise ValueError("analysis plan split has no registered corpus cases")
    repository_root = Path(__file__).parents[2]
    prior_version = int(project.get("analysis_plan_version", 0))
    plan = AnalysisPlan(
        plan_id=str(uuid4()),
        version=prior_version + 1,
        project_id=str(project["project_id"]),
        corpus_manifest_sha256=_hash_file(corpus_path),
        split=Split(split),
        split_manifest_sha256=str(split_hash),
        case_ids=cohort,
        mode=mode,
        tiers=profile_snapshots,
        skill_sha256=skills_map,
        prompt_sha256=prompt_hash(),
        parser_sha256=parser_identity_hash(root, project, set(cohort)),
        rubric_sha256=_hash_file(Path(__file__).parents[1] / "verification" / "rubric.py"),
        code_sha256=code_identity_hash(repository_root),
        schema_sha256=_hash_file(
            Path(__file__).parents[2]
            / "specs"
            / "contracts"
            / "evaluation-schema-digests-1.5.0.txt"
        ),
        calculator_sha256=_hash_file(Path(__file__).parents[1] / "calculator" / "engine.py"),
        metrics=tuple(metrics),
        frozen_at=datetime.now(UTC),
        supersedes_plan_sha256=prior_plan_sha256,
        amendment_reason=reason,
    )
    body = json.dumps(plan.model_dump(mode="json"), sort_keys=True, indent=2) + "\n"
    digest = sha256(body.encode()).hexdigest()
    path = root / "plans" / f"analysis-plan-{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != body:
        raise ValueError("analysis plan artifacts are immutable")
    if not path.exists():
        path.write_text(body, encoding="utf-8")
    project["analysis_plan_frozen"] = True
    project["analysis_plan_sha256"] = digest
    project["analysis_plan_path"] = str(path.relative_to(root))
    project["analysis_plan_version"] = plan.version
    return path, plan, digest
