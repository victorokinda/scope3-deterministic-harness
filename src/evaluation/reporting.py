"""Deterministic, source-free reports generated from saved run artifacts only."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

TEMPLATE_VERSION = "0.2.0"


def _read_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return payload


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _versioned_write(path: Path, text: str) -> Path:
    """Preserve edited outputs by adding a deterministic numbered sibling."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path
    if path.read_text(encoding="utf-8") == text:
        return path
    version = 2
    while True:
        candidate = path.with_name(f"{path.stem}.v{version}{path.suffix}")
        if not candidate.exists():
            candidate.write_text(text, encoding="utf-8")
            return candidate
        if candidate.read_text(encoding="utf-8") == text:
            return candidate
        version += 1


def _evidence_link(run_id: str, artifact: str, fragment: str | None = None) -> str:
    target = f"{artifact}#{fragment}" if fragment else artifact
    return f"`{run_id}` · `{target}`"


def _authorization_state(manifest: dict[str, Any]) -> str:
    authorization = manifest.get("external_processing")
    return str(authorization.get("enabled", "NA")) if isinstance(authorization, dict) else "NA"


def _metric_lines(run_id: str, metrics: dict[str, Any]) -> list[str]:
    lines = []
    items = metrics.get("metrics", [])
    if isinstance(items, dict):
        items = [
            {"name": key, **(value if isinstance(value, dict) else {"value": value})}
            for key, value in sorted(items.items())
        ]
    if not items:
        return [
            "- Metrics: **NOT RUN** — no saved metric records. "
            f"Evidence: {_evidence_link(run_id, 'metrics.json')}."
        ]
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "unnamed metric"))
        status = str(item.get("status", "not_run")).upper()
        value = item.get("value")
        rendered = (
            "NA"
            if status == "NA"
            else "NOT RUN"
            if status == "NOT_RUN"
            else ("NA" if value is None else str(value))
        )
        numerator = item.get("numerator", "NA")
        denominator = item.get("denominator", "NA")
        samples = item.get("sample_count", "NA")
        evidence_class = item.get("evidence_class", "unknown")
        lines.append(
            f"- **{name}:** {rendered} (status `{status}`, n={samples}, "
            f"numerator/denominator={numerator}/{denominator}, evidence `{evidence_class}`). "
            f"Evidence: {_evidence_link(run_id, 'metrics.json', name)}."
        )
    return lines


def render_run_report(run_dir: Path) -> dict[str, str]:
    manifest_path = run_dir / "run_manifest.json"
    manifest = _read_object(manifest_path)
    run_id = str(manifest.get("run_id", manifest.get("runId", run_dir.name)))
    status = str(manifest.get("status", manifest.get("state", "unknown"))).upper()
    evidence = str(manifest.get("evidence_class", "unknown"))
    if evidence in {"synthetic", "synthetic_only"}:
        evidence = "synthetic_only (KIE-only for synthetic-ledger pairing)"
    metrics_path = run_dir / "metrics.json"
    metrics = _read_object(metrics_path) if metrics_path.is_file() else {}
    profile = manifest.get("tier_profile", {})
    if not isinstance(profile, dict):
        profile = {}
    lineage = manifest.get("lineage", {})
    if not isinstance(lineage, dict):
        lineage = {}
    failures = manifest.get("errors", manifest.get("failures", []))
    failed_count = len(failures) if isinstance(failures, list) else 0
    stages_text = json.dumps(manifest.get("stages", "NOT RUN"), sort_keys=True, default=str)
    calculation_text = json.dumps(
        manifest.get("deterministic_results", "NOT RUN"), sort_keys=True, default=str
    )
    lineage_text = json.dumps(lineage or "NOT RUN", sort_keys=True, default=str)
    common = [
        f"Run ID: `{run_id}`",
        f"Run status: `{status}`",
        f"Evidence class: `{evidence}`",
        f"Split: `{manifest.get('split', 'NA')}`",
        f"Tier: `{manifest.get('tier_id', 'NA')}`; provider/model: "
        f"`{profile.get('provider', 'NA')}` / `{profile.get('model_id', 'NA')}`",
        f"External processing authorized: `{_authorization_state(manifest)}`",
        f"Failures: `{failed_count}`; exclusions: `{manifest.get('exclusions', 'NA')}`",
        f"Retry attempt: `{manifest.get('retry_attempt', 0)}`; "
        f"parent: `{manifest.get('retry_of', 'NA')}`",
        f"Claim scope: `{manifest.get('claim_scope', 'NA')}`",
        "Source rights/access metadata: "
        + json.dumps(manifest.get("source_rights", "NA"), sort_keys=True, default=str)
        + "; eligibility is not redistribution permission.",
    ]
    manifest_evidence = f"Evidence: {_evidence_link(run_id, 'run_manifest.json')}."
    method = "\n".join(
        [
            "# Method",
            "",
            *[f"- {line} {manifest_evidence}" for line in common],
            "- Input, ledger, annotation, split, parser, skill, prompt, rubric, calculator, "
            "schema bundle, and analysis-plan hashes where available: "
            + json.dumps(
                {
                    key: manifest.get(key, "NA")
                    for key in (
                        "input_manifest_sha256",
                        "ledger_sha256",
                        "annotation_hashes",
                        "split_manifest_sha256",
                        "parser_hashes",
                        "skill_hashes",
                        "prompt_sha256",
                        "rubric_source_sha256",
                        "calculator_source_sha256",
                        "schema_bundle_sha256",
                        "analysis_plan_sha256",
                    )
                },
                sort_keys=True,
                default=str,
            ),
            f"  Evidence: {_evidence_link(run_id, 'run_manifest.json')}.",
            "- Annotation limitation: "
            + str(manifest.get("annotation_limitation", "NA — no saved annotation metadata.")),
            "- Runtime and controls: "
            + json.dumps(manifest.get("runtime", "NA"), sort_keys=True, default=str)
            + "; cost: NA unless token counts and dated price metadata were saved.",
            "- Raw source bytes and restricted ledger row values are excluded from this report.",
            "",
        ]
    )
    results = "\n".join(
        [
            "# Results",
            "",
            *[f"- {line} {manifest_evidence}" for line in common],
            "",
            "## Metrics",
            "",
            *_metric_lines(run_id, metrics),
            "",
            "## Breakdowns",
            "",
            "- Saved by-field, document-class, document-type, and run breakdowns: "
            + json.dumps(metrics.get("breakdowns", "NOT RUN"), sort_keys=True, default=str)
            + f". Evidence: {_evidence_link(run_id, 'metrics.json', 'breakdowns')}.",
            "",
            "## Stage and calculation status",
            "",
            f"- Stages: `{stages_text}`. "
            f"Evidence: {_evidence_link(run_id, 'run_manifest.json', 'stages')}.",
            f"- Stage-state events; per-stage duration is `NA` when not measured: "
            f"{_evidence_link(run_id, 'stage_events.jsonl')}.",
            f"- Calculation/replay: `{calculation_text}`. "
            f"Evidence: {_evidence_link(run_id, 'calculations.json')}.",
            f"- Lineage: `{lineage_text}`. "
            f"Evidence: {_evidence_link(run_id, 'run_manifest.json', 'lineage')}.",
            "",
        ]
    )
    discussion = "\n".join(
        [
            "# Discussion",
            "",
            "No interpretation is made beyond the saved run evidence. Missing measurements "
            "remain `NA` or `NOT RUN`.",
            "",
            f"- Evidence class and limitation: `{evidence}`. "
            f"Evidence: {_evidence_link(run_id, 'run_manifest.json')}.",
            "- Model mutability, costs, annotation agreement, sample size, and replay limits: "
            + str(manifest.get("limitations", "NA — not recorded in this run.")),
            "- These artifacts do not establish population representativeness, causality, "
            "regulatory compliance, or professional assurance.",
            "",
        ]
    )
    return {
        "report.md": (
            "# Evaluation report\n\n"
            "Source bytes and restricted ledger rows are excluded by default.\n\n" + results
        ),
        "capstone/method.md": method,
        "capstone/results.md": results,
        "capstone/discussion.md": discussion,
    }


def generate_run_reports(run_dir: Path) -> dict[str, Path]:
    outputs = render_run_report(run_dir)
    return {name: _versioned_write(run_dir / name, text) for name, text in outputs.items()}


def verify_run_artifacts(run_dir: Path) -> dict[str, Any]:
    manifest_path = run_dir / "run_manifest.json"
    manifest = _read_object(manifest_path)
    source_inputs = manifest.get("source_inputs", [])
    checks = []
    for item in source_inputs if isinstance(source_inputs, list) else []:
        if not isinstance(item, dict):
            continue
        relative = str(item.get("reference", ""))
        digest = str(item.get("sha256", ""))
        path = (run_dir.parent.parent / relative).resolve()
        exists = path.is_file()
        actual = _hash_file(path) if exists else None
        checks.append(
            {
                "reference": relative,
                "expected_sha256": digest,
                "actual_sha256": actual,
                "status": "verified"
                if exists and actual == digest
                else "unavailable"
                if not exists
                else "mismatch",
            }
        )
    artifact_checks = []
    artifact_hashes = manifest.get("artifact_hashes", {})
    if isinstance(artifact_hashes, dict):
        for name, expected in sorted(artifact_hashes.items()):
            path = run_dir / str(name)
            exists = path.is_file()
            actual = _hash_file(path) if exists else None
            artifact_checks.append(
                {
                    "reference": str(name),
                    "expected_sha256": str(expected),
                    "actual_sha256": actual,
                    "status": "verified"
                    if exists and actual == expected
                    else "unavailable"
                    if not exists
                    else "mismatch",
                }
            )
    cache_checks = []
    cache_hashes = manifest.get("cache_hashes", {})
    if isinstance(cache_hashes, dict):
        project_root = run_dir.parent.parent
        for reference, expected in sorted(cache_hashes.items()):
            path = (project_root / str(reference)).resolve()
            exists = path.is_file()
            actual = _hash_file(path) if exists else None
            cache_checks.append(
                {
                    "reference": str(reference),
                    "expected_sha256": str(expected),
                    "actual_sha256": actual,
                    "status": "verified"
                    if exists and actual == expected
                    else "unavailable"
                    if not exists
                    else "mismatch",
                }
            )
    manifest_without_hash = dict(manifest)
    declared_manifest_hash = manifest_without_hash.pop("manifest_sha256", None)
    actual_manifest_hash = hashlib.sha256(
        json.dumps(
            manifest_without_hash,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    manifest_integrity = (
        "verified" if declared_manifest_hash == actual_manifest_hash else "mismatch"
    )
    return {
        "run_id": manifest.get("run_id", run_dir.name),
        "run_status": manifest.get("status", manifest.get("state", "unknown")),
        "source_replay": "not_applicable"
        if not checks
        else "verified"
        if all(c["status"] == "verified" for c in checks)
        else "unavailable",
        "source_checks": checks,
        "artifact_integrity": "verified"
        if artifact_checks and all(c["status"] == "verified" for c in artifact_checks)
        else "unavailable"
        if any(c["status"] == "unavailable" for c in artifact_checks)
        else "mismatch"
        if artifact_checks
        else "not_applicable",
        "artifact_checks": artifact_checks,
        "cache_integrity": "verified"
        if cache_checks and all(item["status"] == "verified" for item in cache_checks)
        else "unavailable"
        if any(item["status"] == "unavailable" for item in cache_checks)
        else "mismatch"
        if cache_checks
        else "not_applicable",
        "cache_checks": cache_checks,
        "manifest_sha256": _hash_file(manifest_path),
        "declared_manifest_sha256": declared_manifest_hash,
        "computed_manifest_sha256": actual_manifest_hash,
        "manifest_integrity": manifest_integrity,
    }


def generate_comparison(
    comparison_dir: Path, run_dirs: list[Path], *, iteration: bool = False
) -> dict[str, Path]:
    if len(run_dirs) < 2:
        raise ValueError("comparison requires at least two saved runs")
    children = []
    paired_metrics: dict[str, Any] = {}
    case_score_maps: dict[str, dict[tuple[str, str], int]] = {}
    case_sets: dict[str, set[str]] = {}
    expected_case_sets: dict[str, set[str]] = {}
    compatibility_keys = [
        "split",
        "mode",
        "ablation",
        "input_manifest_sha256",
        "complexity_taxonomy_version",
        "complexity_classes",
    ]
    compatibility_keys += ["tier_id"] if iteration else ["skill_hashes"]
    compatibility_values: dict[str, set[str]] = {key: set() for key in compatibility_keys}
    for run_dir in run_dirs:
        manifest_path = run_dir / "run_manifest.json"
        manifest = _read_object(manifest_path)
        run_id = str(manifest.get("run_id", run_dir.name))
        for key in compatibility_values:
            compatibility_values[key].add(
                json.dumps(manifest.get(key, "NA"), sort_keys=True, default=str)
            )
        metrics_path = run_dir / "metrics.json"
        metrics = _read_object(metrics_path) if metrics_path.is_file() else {"status": "not_run"}
        paired_metrics[run_id] = metrics
        case_score_maps[run_id] = {
            (str(row["case_id"]), str(row["field"])): int(row["exact_match"])
            for row in metrics.get("case_scores", [])
            if isinstance(row, dict)
            and "case_id" in row
            and "field" in row
            and row.get("exact_match") in {0, 1}
        }
        prediction_path = run_dir / "predictions.jsonl"
        case_sets[run_id] = set()
        expected_case_sets[run_id] = {str(item) for item in manifest.get("case_ids", [])}
        if prediction_path.is_file():
            for line in prediction_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    prediction = json.loads(line)
                    if prediction.get("case_id") is not None:
                        case_sets[run_id].add(str(prediction["case_id"]))
        children.append(
            {
                "run_id": run_id,
                "manifest_sha256": _hash_file(manifest_path),
                "status": manifest.get("status", manifest.get("state", "unknown")),
                "tier_id": manifest.get("tier_id", "NA"),
                "evidence_class": manifest.get("evidence_class", "unknown"),
                "split": manifest.get("split", "NA"),
                "mode": manifest.get("mode", "NA"),
                "ablation": manifest.get("ablation", "NA"),
                "input_manifest_sha256": manifest.get("input_manifest_sha256", "NA"),
                "input_case_count": manifest.get("input_case_count", 0),
                "case_ids": sorted(expected_case_sets[run_id]),
                "skill_hashes": manifest.get("skill_hashes", []),
                "prompt_sha256": manifest.get("prompt_sha256", "NA"),
                "parser_configuration_sha256": manifest.get("parser_configuration_sha256", "NA"),
                "metrics_reference": str((run_dir / "metrics.json").name)
                if (run_dir / "metrics.json").exists()
                else None,
            }
        )
    incompatible_dimensions = [
        key for key, values in compatibility_values.items() if len(values) > 1
    ]
    compatible = not incompatible_dimensions
    baseline_id = str(children[0]["run_id"])
    paired_deltas = []
    missing_cases = {}
    for child in children[1:]:
        run_id = str(child["run_id"])
        common_cases = case_sets[baseline_id] & case_sets[run_id]
        missing_cases[run_id] = {
            "baseline_missing": sorted(case_sets[run_id] - case_sets[baseline_id]),
            "comparison_missing": sorted(case_sets[baseline_id] - case_sets[run_id]),
            "baseline_missing_from_peer": sorted(case_sets[run_id] - case_sets[baseline_id]),
            "comparison_missing_from_baseline": sorted(case_sets[baseline_id] - case_sets[run_id]),
            "missing_predictions": sorted(expected_case_sets[run_id] - case_sets[run_id]),
            "baseline_missing_predictions": sorted(
                expected_case_sets[baseline_id] - case_sets[baseline_id]
            ),
            "expected_case_count": len(expected_case_sets[run_id]),
            "observed_case_count": len(case_sets[run_id]),
        }
        left, right = case_score_maps[baseline_id], case_score_maps[run_id]
        common_scores = {key for key in left.keys() & right.keys() if key[0] in common_cases}
        fields = sorted({field for _, field in common_scores})
        for field in fields:
            keys = sorted(key for key in common_scores if key[1] == field)
            left_sum = sum(left[key] for key in keys)
            right_sum = sum(right[key] for key in keys)
            count = len(keys)
            paired_deltas.append(
                {
                    "baseline_run_id": baseline_id,
                    "comparison_run_id": run_id,
                    "field": field,
                    "case_count": count,
                    "baseline_exact_numerator": left_sum,
                    "comparison_exact_numerator": right_sum,
                    "denominator": count,
                    "exact_match_delta": (
                        str(Decimal(right_sum - left_sum) / Decimal(count)) if count else None
                    ),
                    "case_ids": sorted({case_id for case_id, _ in keys}),
                }
            )
    failed_runs = [child["run_id"] for child in children if child["status"] != "complete"]
    missing_any = any(
        values["baseline_missing_from_peer"]
        or values["comparison_missing_from_baseline"]
        or values["missing_predictions"]
        or values["baseline_missing_predictions"]
        for values in missing_cases.values()
    ) or any(expected_case_sets[run_id] - case_sets[run_id] for run_id in case_sets)
    paired_status = "compatible" if compatible else "not_paired"
    paired_metrics_status = (
        "not_paired"
        if not compatible
        else "partial"
        if failed_runs or missing_any
        else "available"
        if paired_deltas
        else "not_run"
    )
    comparison = {
        "comparison_id": comparison_dir.name,
        "created_from_saved_artifacts": True,
        "comparison_kind": "skill_iteration" if iteration else "run_comparison",
        "children": children,
        "paired_comparison_status": paired_status,
        "paired_metrics_status": paired_metrics_status,
        "paired_metrics_limitation": (
            "Case level exact-match differences only; no confidence intervals."
        ),
        "paired_deltas": paired_deltas,
        "missing_cases": missing_cases,
        "failed_runs": failed_runs,
        "incompatible_dimensions": incompatible_dimensions,
        "source_bytes_included": False,
    }
    comparison_dir.mkdir(parents=True, exist_ok=False)
    manifest_path = comparison_dir / "comparison_manifest.json"
    report_lines = [
        "# Evaluation comparison",
        "",
        f"Comparison ID: `{comparison['comparison_id']}`",
        "",
        "| Run ID | Tier | Status | Evidence | Manifest hash |",
        "|---|---|---|---|---|",
    ]
    for child in children:
        report_lines.append(
            f"| `{child['run_id']}` | `{child['tier_id']}` | `{child['status']}` | "
            f"`{child['evidence_class']}` | `{child['manifest_sha256']}` |"
        )
    report_lines += ["", "Run bundles are referenced by ID/hash; source bytes are excluded.", ""]
    report_lines.extend(
        [
            f"Plan compatibility: `{paired_status}`; paired metrics: `{paired_metrics_status}`; "
            "incompatible dimensions: "
            f"`{', '.join(incompatible_dimensions) if incompatible_dimensions else 'none'}`.",
            "",
            "| Baseline run | Comparison run | Field | Paired cases | Exact-match delta |",
            "|---|---|---|---:|---:|",
        ]
    )
    report_lines.extend(
        f"| `{item['baseline_run_id']}` | `{item['comparison_run_id']}` | "
        f"`{item['field']}` | {item['case_count']} | `{item['exact_match_delta']}` |"
        for item in paired_deltas
    )
    report_lines.extend(
        [
            "",
            f"Failed runs: `{', '.join(failed_runs) if failed_runs else 'none'}`. "
            f"Missing cases by run: `{json.dumps(missing_cases, sort_keys=True)}`.",
            "Pairwise estimates are unadjusted case-level exact-match differences; "
            "confidence intervals are not implemented.",
            "",
        ]
    )
    report_path = comparison_dir / "report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    paired_path = comparison_dir / "paired_metrics.json"
    paired_path.write_text(
        json.dumps(
            {
                "comparison_id": comparison_dir.name,
                "paired_comparison_status": paired_status,
                "paired_metrics_status": paired_metrics_status,
                "comparison_kind": comparison["comparison_kind"],
                "paired_metrics_limitation": comparison["paired_metrics_limitation"],
                "paired_deltas": paired_deltas,
                "missing_cases": missing_cases,
                "failed_runs": failed_runs,
                "incompatible_dimensions": incompatible_dimensions,
                "runs": paired_metrics,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    comparison["artifact_hashes"] = {
        report_path.name: _hash_file(report_path),
        paired_path.name: _hash_file(paired_path),
    }
    comparison["comparison_sha256"] = hashlib.sha256(
        json.dumps(comparison, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    manifest_path.write_text(
        json.dumps(comparison, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return {"manifest": manifest_path, "metrics": paired_path, "report": report_path}
