"""Dataset loading with strict split and synthetic evidence labeling."""

import json
from pathlib import Path
from typing import Any


def load_dataset(split: str, root: Path = Path("tests/fixtures/manifests")) -> dict[str, Any]:
    if split != "synthetic":
        raise ValueError("no reviewed development/validation/held_out_test corpus is registered")
    cases = []
    for path in sorted(root.glob("*.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        cases.append(
            {
                "case_id": manifest.get("caseId", path.stem),
                "source": str(path),
                "synthetic": True,
                "state": manifest.get("state"),
            }
        )
    if not cases:
        raise ValueError("synthetic fixture dataset is empty")
    return {"split": "synthetic", "evidence_class": "synthetic_only", "cases": cases}
