"""Offline synthetic evaluation and fail-closed model-backed execution boundary."""

from typing import Any

from .configs import get_config, load_model_matrix


def evaluate(config: str, dataset: dict[str, Any], *, model_backed: bool = False) -> dict[str, Any]:
    selected = get_config(config)
    if dataset.get("split") != "synthetic" or dataset.get("evidence_class") != "synthetic_only":
        raise ValueError("this runner only accepts explicitly labeled synthetic fixtures")
    metadata: dict[str, Any] = {"model_mode": "none", "model": None}
    if model_backed:
        matrix = load_model_matrix()
        metadata = {"model_mode": "pinned", "model": matrix[selected.name].model_dump()}
    return {
        "configuration": selected.name,
        "split": "synthetic",
        "evidence_class": "synthetic_only",
        "case_count": len(dataset["cases"]),
        "cases": dataset["cases"],
        "metrics": None,
        "limitation": "Synthetic fixtures are plumbing checks, not benchmark evidence.",
        "model_metadata": metadata,
    }
