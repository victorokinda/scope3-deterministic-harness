"""Deterministic versioned climate skill registry."""

import hashlib
import json
from pathlib import Path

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


def load_skill(skill_path: Path) -> ClimateSkill:
    """Load any category skill JSON file merged with the shared climate core and compute SHA-256."""
    payload = json.loads(skill_path.read_text(encoding="utf-8"))
    core = json.loads((_ROOT / "climate_core.v1.json").read_text(encoding="utf-8"))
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
