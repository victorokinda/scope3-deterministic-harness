"""YAML-backed UI configuration loader for the Scope 3 v2 Streamlit wizard."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

DEFAULT_UI_CONFIG_PATH = Path(__file__).resolve().parent / "ui_config.yaml"


def load_ui_config(path: Path | str | None = None) -> dict[str, Any]:
    env_override = os.getenv("SCOPE3_UI_CONFIG")
    target = Path(path or env_override or DEFAULT_UI_CONFIG_PATH)
    data = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"UI config at {target} must be a YAML mapping")
    return data
