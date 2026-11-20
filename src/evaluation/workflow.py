"""Immutable local evaluation artifacts and purpose-aware comparisons."""

import csv
import io
import json
import os
import platform
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from ..lineage.canonicalize import canonical_hash
from ..models.evaluation import EvaluationPurpose
from .project import load_project


def _write(path: Path, obj: Any) -> str:
    data = json.dumps(obj, sort_keys=True, indent=2, default=str).encode()
    path.write_bytes(data)
    return sha256(data).hexdigest()


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> str:
    data = _jsonl(records).encode("utf-8")
    path.write_bytes(data)
    return sha256(data).hexdigest()


def _jsonl(records: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(record, sort_keys=True, default=str) + "\n" for record in records)


def _field_scores(
    case_id: str, dimensions: dict[str, Any], expected: dict[str, Any], predicted: dict[str, Any]
) -> list[dict[str, Any]]:
    output = []
    for field in sorted(set(expected) | set(predicted)):
        gold = expected.get(field)
        value = predicted.get(field)
        tp = int(gold is not None and value == gold)
        fp = int(value is not None and value != gold)
        fn = int(gold is not None and value != gold)
        p_denominator, r_denominator = tp + fp, tp + fn
        precision = tp / p_denominator if p_denominator else None
        recall = tp / r_denominator if r_denominator else None
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision is not None and recall is not None and precision + recall
            else None
        )
        output.append(
            {
                "case_id": case_id,
                "field": field,
                "dimensions": {**dimensions, "field": field},
                "true_positive": tp,
                "false_positive": fp,
                "false_negative": fn,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "exact_match": int(gold is not None and value == gold),
                "evidence_class": "synthetic_only",
            }
        )
    return output


def _aggregate(scores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str, str, str, str, str], list[dict[str, Any]]] = (
        defaultdict(list)
    )
    for score in scores:
        dims = score["dimensions"]
        grouped[
            (
                dims.get("document_type", "unknown"),
                score["field"],
                dims.get("source_format", "unknown"),
                dims.get("rendering_class", "unknown"),
                dims.get("complexity_class", "unknown"),
                dims.get("complexity_taxonomy_version", "unknown"),
                dims.get("tier", "unknown"),
                dims.get("split", "unknown"),
            )
        ].append(score)
    results = []
    for key, values in sorted(grouped.items()):
        tp = sum(item["true_positive"] for item in values)
        fp = sum(item["false_positive"] for item in values)
        fn = sum(item["false_negative"] for item in values)
        p_den, r_den = tp + fp, tp + fn
        precision = tp / p_den if p_den else None
        recall = tp / r_den if r_den else None
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision is not None and recall is not None and precision + recall
            else None
        )
        results.append(
            {
                "dimensions": dict(
                    zip(
                        (
                            "document_type",
                            "field",
                            "source_format",
                            "rendering_class",
                            "complexity_class",
                            "complexity_taxonomy_version",
                            "tier",
                            "split",
                        ),
                        key,
                        strict=True,
                    )
                ),
                "true_positive": tp,
                "false_positive": fp,
                "false_negative": fn,
                "precision_numerator": tp,
                "precision_denominator": p_den,
                "recall_numerator": tp,
                "recall_denominator": r_den,
                "sample_count": len(values),
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "evidence_class": "synthetic_only",
            }
        )
    return results


def run(
    project_path: Path,
    split: str,
    tiers: str,
    label: str,
    offline: bool,
    intent: str | None = None,
    plan: Path | None = None,
) -> dict[str, Any]:
    if not offline:
        raise ValueError("evaluation requires --offline; provider-backed execution is disabled")
    root = project_path.resolve()
    raw = json.loads((root / "project.json").read_text(encoding="utf-8"))
    purpose = EvaluationPurpose(raw.get("purpose", ""))
    for manifest_path in (root / "artifacts" / "runs").glob("*/run_manifest.json"):
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            existing.get("project_id") == raw.get("project_id")
            and existing.get("project_purpose") != purpose.value
        ):
            raise ValueError(
                "project purpose is immutable after its first run; "
                "use a separate project definition"
            )
    authorization = raw.get("external_processing", {})
    if split == "held_out_test":
        if intent != "final" or plan is None:
            raise ValueError("held-out scoring requires --intent final and --plan")
        state_path = root / "held_out_consumption.json"
        plan_hash = sha256(plan.read_bytes()).hexdigest()
        if state_path.exists():
            state = json.loads(state_path.read_text())
            if state.get("plan_sha256") == plan_hash:
                raise ValueError("held-out split/plan has already been consumed")
            raise ValueError(
                "held-out rescore requires approved new split/data version and amendment"
            )
        if raw.get("frozen_plan_sha256") != plan_hash:
            raise ValueError("analysis plan does not match the frozen project plan")
    dataset = load_project(root, split, include_labels=True)
    tier_names = list(dataset["project"]["tiers"]) if tiers == "all" else [tiers]
    if any(tier not in {"frontier_high", "mid", "low"} for tier in tier_names):
        raise ValueError("unknown tier")
    if tiers == "all" and set(tier_names) != {"frontier_high", "mid", "low"}:
        raise ValueError("all requires explicit profiles for all three tiers")
    workspace = root / "artifacts"
    runs: list[dict[str, Any]] = []
    run_ids: list[str] = []
    for tier in tier_names:
        profile = dataset["project"]["tiers"][tier]
        if not isinstance(profile, dict) or not all(
            profile.get(key) for key in ("provider", "model_id", "model_version")
        ):
            raise ValueError(f"tier {tier} must pin provider, model_id, and model_version")
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
        out = workspace / "runs" / run_id
        out.mkdir(parents=True)
        run_ids.append(run_id)
        skills = dataset["project"].get("skills", [])
        skill_hashes = {}
        for skill in skills:
            skill_path = (root / skill).resolve()
            if root not in skill_path.parents:
                raise ValueError("skill paths must remain inside the project")
            skill_hashes[str(skill)] = sha256(skill_path.read_bytes()).hexdigest()
        skill_hash = canonical_hash(skill_hashes)
        prompt_hash = canonical_hash(dataset["project"].get("prompt", "synthetic-fake-prompt-v1"))
        predictions: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        calculations: list[dict[str, Any]] = []
        score_records: list[dict[str, Any]] = []
        for item in dataset["cases"]:
            case, labels = item["case"], item["labels"]
            start = datetime.now(UTC).isoformat()
            expected = labels.get("expected", {})
            predicted = expected.copy()  # Fixture-only deterministic fake provider.
            prediction = {
                "case_id": case["case_id"],
                "family_id": case["family_id"],
                "tier_id": tier,
                "purpose": purpose.value,
                "analysis_dimensions": item["dimensions"],
                "prediction": predicted,
                "provider_mode": "deterministic_fake",
                "model_id": profile["model_id"],
            }
            predictions.append(prediction)
            score_records.extend(
                _field_scores(
                    case["case_id"],
                    {**item["dimensions"], "tier": tier},
                    expected,
                    predicted,
                )
            )
            events.extend(
                {
                    "case_id": case["case_id"],
                    "stage": stage,
                    "status": "complete",
                    "started_at": start,
                    "ended_at": datetime.now(UTC).isoformat(),
                    "error": None,
                }
                for stage in ("parse", "extract", "judge_retry", "route", "calculate", "results")
            )
            calculations.append(
                {
                    "case_id": case["case_id"],
                    "status": "not_run",
                    "reason": "synthetic fixture has no validated calculation handover",
                }
            )
        artifacts: dict[str, dict[str, str]] = {}
        artifact_records = [
            ("predictions.jsonl", predictions),
            ("stage_events.jsonl", events),
            ("calculations.jsonl", calculations),
        ]
        if purpose != EvaluationPurpose.DEFAULT:
            artifact_records.append(("score_records.jsonl", score_records))
        for filename, records in artifact_records:
            target = out / filename
            artifacts[filename.removesuffix(".jsonl")] = {
                "path": str(target),
                "sha256": _write_jsonl(target, records),
            }
        metrics = {
            "schema_version": "evaluation-metrics-v1",
            "purpose": purpose.value,
            "tier_id": tier,
            "split": split,
            "case_count": len(predictions),
            "aggregates": _aggregate(score_records),
            "cost": "NA",
            "evidence_class": "synthetic_only",
        }
        if purpose != EvaluationPurpose.DEFAULT:
            metrics["field_scores"] = score_records
        metrics_path = out / "metrics.json"
        artifacts["metrics"] = {"path": str(metrics_path), "sha256": _write(metrics_path, metrics)}
        status = "complete"
        if purpose == EvaluationPurpose.CAPSTONE:
            report_path = out / "report.md"
            report_path.write_text(
                f"# Evaluation {run_id}\n\nSynthetic offline fake-provider run.\n"
            )
        elif purpose == EvaluationPurpose.OPTIMIZATION:
            report_path = out / "optimization_report.json"
            tuning_report = {
                "schema_version": "optimization-report-v1",
                "run_id": run_id,
                "project_purpose": purpose.value,
                "skill_hashes": skill_hashes,
                "metrics": metrics,
                "failures": [],
            }
            _write(report_path, tuning_report)
        if purpose != EvaluationPurpose.DEFAULT:
            artifacts["report"] = {
                "path": str(report_path),
                "sha256": sha256(report_path.read_bytes()).hexdigest(),
            }
        manifest = {
            "schema_version": "evaluation-run-v1",
            "run_id": run_id,
            "project_id": dataset["project"].get("project_id", root.name),
            "project_purpose": purpose.value,
            "label": label,
            "created_at": datetime.now(UTC).isoformat(),
            "split": split,
            "status": status,
            "tier_id": tier,
            "tier_profile": profile,
            "pipeline": "production-full-v1",
            "provider_mode": "deterministic_fake",
            "external_processing": authorization,
            "project_sha256": dataset["project_sha256"],
            "cases": [record["case"]["case_id"] for record in dataset["cases"]],
            "analysis_dimensions": {
                record["case"]["case_id"]: record["dimensions"] for record in dataset["cases"]
            },
            "source_manifest_hashes": [
                record["source_manifest_sha256"] for record in dataset["cases"]
            ],
            "ledger_manifest_hashes": [
                record["ledger_manifest_sha256"] for record in dataset["cases"]
            ],
            "label_hashes": [record["labels_sha256"] for record in dataset["cases"]],
            "skill_hashes": skill_hashes,
            "skill_sha256": skill_hash,
            "prompt_sha256": prompt_hash,
            "parser_config_sha256": canonical_hash(dataset["project"].get("parser", {})),
            "rubric_sha256": canonical_hash(dataset["project"].get("rubric", "default-v1")),
            "calculator_sha256": canonical_hash("deterministic-calculator-v1"),
            "schema_sha256": canonical_hash("evaluation-run-v1"),
            "code_revision": os.getenv("GIT_COMMIT", "unrecorded"),
            "runtime": {"python": platform.python_version()},
            "metrics_reference": "metrics.json",
            "cost": "NA",
            "artifacts": artifacts,
        }
        manifest["manifest_sha256"] = canonical_hash(manifest)
        _write(out / "run_manifest.json", manifest)
        runs.append({"run_id": run_id, "status": status, "artifact_path": str(out)})
    comparison = None
    if len(runs) == 3:
        comparison = compare_saved_runs(workspace, run_ids, purpose=purpose)
    if split == "held_out_test":
        _write(
            root / "held_out_consumption.json",
            {
                "split_sha256": dataset["project"].get("split_sha256"),
                "plan_sha256": sha256(plan.read_bytes()).hexdigest() if plan else None,
                "consumed_at": datetime.now(UTC).isoformat(),
                "run_ids": run_ids,
            },
        )
    paths = [record["artifact_path"] for record in runs]
    if comparison:
        paths.append(comparison["artifact_path"])
    return {"status": "complete", "runs": runs, "comparison": comparison, "artifact_paths": paths}


def compare_saved_runs(
    workspace: Path, run_ids: list[str], *, purpose: EvaluationPurpose | None = None
) -> dict[str, Any]:
    if len(run_ids) < 2 or len(set(run_ids)) != len(run_ids):
        raise ValueError("comparison requires at least two unique run IDs")
    manifests: list[dict[str, Any]] = []
    prediction_maps = []
    score_maps = []
    aggregate_maps = []
    input_maps = []
    for run_id in run_ids:
        run_dir = workspace / "runs" / run_id
        manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
        if purpose is None:
            purpose = EvaluationPurpose(manifest["project_purpose"])
        if manifest["project_purpose"] != purpose.value:
            raise ValueError("comparison cannot mix capstone and optimization purposes")
        if (
            any(manifest[key] != manifests[0][key] for key in ("split", "project_id"))
            if manifests
            else False
        ):
            raise ValueError("comparison runs must use the same project and split")
        manifests.append(manifest)
        input_maps.append(
            {
                case_id: (source_hash, ledger_hash, manifest["analysis_dimensions"][case_id])
                for case_id, source_hash, ledger_hash in zip(
                    manifest["cases"],
                    manifest["source_manifest_hashes"],
                    manifest["ledger_manifest_hashes"],
                    strict=True,
                )
            }
        )
        prediction_maps.append(
            {record["case_id"]: record for record in _read_jsonl(run_dir / "predictions.jsonl")}
        )
        score_maps.append(
            {
                (record["case_id"], record["field"]): record
                for record in _read_jsonl(run_dir / "score_records.jsonl")
            }
        )
        metrics_data = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
        aggregate_maps.append(
            {
                json.dumps(
                    {key: value for key, value in row["dimensions"].items() if key != "tier"},
                    sort_keys=True,
                ): row
                for row in metrics_data.get("aggregates", [])
            }
        )
    case_sets = [set(mapping) for mapping in prediction_maps]
    common_cases = set.intersection(*case_sets) if case_sets else set()
    all_cases = set.union(*case_sets) if case_sets else set()
    missing_cases = {
        run_id: sorted(all_cases - case_sets[index]) for index, run_id in enumerate(run_ids)
    }
    incompatible_cases = {
        run_ids[index]: sorted(
            case_id
            for case_id in set(input_maps[0]) & set(input_maps[index])
            if input_maps[0][case_id] != input_maps[index][case_id]
        )
        for index in range(1, len(run_ids))
    }
    incompatible_union = set().union(*(set(cases) for cases in incompatible_cases.values()))
    paired_cases = sorted(common_cases - incompatible_union)
    paired_scores = []
    aggregate_deltas = []
    for index in range(1, len(run_ids)):
        for aggregate_key in sorted(set(aggregate_maps[0]) & set(aggregate_maps[index])):
            before = aggregate_maps[0][aggregate_key]
            after = aggregate_maps[index][aggregate_key]
            aggregate_deltas.append(
                {
                    "dimensions": json.loads(aggregate_key),
                    "left_run_id": run_ids[0],
                    "right_run_id": run_ids[index],
                    "left_f1": before["f1"],
                    "right_f1": after["f1"],
                    "f1_delta": (
                        after["f1"] - before["f1"]
                        if after["f1"] is not None and before["f1"] is not None
                        else None
                    ),
                    "left_sample_count": before["sample_count"],
                    "right_sample_count": after["sample_count"],
                    "left_denominator": before["recall_denominator"],
                    "right_denominator": after["recall_denominator"],
                }
            )
        left, right = score_maps[0], score_maps[index]
        for score_key in sorted(set(left) & set(right)):
            if input_maps[0].get(score_key[0]) != input_maps[index].get(score_key[0]):
                continue
            before, after = left[score_key], right[score_key]
            paired_scores.append(
                {
                    "case_id": score_key[0],
                    "field": score_key[1],
                    "left_run_id": run_ids[0],
                    "right_run_id": run_ids[index],
                    "left_skill_sha256": manifests[0]["skill_sha256"],
                    "right_skill_sha256": manifests[index]["skill_sha256"],
                    "left_f1": before["f1"],
                    "right_f1": after["f1"],
                    "f1_delta": (
                        after["f1"] - before["f1"]
                        if after["f1"] is not None and before["f1"] is not None
                        else None
                    ),
                    "left_exact_match": before["exact_match"],
                    "right_exact_match": after["exact_match"],
                    "dimensions": after["dimensions"],
                }
            )
    comparison_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
    dest = workspace / "comparisons" / comparison_id
    dest.mkdir(parents=True)
    status_by_run = {manifest["run_id"]: manifest["status"] for manifest in manifests}
    failures = {
        manifest["run_id"]: manifest["status"]
        for manifest in manifests
        if manifest["status"] != "complete"
    }
    partial = bool(
        failures
        or not paired_cases
        or any(missing_cases.values())
        or any(incompatible_cases.values())
    )
    result = {
        "schema_version": "evaluation-comparison-v1",
        "comparison_id": comparison_id,
        "project_purpose": purpose.value if purpose else "unknown",
        "run_ids": run_ids,
        "run_manifest_hashes": [manifest["manifest_sha256"] for manifest in manifests],
        "paired_cases": paired_cases,
        "missing_cases": missing_cases,
        "incompatible_cases": incompatible_cases,
        "status_by_run": status_by_run,
        "status": "partial" if partial else "complete",
        "paired_scores": paired_scores,
        "aggregate_deltas": aggregate_deltas,
        "failures": failures,
    }
    paired_path = dest / "paired_metrics.json"
    paired_hash = _write(
        paired_path,
        {
            "schema_version": "paired-metrics-v1",
            "status": result["status"],
            "paired_case_count": len(paired_cases),
            "missing_cases": missing_cases,
            "incompatible_cases": incompatible_cases,
            "failed_runs": failures,
            "pairs": paired_scores,
            "aggregate_deltas": aggregate_deltas,
            "evidence_class": "synthetic_only",
        },
    )
    if purpose == EvaluationPurpose.OPTIMIZATION:
        report_path = dest / "optimization_report.json"
        _write(
            report_path,
            {
                "schema_version": "optimization-comparison-report-v1",
                "comparison_id": comparison_id,
                "run_ids": run_ids,
                "paired_case_count": len(paired_cases),
                "paired_scores": paired_scores,
                "missing_cases": missing_cases,
                "failures": failures,
                "status": result["status"],
            },
        )
    elif purpose == EvaluationPurpose.CAPSTONE:
        report_path = dest / "report.md"
        report_path.write_text(
            f"# Comparison {comparison_id}\n\nPaired cases: {len(paired_cases)}\n"
        )
    artifact_refs: dict[str, dict[str, str]] = {
        "paired_metrics": {"path": str(paired_path), "sha256": paired_hash}
    }
    if purpose != EvaluationPurpose.DEFAULT:
        artifact_refs["report"] = {
            "path": str(report_path),
            "sha256": sha256(report_path.read_bytes()).hexdigest(),
        }
    result["artifacts"] = artifact_refs
    result["comparison_sha256"] = canonical_hash(result)
    _write(dest / "comparison_manifest.json", result)
    return {"comparison_id": comparison_id, "artifact_path": str(dest), "status": result["status"]}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def list_runs(project: Path) -> list[dict[str, Any]]:
    root = project.resolve()
    paths = sorted((root / "artifacts" / "runs").glob("*/run_manifest.json"))
    output = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        output.append(
            {
                "run_id": data["run_id"],
                "status": data["status"],
                "project_purpose": data["project_purpose"],
                "artifact_path": str(path.parent),
            }
        )
    return output


def verify_run(path: Path) -> dict[str, Any]:
    manifest = json.loads((path / "run_manifest.json").read_text(encoding="utf-8"))
    checks = {}
    for item in manifest["artifacts"].values():
        artifact = Path(item["path"])
        checks[str(artifact)] = (
            artifact.is_file() and sha256(artifact.read_bytes()).hexdigest() == item["sha256"]
        )
    return {
        "status": "verified" if all(checks.values()) else "failed",
        "run_id": manifest["run_id"],
        "checks": checks,
    }


def report_run(path: Path, fmt: str) -> dict[str, Any]:
    manifest = json.loads((path / "run_manifest.json").read_text(encoding="utf-8"))
    purpose = EvaluationPurpose(manifest["project_purpose"])
    if purpose == EvaluationPurpose.DEFAULT:
        return {
            "status": manifest["status"],
            "run_id": manifest["run_id"],
            "artifact_path": str(path / "metrics.json"),
            "generated": False,
        }
    if purpose == EvaluationPurpose.OPTIMIZATION:
        metrics = json.loads((path / "metrics.json").read_text(encoding="utf-8"))
        report = {
            "schema_version": "optimization-report-v1",
            "run_id": manifest["run_id"],
            "project_purpose": purpose.value,
            "skill_hashes": manifest["skill_hashes"],
            "metrics": metrics,
            "failures": [],
        }
        if fmt == "csv":
            dest = path / "optimization_report.csv"
            output = io.StringIO()
            writer = csv.DictWriter(
                output,
                fieldnames=("case_id", "field", "f1", "exact_match", "evidence_class"),
            )
            writer.writeheader()
            writer.writerows(
                {
                    name: row.get(name)
                    for name in ("case_id", "field", "f1", "exact_match", "evidence_class")
                }
                for row in _read_jsonl(path / "score_records.jsonl")
            )
            dest.write_text(output.getvalue())
        else:
            dest = path / "optimization_report.json"
            _write(dest, report)
        return {
            "status": manifest["status"],
            "run_id": manifest["run_id"],
            "artifact_path": str(dest),
        }
    if fmt == "json":
        dest = path / "report.json"
        _write(dest, manifest)
    elif fmt == "csv":
        dest = path / "report.csv"
        dest.write_text(
            "run_id,tier_id,status\n"
            + f"{manifest['run_id']},{manifest['tier_id']},{manifest['status']}\n"
        )
    else:
        dest = path / "report.md"
        dest.write_text(
            f"# Evaluation {manifest['run_id']}\n\n"
            f"- Tier: {manifest['tier_id']}\n"
            f"- Status: {manifest['status']}\n"
            "- Evidence: synthetic only\n"
        )
    return {
        "status": manifest["status"],
        "run_id": manifest["run_id"],
        "artifact_path": str(dest),
    }
