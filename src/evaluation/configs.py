"""Fail-closed ablation definitions and pinned model matrix."""

import json
from pathlib import Path
from typing import Literal

from pydantic import model_validator

from ..models.common import StrictModel


class AblationConfig(StrictModel):
    name: Literal["A", "B", "C", "D"]
    description: str
    research_only: bool = False
    judge_retry: bool = False
    hitl: bool = False
    theta: float | None = None


class ModelMatrix(StrictModel):
    provider: str
    model_id: str
    model_version: str
    runtime: str = "local"

    @model_validator(mode="after")
    def pinned(self) -> "ModelMatrix":
        if any(
            not v.strip() or v.casefold() == "latest"
            for v in (self.provider, self.model_id, self.model_version)
        ):
            raise ValueError("provider, model_id, and immutable model_version must be pinned")
        return self


_CONFIGS = {
    "A": AblationConfig(name="A", description="Unconstrained end-to-end LLM", research_only=True),
    "B": AblationConfig(name="B", description="Single-pass extraction and deterministic math"),
    "C": AblationConfig(
        name="C",
        description="Extraction, structured judge/retry, deterministic math",
        judge_retry=True,
    ),
    "D": AblationConfig(
        name="D",
        description="C plus theta=0.90 HITL",
        judge_retry=True,
        hitl=True,
        theta=0.90,
    ),
}


def get_config(name: str) -> AblationConfig:
    try:
        return _CONFIGS[name.upper()]
    except KeyError as exc:
        raise ValueError(f"unknown ablation configuration: {name}") from exc


def load_model_matrix(path: Path | None = None) -> dict[str, ModelMatrix]:
    path = path or Path(__file__).with_name("model_matrix.yaml")
    # model_matrix.yaml uses JSON, which is a strict YAML subset and needs no
    # runtime YAML dependency for this security-sensitive configuration.
    raw = json.loads(path.read_text(encoding="utf-8"))
    matrix = raw.get("models", {})
    if set(matrix) != set("ABCD"):
        raise ValueError("model matrix must explicitly configure A, B, C, and D")
    return {key: ModelMatrix.model_validate(value) for key, value in matrix.items()}
