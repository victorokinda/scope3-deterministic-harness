"""Deterministic versioned climate skill registry with archiving and rollback support."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models.common import Hash256, Id, StrictModel
from ..models.enums import DocumentCategory


class ClimateSkill(StrictModel):
    skill_id: Id
    version: str
    sha256: Hash256
    shared_core_rules: tuple[str, ...]
    supported_categories: tuple[str, ...]
    supported_methods: tuple[str, ...]
    standard_versions: tuple[str, ...]
    terminology_rules: tuple[str, ...]
    indicator_rules: tuple[str, ...]
    field_selection: tuple[str, ...]
    variant_scenario_rules: tuple[str, ...]
    abstentions: tuple[str, ...]
    examples: tuple[str, ...]
    prohibited_inferences: tuple[str, ...]
    judge_rubric: tuple[str, ...]
    regression_fixture_ids: tuple[str, ...]


_ROOT = Path(__file__).resolve().parents[1] / "skills"

KNOWN_EPD_FAMILY_SKILLS: frozenset[str] = frozenset(
    {
        "construction_epd",
        "metal_mineral_plastic_glass",
        "food_beverages",
        "chemical",
        "paper_plastic",
        "textiles",
        "general_epd",
    }
)


def _bump_patch_version(version: str) -> str:
    parts = version.strip().split(".")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"
    return f"{version}.1"


def load_skill(skill_path: Path, *, core_path: Path | None = None) -> ClimateSkill:
    """Load any category skill JSON file merged with the shared climate core and compute SHA-256."""
    payload = json.loads(skill_path.read_text(encoding="utf-8"))
    core_file = core_path or (_ROOT / "climate_core.v1.json")
    core = json.loads(core_file.read_text(encoding="utf-8"))
    payload["shared_core_rules"] = tuple(core["shared_rules"])
    payload["prohibited_inferences"] = tuple(
        [*core["prohibited_inferences"], *payload["prohibited_inferences"]]
    )
    payload["abstentions"] = tuple([*core["abstentions"], *payload["abstentions"]])
    hash_content = {"climate_core": core, "category_skill": payload}
    payload["sha256"] = hashlib.sha256(
        json.dumps(hash_content, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return ClimateSkill.model_validate(payload)


def select_skill(
    category: DocumentCategory, user_context: dict[str, str] | None = None
) -> ClimateSkill:
    _ = user_context  # Context is recorded by caller; category routing remains deterministic.
    name = {
        DocumentCategory.CONSTRUCTION_EPD: "construction_epd.v1.json",
        DocumentCategory.IT_EQUIPMENT_PCF: "it_equipment_pcf.v1.json",
    }.get(category)
    if name is None:
        raise ValueError("no skill is defined for unknown document category")
    return load_skill(_ROOT / name)


def select_skill_by_id(skill_id: str, *, skills_dir: Path | None = None) -> ClimateSkill:
    """Load a family skill by ID (falling back to general_epd.v1.json if absent)."""
    root = skills_dir or _ROOT
    candidate = root / f"{skill_id}.v1.json"
    if not candidate.is_file():
        candidate = root / "general_epd.v1.json"
    if not candidate.is_file():
        raise FileNotFoundError(f"No skill file found for '{skill_id}' in {root}")
    return load_skill(candidate, core_path=root / "climate_core.v1.json")


def list_archived_skills(
    skill_id: str | None = None, *, skills_dir: Path | None = None
) -> list[Path]:
    """List archived skill snapshots newest-first."""
    archive_dir = (skills_dir or _ROOT) / "archive"
    if not archive_dir.is_dir():
        return []
    pattern = f"{skill_id}.v*.json" if skill_id else "*.json"
    return sorted(archive_dir.glob(pattern), reverse=True)


def archive_and_update_skill(
    skill_id: str,
    new_payload: dict[str, Any],
    *,
    skills_dir: Path | None = None,
) -> tuple[Path, Path]:
    """Archive the active skill JSON into archive/ and write the bumped updated skill file."""
    root = skills_dir or _ROOT
    active_path = root / f"{skill_id}.v1.json"
    if not active_path.is_file():
        raise FileNotFoundError(f"Active skill file not found: {active_path}")

    current = json.loads(active_path.read_text(encoding="utf-8"))
    archive_dir = root / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    old_ver = str(current.get("version", "0.0.0"))
    archive_path = archive_dir / f"{skill_id}.v{old_ver}.{stamp}.json"
    shutil.copy2(active_path, archive_path)

    updated = dict(new_payload)
    updated["skill_id"] = skill_id
    if str(updated.get("version", "")) in {"", old_ver}:
        updated["version"] = _bump_patch_version(old_ver)

    # Validate before overwriting active skill
    tmp_path = root / f".{skill_id}.tmp.json"
    tmp_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        load_skill(tmp_path, core_path=root / "climate_core.v1.json")
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    tmp_path.replace(active_path)
    return active_path, archive_path


def rollback_skill(
    skill_id: str,
    *,
    archive_file: Path | None = None,
    skills_dir: Path | None = None,
) -> tuple[Path, Path]:
    """Restore the most recent (or explicitly named) archived version of a skill file."""
    root = skills_dir or _ROOT
    active_path = root / f"{skill_id}.v1.json"
    target_archive = archive_file
    if target_archive is None:
        archives = list_archived_skills(skill_id, skills_dir=root)
        if not archives:
            raise FileNotFoundError(f"No archived versions found for skill '{skill_id}'")
        target_archive = archives[0]
    if not target_archive.is_file():
        raise FileNotFoundError(f"Archive file not found: {target_archive}")
    load_skill(target_archive, core_path=root / "climate_core.v1.json")
    shutil.copy2(target_archive, active_path)
    return active_path, target_archive
