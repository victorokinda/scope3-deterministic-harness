"""Immutable run-scoped inference, judge, and output cache namespace."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from typing import Any


class RunCache:
    """Cache entries cannot be shared across run IDs or overwritten."""

    def __init__(self, project_root: Path, run_id: str) -> None:
        self.root = project_root / "cache" / "runs" / run_id
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(stage: str, identities: dict[str, str]) -> str:
        if stage not in {"inference", "judge", "output"}:
            raise ValueError("run cache stage must be inference, judge, or output")
        required = {"case", "model", "skill", "prompt"}
        if not required.issubset(identities):
            raise ValueError("run cache identity needs case/model/skill/prompt digests")
        body = json.dumps(
            {"stage": stage, **identities}, sort_keys=True, separators=(",", ":")
        ).encode()
        return sha256(body).hexdigest()

    def put(self, stage: str, key: str, payload: Any) -> Path:
        directory = self.root / stage
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{key}.json"
        body = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        if path.exists():
            if path.read_text(encoding="utf-8") != body:
                raise ValueError("run cache entries are immutable")
            return path
        path.write_text(body, encoding="utf-8")
        return path

    def get(self, stage: str, key: str) -> Any | None:
        if stage not in {"inference", "judge", "output"}:
            raise ValueError("run cache stage must be inference, judge, or output")
        path = self.root / stage / f"{key}.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
