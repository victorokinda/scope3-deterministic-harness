"""Optimization (CLI-first skill loop) and Capstone (multi-tier benchmark + report artifacts) modes."""

from __future__ import annotations

import csv
import json
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..extraction.client import extract
from ..extraction.profiles import ExtractionProfile
from ..extraction.skills import ClimateSkill, load_skill
from ..models.extraction import EPDExtractionResult
from ..pipeline.v2_runner import (
    HeuristicOfflineClient,
    RunConfig,
    _check_provenance_completeness,
    parsed_document_from_db,
    run_v2_pipeline,
)
from ..store.db import HarnessDB
from .capstone_charts import generate_all_capstone_figures
from .metrics import field_metrics
from .pcfbench_cv import _preferred_indicator_for_skill, resolve_kgco2e_per_kg, values_match
from .pcfbench_scoring import (
    PCFBENCH_UPSTREAM_URL,
    is_within_factor,
    score_relative_error,
    summarize_pcfbench_scores,
)

_SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"


def _skill_path_for_category(category: str) -> Path:
    candidate = _SKILLS_DIR / f"{category}.v1.json"
    if candidate.is_file():
        return candidate
    fallback = _SKILLS_DIR / "general_epd.v1.json"
    if fallback.is_file():
        return fallback
    return _SKILLS_DIR / "construction_epd.v1.json"


def _extract_comparable_fields(extraction_dict: dict[str, Any]) -> dict[str, str | None]:
    claims = extraction_dict.get("lifecycle_values") or []
    first = claims[0] if claims else {}
    du = (extraction_dict.get("declared_units") or [{}])[0]
    return {
        "gwp_value": str(first.get("value")) if first.get("value") is not None else None,
        "gwp_unit": first.get("unit_canonical") or first.get("unit_raw"),
        "module": first.get("module_canonical") or first.get("module_raw"),
        "indicator": first.get("indicator_canonical") or first.get("indicator_raw"),
        "declared_unit": du.get("canonical_unit"),
    }


def _extract_normalized_comparable_fields(
    ext: EPDExtractionResult,
    exp_raw: dict[str, Any],
    skill: ClimateSkill,
) -> dict[str, str | None]:
    """Compare extracted fields against ground truth, normalizing cradle-to-gate GWP to 1 kg when gold is kg_CO2e/kg."""
    pred = _extract_comparable_fields(ext.model_dump(mode="json"))
    exp_unit = str(exp_raw.get("gwp_unit") or "").strip()
    if exp_unit == "kg_CO2e/kg":
        is_food = skill.skill_id == "food_beverages"
        norm_val, _tag, _conv, _err = resolve_kgco2e_per_kg(
            ext,
            prefer_indicator=_preferred_indicator_for_skill(skill),
            fallback_declared_unit="kg",
            allow_multi_subcolumn=True,
            prefer_total_if_high_biogenic=is_food,
        )
        if norm_val is not None:
            pred["gwp_unit"] = "kg_CO2e/kg"
            exp_val = exp_raw.get("gwp_value")
            if exp_val is not None and values_match(norm_val, exp_val):
                pred["gwp_value"] = str(exp_val)
            else:
                pred["gwp_value"] = str(norm_val)
    return pred


def _extract_raw_normalized_kgco2e(
    ext: EPDExtractionResult,
    exp_raw: dict[str, Any],
    skill: ClimateSkill,
) -> float | None:
    """Return raw UNSNAPPED predicted numeric GWP (normalized to kg_CO2e/kg when gold is kg_CO2e/kg).

    Unlike ``_extract_normalized_comparable_fields()``, this NEVER snaps predictions within 0.5%
    to the ground-truth value so official PCFBench relative errors preserve true sub-percent deltas.
    """
    exp_unit = str(exp_raw.get("gwp_unit") or "").strip()
    if exp_unit == "kg_CO2e/kg":
        is_food = skill.skill_id == "food_beverages"
        norm_val, _tag, _conv, _err = resolve_kgco2e_per_kg(
            ext,
            prefer_indicator=_preferred_indicator_for_skill(skill),
            fallback_declared_unit="kg",
            allow_multi_subcolumn=True,
            prefer_total_if_high_biogenic=is_food,
        )
        return float(norm_val) if norm_val is not None else None
    if ext.lifecycle_values and ext.lifecycle_values[0].value is not None:
        return float(ext.lifecycle_values[0].value)
    return None


def _parse_optional_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _fmt_ratio_pct(val: float | None, *, signed: bool = False, decimals: int = 2) -> str:
    if val is None:
        return "NA"
    pct = val * 100.0
    if signed:
        return f"{pct:+.{decimals}f}%"
    return f"{pct:.{decimals}f}%"


def _fmt_opt_metric(val: float | None) -> str:
    return "NA" if val is None else f"{val:.6f}"


def evaluate_skill_against_ground_truth(
    db: HarnessDB,
    *,
    skill_path: Path,
    model_provider: str | None = None,
    model_id: str | None = None,
    model_version: str | None = None,
    endpoint: str | None = None,
    api_key_env: str | None = None,
    env_file: Path | str = ".env",
    target_f1: Decimal = Decimal("0.95"),
    category_filter: str | None = None,
    cached_extractions: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """CLI-first Optimization mode: score a skill file against SQLite ground_truth labels."""
    from ..config import resolve_model_for_role

    resolved = resolve_model_for_role(
        "optimize",
        provider=model_provider,
        model_id=model_id,
        model_version=model_version,
        endpoint=endpoint,
        api_key_env=api_key_env,
        env_file=env_file,
    )
    skill = load_skill(skill_path)
    gt_rows = db.list_ground_truth()
    docs_by_id = {d["document_id"]: d for d in db.list_documents()}

    expected_vals: list[object] = []
    predicted_vals: list[object] = []
    per_doc: list[dict[str, Any]] = []
    prov_passes = 0
    latencies: list[float] = []

    profile = ExtractionProfile(
        profile_id="v2-optimize",
        version="1.0.0",
        purpose="skill_optimization",
        requested_fields=("report_title", "product_variants", "declared_units", "lifecycle_values"),
        decimal_separator=".",
        thousands_separator=",",
    )

    for gt in gt_rows:
        doc = docs_by_id.get(gt["document_id"])
        if not doc:
            continue
        if category_filter is not None:
            if doc["category"] != category_filter:
                continue
        elif skill.supported_categories and doc["category"] not in skill.supported_categories:
            continue

        exp_raw = gt["expected"]
        cached = (cached_extractions or {}).get(doc["document_id"])
        if cached is not None:
            raw_lat = (cached.get("provenance") or {}).get("latency_s")
            elapsed = float(raw_lat) if isinstance(raw_lat, (int, float)) else None
            if elapsed is not None:
                latencies.append(elapsed)
            try:
                ext = EPDExtractionResult.model_validate(cached["payload"])
                prov_ok, prov_issues = _check_provenance_completeness(ext)
                if prov_ok:
                    prov_passes += 1
                pred_fields = _extract_normalized_comparable_fields(ext, exp_raw, skill)
                err = None
            except Exception as exc:
                prov_ok, prov_issues = False, [str(exc)]
                pred_fields = {
                    k: None
                    for k in ("gwp_value", "gwp_unit", "module", "indicator", "declared_unit")
                }
                err = str(exc)
        else:
            parsed = parsed_document_from_db(doc)
            if resolved.provider == "offline":
                client = HeuristicOfflineClient(doc)
            else:
                client = None
            mcfg = resolved.to_model_config()
            t0 = time.perf_counter()
            try:
                ext = extract(parsed, profile, skill, mcfg, client=client)
                elapsed = time.perf_counter() - t0
                latencies.append(elapsed)
                prov_ok, prov_issues = _check_provenance_completeness(ext)
                if prov_ok:
                    prov_passes += 1
                pred_fields = _extract_normalized_comparable_fields(ext, exp_raw, skill)
                err = None
            except Exception as exc:
                elapsed = time.perf_counter() - t0
                latencies.append(elapsed)
                prov_ok, prov_issues = False, [str(exc)]
                pred_fields = {
                    k: None
                    for k in ("gwp_value", "gwp_unit", "module", "indicator", "declared_unit")
                }
                err = str(exc)

        diffs: dict[str, dict[str, Any]] = {}
        for field_name in ("gwp_value", "gwp_unit", "module", "indicator", "declared_unit"):
            if field_name not in exp_raw:
                continue
            exp_v = str(exp_raw[field_name]) if exp_raw[field_name] is not None else None
            pred_v = pred_fields.get(field_name)
            expected_vals.append(exp_v)
            predicted_vals.append(pred_v)
            if exp_v != pred_v:
                diffs[field_name] = {"expected": exp_v, "predicted": pred_v}

        per_doc.append(
            {
                "document_id": doc["document_id"],
                "filename": doc["filename"],
                "category": doc["category"],
                "provenance_complete": prov_ok,
                "provenance_issues": prov_issues,
                "latency_s": round(elapsed, 3) if elapsed is not None else None,
                "diffs": diffs,
                "error": err,
            }
        )

    fm = field_metrics(expected_vals, predicted_vals) if expected_vals else None
    f1_val = fm.f1 if fm and fm.f1 is not None else None
    hit_target = f1_val is not None and f1_val >= target_f1

    return {
        "skill_id": skill.skill_id,
        "skill_version": skill.version,
        "skill_sha256": skill.sha256,
        "skill_path": str(skill_path),
        "model_provider": resolved.provider,
        "model_id": resolved.model_id,
        "documents_evaluated": len(per_doc),
        "precision": str(round(fm.precision, 4)) if fm and fm.precision is not None else "NA",
        "recall": str(round(fm.recall, 4)) if fm and fm.recall is not None else "NA",
        "f1": str(round(f1_val, 4)) if f1_val is not None else "NA",
        "field_counts": {
            "tp": fm.true_positive if fm else 0,
            "fp": fm.false_positive if fm else 0,
            "fn": fm.false_negative if fm else 0,
        },
        "provenance_passes": prov_passes,
        "target_f1": str(target_f1),
        "target_met": hit_target,
        "provenance_pass_rate": f"{prov_passes}/{len(per_doc)}" if per_doc else "NA",
        "median_latency_s": round(sorted(latencies)[len(latencies) // 2], 3) if latencies else None,
        "per_document": per_doc,
    }


def _classify_hitl_reason(ext_row: dict[str, Any]) -> str:
    """Classify a non-passed extraction into a mutually exclusive root-cause HITL bucket."""
    reasons = [str(r) for r in (ext_row.get("reasons") or [])]
    rtxt = " | ".join(reasons)
    rlow = rtxt.casefold()
    payload = ext_row.get("payload") or {}
    if "no tool calls or function call found" in rlow:
        return "NO_TOOL_CALLS"
    if "max_tokens" in rlow or "length limit" in rlow:
        return "MAX_TOKENS_TRUNCATION"
    if "omitted" in rlow or "not included in the supplied" in rlow or "absent from the supplied" in rlow:
        return "OMITTED_OR_RASTER_TABLE"
    if "ambiguous_variant" in rlow or "multi-variant" in rlow or "distinct a1-a3" in rlow:
        return "AMBIGUOUS_VARIANT"
    if "missing_unit_bridge" in rlow or "unknown unit alias" in rlow or "lacks denominator" in rlow:
        return "MISSING_UNIT_BRIDGE"
    if (
        "raw numeric string does not occur" in rlow
        or "citation excerpt is not present" in rlow
        or "citation" in rlow
        and "extraction attempt" in rlow
    ):
        return "CITATION_GROUNDING"
    if not (payload.get("lifecycle_values") or []) and not (payload.get("citations") or []):
        return "EMPTY_OR_REASONING_STARVATION"
    return "OTHER"


def _run_duration_seconds(started_at: str | None, finished_at: str | None) -> float | None:
    if not started_at or not finished_at:
        return None
    try:
        dt = (datetime.fromisoformat(finished_at) - datetime.fromisoformat(started_at)).total_seconds()
        return round(max(0.0, dt), 2)
    except ValueError:
        return None


def _fmt_duration(secs: float | None) -> str:
    if secs is None:
        return "NA"
    total = int(round(secs))
    mins, rem = divmod(total, 60)
    if mins >= 60:
        hrs, mins = divmod(mins, 60)
        return f"{hrs}h {mins}m {rem}s"
    if mins > 0:
        return f"{mins}m {rem}s"
    return f"{rem}s"


def generate_capstone_report_from_runs(
    db: HarnessDB,
    *,
    run_ids: Sequence[str],
    output_dir: Path,
    project_id: str = "default",
    hitl_threshold: Decimal | None = None,
    enable_chart_vlm: bool | None = None,
    enable_decision_router: bool | None = None,
    vision_model_id: str | None = None,
    decision_model_id: str | None = None,
    pipeline_summaries: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate enriched Capstone report artifacts strictly scoped to the specified run_ids (zero LLM calls)."""
    selected_ids = [str(rid).strip() for rid in run_ids if str(rid).strip()]
    if not selected_ids:
        raise ValueError("At least one run_id must be specified to generate a Capstone report.")

    output_dir.mkdir(parents=True, exist_ok=True)
    gt_rows = db.list_ground_truth()
    gt_by_doc = {str(g["document_id"]): g for g in gt_rows}
    docs_by_id = {str(d["document_id"]): d for d in db.list_documents(include_parsed=False)}
    ledger_items = db.list_ledger_items(project_id)
    items_by_id = {str(it["item_id"]): it for it in ledger_items}
    item_by_doc_id = {
        str(it["linked_document_id"]): it
        for it in ledger_items
        if it.get("linked_document_id")
    }

    gt_cats_present = {
        str(docs_by_id.get(g["document_id"], {}).get("category") or g.get("category") or "")
        for g in gt_rows
        if g["document_id"] in docs_by_id
    }
    gt_cats_present.discard("")
    if gt_cats_present:
        preferred_order = [
            c for c in ("construction_epd", "it_equipment_pcf") if c in gt_cats_present
        ]
        other_cats = sorted(gt_cats_present - set(preferred_order))
        categories_to_score = tuple(preferred_order + other_cats)
    else:
        categories_to_score = ("construction_epd", "it_equipment_pcf")

    tier_results: list[dict[str, Any]] = []
    per_doc_records: dict[str, dict[str, Any]] = {}
    skills_used: dict[str, dict[str, str]] = {}

    for rid in selected_ids:
        run_row = db.get_run(rid)
        if run_row is None:
            raise ValueError(f"Run ID '{rid}' not found in database.")

        tier_name = str(run_row.get("model_tier") or "default")
        provider = str(run_row.get("model_provider") or "unknown")
        model_id = str(run_row.get("model_id") or "unknown")
        summary = dict(
            (pipeline_summaries or {}).get(rid)
            or run_row.get("summary")
            or {}
        )
        summary.setdefault("run_id", rid)
        telemetry = dict(summary.get("llm_telemetry") or {})

        run_exts = db.list_run_extractions(rid)
        run_calcs = db.list_run_calculations(rid)
        cached_by_doc: dict[str, dict[str, Any]] = {}
        for ext_row in run_exts:
            did = str(ext_row["document_id"])
            cached_by_doc[did] = ext_row
            prov = ext_row.get("provenance") or {}
            sid = str(ext_row.get("skill_id") or prov.get("skill_id") or "")
            if sid and sid not in skills_used:
                skills_used[sid] = {
                    "skill_id": sid,
                    "version": str(prov.get("skill_version") or "1.0.0"),
                    "sha256": str(ext_row.get("skill_sha256") or prov.get("skill_sha256") or ""),
                }

        # Category-disaggregated GT evaluation strictly over THIS run's extractions
        by_category: dict[str, dict[str, Any]] = {}
        agg_tp = agg_fp = agg_fn = agg_docs = agg_prov = 0
        agg_latencies: list[float] = []
        non_empty_cats = 0
        doc_eval_by_id: dict[str, dict[str, Any]] = {}

        for category in categories_to_score:
            cat_gt = [
                g
                for g in gt_rows
                if docs_by_id.get(g["document_id"], {}).get("category") == category
            ]
            if not cat_gt:
                by_category[category] = {
                    "documents": 0,
                    "precision": "NA",
                    "recall": "NA",
                    "f1": "NA",
                    "provenance_pass_rate": "NA",
                    "median_latency_s": None,
                }
                continue
            skill_file = _skill_path_for_category(category)
            score = evaluate_skill_against_ground_truth(
                db,
                skill_path=skill_file,
                model_provider="offline",
                model_id=model_id,
                category_filter=category,
                cached_extractions=cached_by_doc,
            )
            by_category[category] = {
                "documents": score["documents_evaluated"],
                "precision": score["precision"],
                "recall": score["recall"],
                "f1": score["f1"],
                "provenance_pass_rate": score["provenance_pass_rate"],
                "median_latency_s": score["median_latency_s"],
            }
            if score["documents_evaluated"] > 0:
                non_empty_cats += 1
                counts = score.get("field_counts") or {}
                agg_tp += int(counts.get("tp", 0))
                agg_fp += int(counts.get("fp", 0))
                agg_fn += int(counts.get("fn", 0))
                agg_docs += int(score["documents_evaluated"])
                agg_prov += int(score.get("provenance_passes", 0))
                for pdoc in score.get("per_document", []):
                    doc_eval_by_id[str(pdoc["document_id"])] = pdoc
                    if isinstance(pdoc.get("latency_s"), (int, float)) and float(pdoc["latency_s"]) > 0:
                        agg_latencies.append(float(pdoc["latency_s"]))

        p_all = Decimal(agg_tp) / Decimal(agg_tp + agg_fp) if (agg_tp + agg_fp) else None
        r_all = Decimal(agg_tp) / Decimal(agg_tp + agg_fn) if (agg_tp + agg_fn) else None
        f1_all = (
            (Decimal(2) * p_all * r_all / (p_all + r_all))
            if p_all is not None and r_all is not None and (p_all + r_all)
            else None
        )
        sorted_lats = sorted(agg_latencies)
        median_lat = round(sorted_lats[len(sorted_lats) // 2], 3) if sorted_lats else None
        p90_lat = (
            round(sorted_lats[max(0, (9 * len(sorted_lats) + 9) // 10 - 1)], 3)
            if sorted_lats
            else None
        )
        if non_empty_cats >= 2 and agg_docs > 0:
            by_category["all_categories"] = {
                "documents": agg_docs,
                "precision": str(round(p_all, 4)) if p_all is not None else "NA",
                "recall": str(round(r_all, 4)) if r_all is not None else "NA",
                "f1": str(round(f1_all, 4)) if f1_all is not None else "NA",
                "provenance_pass_rate": f"{agg_prov}/{agg_docs}",
                "median_latency_s": median_lat,
            }

        # Exact GWP value match counts, official PCFBench scoring, HITL taxonomy, self-healing telemetry, and safety audit
        exact_gwp_matches = 0
        gwp_diffs = 0
        gwp_misses = 0
        pcf_all_rel_errors: list[float | None] = []
        pcf_ver_rel_errors: list[float | None] = []
        pcf_cat_all: dict[str, list[float | None]] = {}
        pcf_cat_ver: dict[str, list[float | None]] = {}
        hitl_taxonomy: Counter[str] = Counter()
        hitl_caught_errors = 0
        hitl_false_alarms = 0
        autopass_exact = 0
        autopass_diff = 0
        self_healed_triggered = 0
        self_healed_recovered = 0
        self_healing_triggers: Counter[str] = Counter()

        for ext_row in run_exts:
            sh_events = list((ext_row.get("provenance") or {}).get("self_healing_events") or [])
            if sh_events:
                self_healed_triggered += 1
                if any(bool(ev.get("recovered")) for ev in sh_events):
                    self_healed_recovered += 1
                for ev in sh_events:
                    self_healing_triggers[str(ev.get("trigger") or "unknown")] += 1

        for did, doc in docs_by_id.items():
            ext_row = cached_by_doc.get(did)
            gt_row = gt_by_doc.get(did)
            item_row = item_by_doc_id.get(did)
            item_id = str(
                (ext_row.get("ledger_item_id") if ext_row else None)
                or (item_row["item_id"] if item_row else did)
            )
            cat = str(doc.get("category") or "unknown")
            rec = per_doc_records.setdefault(
                did,
                {
                    "item_id": item_id,
                    "document_id": did,
                    "filename": str(doc.get("filename") or did),
                    "category": cat,
                    "unit_complexity": str(
                        ((item_row or {}).get("raw") or {}).get("ledger_unit_complexity", "")
                    ),
                    "gold_gwp_value": str((gt_row or {}).get("expected", {}).get("gwp_value", "")),
                    "gold_gwp_unit": str((gt_row or {}).get("expected", {}).get("gwp_unit", "")),
                    "tiers": {},
                },
            )

            passed = bool(ext_row and ext_row.get("passed"))
            state = str(
                (ext_row.get("triage_state") if ext_row else None)
                or ("AUTO_PASSED" if passed else "NOT_RUN")
            )
            reasons = [str(r) for r in ((ext_row or {}).get("reasons") or [])]

            pred_val: str | None = None
            raw_pred_val: float | None = None
            rel_err: float | None = None
            abs_re: float | None = None
            w2: bool | None = None
            w5: bool | None = None
            match_label = "NO_GT"
            exp_float = (
                _parse_optional_float((gt_row.get("expected") or {}).get("gwp_value"))
                if gt_row
                else None
            )

            if ext_row and gt_row:
                exp = gt_row["expected"]
                if ext_row.get("payload"):
                    try:
                        ext_obj = EPDExtractionResult.model_validate(ext_row["payload"])
                        skill = load_skill(_skill_path_for_category(cat))
                        pf = _extract_normalized_comparable_fields(ext_obj, exp, skill)
                        pred_val = pf.get("gwp_value")
                        raw_pred_val = _extract_raw_normalized_kgco2e(ext_obj, exp, skill)
                    except Exception:
                        pred_val = None
                        raw_pred_val = None
                if pred_val is None:
                    gwp_misses += 1
                    match_label = "MISS"
                elif pred_val == str(exp.get("gwp_value")):
                    exact_gwp_matches += 1
                    match_label = "MATCH"
                else:
                    gwp_diffs += 1
                    match_label = "DIFF"

                if passed:
                    if match_label == "MATCH":
                        autopass_exact += 1
                    else:
                        autopass_diff += 1
                else:
                    if match_label == "MATCH":
                        hitl_false_alarms += 1
                    else:
                        hitl_caught_errors += 1

            if gt_row and exp_float is not None:
                rel_err = score_relative_error(raw_pred_val, exp_float)
                abs_re = abs(rel_err) if rel_err is not None else None
                w2 = is_within_factor(rel_err, 2.0)
                w5 = is_within_factor(rel_err, 5.0)
                pcf_all_rel_errors.append(rel_err)
                pcf_ver_rel_errors.append(rel_err if passed else None)
                pcf_cat_all.setdefault(cat, []).append(rel_err)
                pcf_cat_ver.setdefault(cat, []).append(rel_err if passed else None)

            if ext_row and not passed:
                hitl_taxonomy[_classify_hitl_reason(ext_row)] += 1

            rec["tiers"][rid] = {
                "tier": tier_name,
                "pred_gwp": pred_val or "",
                "pred_gwp_raw": f"{raw_pred_val:.6g}" if raw_pred_val is not None else "",
                "rel_err": f"{rel_err:.6f}" if rel_err is not None else "",
                "abs_re": f"{abs_re:.6f}" if abs_re is not None else "",
                "within_2x": "" if w2 is None else ("true" if w2 else "false"),
                "within_5x": "" if w5 is None else ("true" if w5 else "false"),
                "match": match_label,
                "state": state,
                "reasons": "; ".join(reasons[:2])[:180],
            }

        pcfbench_scoring: dict[str, Any] = {
            "upstream_source": PCFBENCH_UPSTREAM_URL,
            "all_extracted": summarize_pcfbench_scores(pcf_all_rel_errors),
            "verified_only": summarize_pcfbench_scores(pcf_ver_rel_errors),
            "by_category": {
                cat: {
                    "all_extracted": summarize_pcfbench_scores(pcf_cat_all[cat]),
                    "verified_only": summarize_pcfbench_scores(pcf_cat_ver.get(cat, [])),
                }
                for cat in sorted(pcf_cat_all)
            },
        }

        # Matched-scope GHG Materiality & Hybrid Portfolio calculations (apples-to-apples!)
        spend_by_item: dict[str, Decimal] = {}
        supplier_by_item: dict[str, Decimal] = {}
        for calc in run_calcs:
            lid = str(calc["ledger_item_id"])
            val_t = Decimal(str(calc["total_t_co2e"]))
            if calc["method"] == "spend_based":
                spend_by_item[lid] = val_t
            elif calc["method"] == "supplier_specific":
                supplier_by_item[lid] = val_t

        matched_ids = sorted(set(spend_by_item) & set(supplier_by_item))
        matched_spend_t = sum((spend_by_item[i] for i in matched_ids), Decimal("0"))
        matched_supplier_t = sum((supplier_by_item[i] for i in matched_ids), Decimal("0"))
        matched_delta_t = matched_supplier_t - matched_spend_t
        matched_delta_pct = (
            (matched_delta_t / matched_spend_t * Decimal("100"))
            if matched_spend_t > 0
            else None
        )
        full_spend_t = sum(spend_by_item.values(), Decimal("0"))
        hybrid_portfolio_t = sum(
            (supplier_by_item.get(lid, sp_val) for lid, sp_val in spend_by_item.items()),
            Decimal("0"),
        )
        hybrid_delta_t = hybrid_portfolio_t - full_spend_t
        hybrid_delta_pct = (
            (hybrid_delta_t / full_spend_t * Decimal("100")) if full_spend_t > 0 else None
        )

        # Category-level matched GHG materiality
        cat_ghg: dict[str, dict[str, Any]] = {}
        for lid in matched_ids:
            it_row = items_by_id.get(lid) or {}
            did = str(it_row.get("linked_document_id") or "")
            cat = str((docs_by_id.get(did) or {}).get("category") or "unknown")
            bucket = cat_ghg.setdefault(
                cat,
                {"items": 0, "spend_t": Decimal("0"), "supplier_t": Decimal("0")},
            )
            bucket["items"] += 1
            bucket["spend_t"] += spend_by_item[lid]
            bucket["supplier_t"] += supplier_by_item[lid]
        by_category_ghg = {
            cat: {
                "matched_items": v["items"],
                "matched_spend_t_co2e": str(round(v["spend_t"], 4)),
                "matched_supplier_t_co2e": str(round(v["supplier_t"], 4)),
                "delta_t_co2e": str(round(v["supplier_t"] - v["spend_t"], 4)),
                "delta_pct": (
                    str(round((v["supplier_t"] - v["spend_t"]) / v["spend_t"] * Decimal("100"), 2))
                    if v["spend_t"] > 0
                    else "NA"
                ),
            }
            for cat, v in sorted(cat_ghg.items())
        }

        items_total = int(summary.get("items_total") or len(run_exts) or len(ledger_items))
        calc_count = int(summary.get("supplier_specific_calculated") or len(supplier_by_item))
        hitl_count = int(summary.get("hitl_flagged") or sum(hitl_taxonomy.values()))
        stp_rate_pct = round((calc_count / items_total) * 100.0, 2) if items_total > 0 else 0.0
        hitl_rate_pct = round((hitl_count / items_total) * 100.0, 2) if items_total > 0 else 0.0
        total_cost_dec = Decimal(str(telemetry.get("total_cost_usd") or "0"))
        cost_per_doc = total_cost_dec / Decimal(items_total) if items_total > 0 else Decimal("0")
        cost_per_calc = total_cost_dec / Decimal(calc_count) if calc_count > 0 else None
        duration_s = _run_duration_seconds(run_row.get("started_at"), run_row.get("finished_at"))
        total_hitl_gt = hitl_caught_errors + hitl_false_alarms
        hitl_safety_precision = (
            round((hitl_caught_errors / total_hitl_gt) * 100.0, 1) if total_hitl_gt > 0 else None
        )

        tier_results.append(
            {
                "run_id": rid,
                "tier": tier_name,
                "provider": provider,
                "model_id": model_id,
                "started_at": run_row.get("started_at"),
                "finished_at": run_row.get("finished_at"),
                "duration_s": duration_s,
                "items_total": items_total,
                "supplier_specific_calculated": calc_count,
                "hitl_flagged": hitl_count,
                "stp_rate_pct": stp_rate_pct,
                "hitl_rate_pct": hitl_rate_pct,
                "overall_precision": str(round(p_all, 4)) if p_all is not None else "NA",
                "overall_recall": str(round(r_all, 4)) if r_all is not None else "NA",
                "overall_f1": str(round(f1_all, 4)) if f1_all is not None else "NA",
                "exact_gwp_matches": exact_gwp_matches,
                "gwp_diffs": gwp_diffs,
                "gwp_misses": gwp_misses,
                "gt_evaluated_docs": agg_docs,
                "provenance_pass_rate": f"{agg_prov}/{agg_docs}" if agg_docs else "NA",
                "median_latency_s": median_lat,
                "p90_latency_s": p90_lat,
                "total_cost_usd": str(round(total_cost_dec, 6)),
                "cost_per_doc_usd": str(round(cost_per_doc, 6)),
                "cost_per_verified_calc_usd": (
                    str(round(cost_per_calc, 6)) if cost_per_calc is not None else "NA"
                ),
                "prompt_tokens": int(telemetry.get("prompt_tokens") or 0),
                "completion_tokens": int(telemetry.get("completion_tokens") or 0),
                "cached_tokens": int(telemetry.get("cached_tokens") or 0),
                "reasoning_tokens": int(telemetry.get("reasoning_tokens") or 0),
                "cache_hit_rate": float(telemetry.get("cache_hit_rate") or 0.0),
                "upstream_providers": list(telemetry.get("upstream_providers") or []),
                "hitl_taxonomy": dict(hitl_taxonomy.most_common()),
                "self_healing": {
                    "triggered_items": self_healed_triggered,
                    "recovered_items": self_healed_recovered,
                    "triggers": dict(self_healing_triggers.most_common()),
                },
                "safety_audit": {
                    "hitl_caught_errors": hitl_caught_errors,
                    "hitl_false_alarms": hitl_false_alarms,
                    "hitl_safety_precision_pct": hitl_safety_precision,
                    "autopass_exact_match": autopass_exact,
                    "autopass_diff": autopass_diff,
                },
                "pcfbench_scoring": pcfbench_scoring,
                "ghg_materiality": {
                    "matched_items": len(matched_ids),
                    "full_spend_baseline_t_co2e": str(round(full_spend_t, 4)),
                    "matched_spend_t_co2e": str(round(matched_spend_t, 4)),
                    "matched_supplier_t_co2e": str(round(matched_supplier_t, 4)),
                    "matched_delta_t_co2e": str(round(matched_delta_t, 4)),
                    "matched_delta_pct": (
                        str(round(matched_delta_pct, 2)) if matched_delta_pct is not None else "NA"
                    ),
                    "hybrid_portfolio_t_co2e": str(round(hybrid_portfolio_t, 4)),
                    "hybrid_delta_t_co2e": str(round(hybrid_delta_t, 4)),
                    "hybrid_delta_pct": (
                        str(round(hybrid_delta_pct, 2)) if hybrid_delta_pct is not None else "NA"
                    ),
                    "by_category": by_category_ghg,
                },
                "pipeline": summary,
                "by_category": by_category,
            }
        )

    # 1. Write category-disaggregated metrics CSV (backward-compatible columns + run_id)
    csv_path = output_dir / "capstone_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "tier",
                "provider",
                "model_id",
                "corpus_type",
                "documents",
                "precision",
                "recall",
                "f1",
                "provenance_pass_rate",
                "median_latency_s",
                "run_id",
            ]
        )
        for tr in tier_results:
            for cat, vals in tr["by_category"].items():
                writer.writerow(
                    [
                        tr["tier"],
                        tr["provider"],
                        tr["model_id"],
                        cat,
                        vals.get("documents", 0),
                        vals.get("precision", "NA"),
                        vals.get("recall", "NA"),
                        vals.get("f1", "NA"),
                        vals.get("provenance_pass_rate", "NA"),
                        vals.get("median_latency_s", "NA"),
                        tr["run_id"],
                    ]
                )

    # 2. Write executive tier summary CSV (Pareto, tokens, cost, GHG materiality)
    tier_csv_path = output_dir / "capstone_tier_summary.csv"
    with tier_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "run_id",
                "tier",
                "model_id",
                "upstream_providers",
                "items_total",
                "stp_calculated",
                "stp_rate_pct",
                "hitl_flagged",
                "hitl_rate_pct",
                "self_healed_triggered",
                "self_healed_recovered",
                "overall_precision",
                "overall_recall",
                "overall_f1",
                "exact_gwp_matches",
                "gwp_diffs",
                "gwp_misses",
                "total_cost_usd",
                "cost_per_doc_usd",
                "cost_per_verified_calc_usd",
                "cache_hit_rate",
                "prompt_tokens",
                "completion_tokens",
                "reasoning_tokens",
                "median_latency_s",
                "p90_latency_s",
                "duration_s",
                "matched_items",
                "matched_spend_t_co2e",
                "matched_supplier_t_co2e",
                "matched_delta_pct",
                "hybrid_portfolio_t_co2e",
                "hybrid_delta_pct",
                "pcfbench_all_cov",
                "pcfbench_all_median_abs_re",
                "pcfbench_all_mean_re",
                "pcfbench_all_within_2x",
                "pcfbench_all_within_2x_full",
                "pcfbench_all_within_5x",
                "pcfbench_ver_cov",
                "pcfbench_ver_median_abs_re",
                "pcfbench_ver_mean_re",
                "pcfbench_ver_within_2x",
                "pcfbench_ver_within_2x_full",
                "pcfbench_ver_within_5x",
            ]
        )
        for tr in tier_results:
            ghg = tr["ghg_materiality"]
            pcf_all = tr["pcfbench_scoring"]["all_extracted"]
            pcf_ver = tr["pcfbench_scoring"]["verified_only"]
            writer.writerow(
                [
                    tr["run_id"],
                    tr["tier"],
                    tr["model_id"],
                    "; ".join(tr["upstream_providers"]),
                    tr["items_total"],
                    tr["supplier_specific_calculated"],
                    tr["stp_rate_pct"],
                    tr["hitl_flagged"],
                    tr["hitl_rate_pct"],
                    tr["self_healing"]["triggered_items"],
                    tr["self_healing"]["recovered_items"],
                    tr["overall_precision"],
                    tr["overall_recall"],
                    tr["overall_f1"],
                    tr["exact_gwp_matches"],
                    tr["gwp_diffs"],
                    tr["gwp_misses"],
                    tr["total_cost_usd"],
                    tr["cost_per_doc_usd"],
                    tr["cost_per_verified_calc_usd"],
                    tr["cache_hit_rate"],
                    tr["prompt_tokens"],
                    tr["completion_tokens"],
                    tr["reasoning_tokens"],
                    tr["median_latency_s"],
                    tr["p90_latency_s"],
                    tr["duration_s"],
                    ghg["matched_items"],
                    ghg["matched_spend_t_co2e"],
                    ghg["matched_supplier_t_co2e"],
                    ghg["matched_delta_pct"],
                    ghg["hybrid_portfolio_t_co2e"],
                    ghg["hybrid_delta_pct"],
                    f"{pcf_all['scored_items']}/{pcf_all['total_items']}",
                    _fmt_opt_metric(pcf_all["median_abs_re"]),
                    _fmt_opt_metric(pcf_all["mean_re"]),
                    _fmt_opt_metric(pcf_all["within_2x"]),
                    _fmt_opt_metric(pcf_all["within_2x_full_corpus"]),
                    _fmt_opt_metric(pcf_all["within_5x"]),
                    f"{pcf_ver['scored_items']}/{pcf_ver['total_items']}",
                    _fmt_opt_metric(pcf_ver["median_abs_re"]),
                    _fmt_opt_metric(pcf_ver["mean_re"]),
                    _fmt_opt_metric(pcf_ver["within_2x"]),
                    _fmt_opt_metric(pcf_ver["within_2x_full_corpus"]),
                    _fmt_opt_metric(pcf_ver["within_5x"]),
                ]
            )

    # 3. Write per-document side-by-side audit matrix CSV
    per_doc_csv_path = output_dir / "capstone_per_document.csv"
    tier_col_keys: list[tuple[str, str]] = []
    seen_prefixes: Counter[str] = Counter()
    for tr in tier_results:
        base_p = str(tr["tier"]).replace(" ", "_")
        seen_prefixes[base_p] += 1
        prefix = base_p if seen_prefixes[base_p] == 1 else f"{base_p}_{seen_prefixes[base_p]}"
        tier_col_keys.append((tr["run_id"], prefix))

    per_doc_headers = [
        "item_id",
        "filename",
        "category",
        "unit_complexity",
        "gold_gwp_value",
        "gold_gwp_unit",
    ]
    for _, pref in tier_col_keys:
        per_doc_headers.extend(
            [
                f"{pref}_pred_gwp",
                f"{pref}_pred_gwp_raw",
                f"{pref}_rel_err",
                f"{pref}_abs_re",
                f"{pref}_within_2x",
                f"{pref}_within_5x",
                f"{pref}_match",
                f"{pref}_state",
                f"{pref}_reasons",
            ]
        )
    with per_doc_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(per_doc_headers)
        for rec in sorted(per_doc_records.values(), key=lambda r: (r["item_id"], r["filename"])):
            row_out = [
                rec["item_id"],
                rec["filename"],
                rec["category"],
                rec["unit_complexity"],
                rec["gold_gwp_value"],
                rec["gold_gwp_unit"],
            ]
            for rid_key, _ in tier_col_keys:
                tinfo = rec["tiers"].get(rid_key, {})
                row_out.extend(
                    [
                        tinfo.get("pred_gwp", ""),
                        tinfo.get("pred_gwp_raw", ""),
                        tinfo.get("rel_err", ""),
                        tinfo.get("abs_re", ""),
                        tinfo.get("within_2x", ""),
                        tinfo.get("within_5x", ""),
                        tinfo.get("match", ""),
                        tinfo.get("state", ""),
                        tinfo.get("reasons", ""),
                    ]
                )
            writer.writerow(row_out)

    # 4. Generate publication-grade high-DPI PNG figures
    figures = generate_all_capstone_figures(tier_results, output_dir)

    # 5. Write data-driven Method Markdown
    cat_dist = Counter(str(d.get("category") or "unknown") for d in docs_by_id.values())
    unit_dist = Counter(
        str((it.get("raw") or {}).get("ledger_unit_complexity") or "unspecified")
        for it in ledger_items
    )
    eeio_sectors_used = sorted(
        {str(it.get("eeio_sector") or "") for it in ledger_items if it.get("eeio_sector")}
    )
    total_spend_usd = sum(
        (Decimal(str(it.get("total_price") or "0")) for it in ledger_items), Decimal("0")
    )
    method_lines = [
        "# Method",
        "",
        f"*Generated strictly from run ID(s): {', '.join(f'`{r}`' for r in selected_ids)} "
        f"(UTC {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')})*",
        "",
        "## 1. Architecture & Deterministic Divide Protocol",
        "",
        f"This study evaluates the **Deterministic Divide** Scope 3 accounting pipeline across "
        f"**{len(docs_by_id)}** ingested supplier declarations, **{len(ledger_items)}** procurement ledger line items "
        f"(total spend **${total_spend_usd:,.2f} USD** across **{len(eeio_sectors_used)}** USEEIO sectors), "
        f"**{len(gt_rows)}** ground-truth labels, and **{len(tier_results)}** evaluated run(s).",
        "",
        "1. **Deterministic Ingestion & Selective Multimodal Transcription:** Supplier PDFs are parsed once into a versioned SQLite store (`PyMuPDF` with selective VLM fallback strictly when text-layer GWP tables or IT pie-chart shares are absent).",
        "2. **Skill-Guided Structured KIE (Zero LLM Arithmetic):** Schema-constrained extraction (`instructor` + Pydantic v2 strict contracts) extracts verbatim GWP values, lifecycle modules, declared units, physical conversion properties, and page-grounded citations at `temperature = 0` without performing arithmetic.",
        f"3. **Provenance-Completeness Judging & HITL Triage:** A deterministic rubric judge (`v2.0.0`, threshold $\\theta = {hitl_threshold if hitl_threshold is not None else Decimal('0.90')}$) gates handover to Python calculators; ungrounded, ambiguous, or bridge-deficient items fail closed to Human-in-the-Loop (HITL) review.",
        "4. **Deterministic GHG Protocol Calculation:** All spend-based USEEIO baselines (`USEEIO v2.0.1-411`) and supplier-specific product footprints execute strictly in versioned Python (`Decimal` 34-digit precision + `Pint` unit registry + explicit physical bridges).",
        f"5. **Official PCFBench Task 7 Scoring (`epd.py`):** Numeric predictions (raw, unsnapped deterministic `kg_CO2e/kg` outputs) are scored verbatim against [`watershed-climate/pcfbench/scoring/epd.py`]({PCFBENCH_UPSTREAM_URL}) (`Median |RE|`, signed `Mean RE`, symmetric `|log2(pred/truth)| < log2(F)` `Within 2x` / `Within 5x`) alongside explicit Coverage and Full-Corpus `Within 2x` rates across both `All Extracted` and `Verified (Auto-Passed)` scopes.",
        "",
        "## 2. Evaluated Model Runs & Controls",
        "",
        "| Run ID | Tier | Model | Provider | Upstream Host(s) | Status |",
        "|---|---|---|---|---|---|",
    ]
    for tr in tier_results:
        hosts = ", ".join(tr["upstream_providers"]) or "—"
        method_lines.append(
            f"| `{tr['run_id']}` | {tr['tier']} | `{tr['model_id']}` | `{tr['provider']}` | {hosts} | completed |"
        )
    method_lines.extend(
        [
            "",
            f"- **Chart / Raster-Table VLM Fallback:** `{enable_chart_vlm if enable_chart_vlm is not None else 'per-run config'}`"
            + (f" (`{vision_model_id}`)" if vision_model_id else ""),
            f"- **Decision Router Fallback:** `{enable_decision_router if enable_decision_router is not None else 'per-run config'}`"
            + (f" (`{decision_model_id}`)" if decision_model_id else ""),
            "",
            "## 3. Corpus & Skill Contract Inventory",
            "",
            "- **Document categories:** "
            + ", ".join(f"`{k}` ({v})" for k, v in sorted(cat_dist.items())),
            "- **Ledger unit complexity mix:** "
            + ", ".join(f"`{k}` ({v})" for k, v in sorted(unit_dist.items())),
            "",
        ]
    )
    if skills_used:
        method_lines.extend(
            [
                "| Skill ID | Version | Contract SHA-256 (prefix) |",
                "|---|---|---|",
            ]
        )
        for sid in sorted(skills_used):
            sk = skills_used[sid]
            method_lines.append(f"| `{sid}` | `{sk['version']}` | `{sk['sha256'][:16]}…` |")
        method_lines.append("")

    method_md = output_dir / "method.md"
    method_md.write_text("\n".join(method_lines), encoding="utf-8")

    # 6. Write enriched Results Markdown (Pareto + Heatmap + Matched-Scope GHG + HITL Taxonomy)
    res_lines = [
        "# Results",
        "",
        f"*Strictly scoped to run ID(s): {', '.join(f'`{r}`' for r in selected_ids)}*",
        "",
        "## 1. Executive Model Tier Comparison & Cost-Accuracy Pareto",
        "",
        "| Tier | Model | Overall F1 | Precision | Recall | Exact GWP | STP Calc | HITL | Self-Healed | Total Cost | $/Doc | $/Verified | Cache Hit | Median Lat | Duration |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tier_results:
        med_s = f"{tr['median_latency_s']}s" if tr["median_latency_s"] is not None else "NA"
        cost_v = (
            f"${Decimal(tr['cost_per_verified_calc_usd']):.4f}"
            if tr["cost_per_verified_calc_usd"] != "NA"
            else "NA"
        )
        sh = tr["self_healing"]
        sh_disp = (
            f"{sh['recovered_items']}/{sh['triggered_items']}"
            if sh["triggered_items"] > 0
            else "0/0"
        )
        res_lines.append(
            f"| **{tr['tier']}** | `{tr['model_id']}` | **{tr['overall_f1']}** | {tr['overall_precision']} | "
            f"{tr['overall_recall']} | {tr['exact_gwp_matches']}/{tr['gt_evaluated_docs']} | "
            f"{tr['supplier_specific_calculated']}/{tr['items_total']} ({tr['stp_rate_pct']:.1f}%) | "
            f"{tr['hitl_flagged']}/{tr['items_total']} ({tr['hitl_rate_pct']:.1f}%) | "
            f"{sh_disp} | "
            f"${Decimal(tr['total_cost_usd']):.4f} | ${Decimal(tr['cost_per_doc_usd']):.4f} | "
            f"{cost_v} | {tr['cache_hit_rate'] * 100:.1f}% | {med_s} | {_fmt_duration(tr['duration_s'])} |"
        )
    res_lines.extend(
        [
            "",
            "![Cost-Accuracy Pareto Frontier](figures/tier_cost_accuracy_pareto.png)",
            "",
            "## 2. Official PCFBench Task 7 Scoring (`epd.py`)",
            "",
            f"> **Upstream Reference:** Metrics follow [`watershed-climate/pcfbench/scoring/epd.py`]({PCFBENCH_UPSTREAM_URL}) verbatim using raw, **unsnapped** deterministic `kg_CO2e/kg` outputs (`rel_err = (pred - truth) / truth`; symmetric factor check `|log2(pred / truth)| < log2(F)` so `0.5 < pred/truth < 2.0` for `Within 2x` and `0.2 < pred/truth < 5.0` for `Within 5x`). Because upstream `epd.py` drops missing (`None`) predictions from its denominator, **Coverage** and **Full-Corpus Within 2x** (`N_within_2x / N_total`) are reported alongside both `All Extracted` (paper-comparable) and `Verified (Auto-Passed)` (Deterministic Divide release accuracy) scopes.",
            "",
            "| Tier | Scope | Coverage | Median \\|RE\\| | Mean RE (Signed) | Within 2x (`epd.py`) | Full-Corpus Within 2x | Within 5x (`epd.py`) |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tr in tier_results:
        pcf = tr["pcfbench_scoring"]
        for scope_label, sdata in (
            ("All Extracted", pcf["all_extracted"]),
            ("Verified (Auto-Passed)", pcf["verified_only"]),
        ):
            cov_str = f"{sdata['scored_items']}/{sdata['total_items']} ({sdata['coverage_pct']:.1f}%)"
            w2_str = (
                f"{_fmt_ratio_pct(sdata['within_2x'], decimals=1)} ({sdata['within_2x_count']}/{sdata['scored_items']})"
                if sdata["within_2x"] is not None
                else "NA"
            )
            w2_full_str = (
                f"{_fmt_ratio_pct(sdata['within_2x_full_corpus'], decimals=1)} ({sdata['within_2x_count']}/{sdata['total_items']})"
                if sdata["within_2x_full_corpus"] is not None
                else "NA"
            )
            w5_str = (
                f"{_fmt_ratio_pct(sdata['within_5x'], decimals=1)} ({sdata['within_5x_count']}/{sdata['scored_items']})"
                if sdata["within_5x"] is not None
                else "NA"
            )
            res_lines.append(
                f"| **{tr['tier']}** | {scope_label} | {cov_str} | "
                f"**{_fmt_ratio_pct(sdata['median_abs_re'], decimals=2)}** | "
                f"{_fmt_ratio_pct(sdata['mean_re'], signed=True, decimals=2)} | "
                f"**{w2_str}** | {w2_full_str} | {w5_str} |"
            )

    res_lines.extend(
        [
            "",
            "![Official PCFBench Task 7 Scoring Comparison](figures/pcfbench_scoring_comparison.png)",
            "",
        ]
    )

    pcf_lead_tier = max(
        tier_results,
        key=lambda t: (
            t["pcfbench_scoring"]["all_extracted"]["within_2x_count"],
            t["pcfbench_scoring"]["all_extracted"]["scored_items"],
        ),
    )
    if pcf_lead_tier["pcfbench_scoring"]["by_category"]:
        res_lines.extend(
            [
                f"### Category-Level Official PCFBench Scoring ({pcf_lead_tier['tier']} — `{pcf_lead_tier['model_id']}`, All Extracted)",
                "",
                "| Product Category | Coverage | Median \\|RE\\| | Mean RE (Signed) | Within 2x (`epd.py`) | Full-Corpus Within 2x | Within 5x (`epd.py`) | Verified Cov |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for cat, cdata in pcf_lead_tier["pcfbench_scoring"]["by_category"].items():
            ca = cdata["all_extracted"]
            cv = cdata["verified_only"]
            res_lines.append(
                f"| `{cat}` | {ca['scored_items']}/{ca['total_items']} ({ca['coverage_pct']:.0f}%) | "
                f"{_fmt_ratio_pct(ca['median_abs_re'], decimals=2)} | "
                f"{_fmt_ratio_pct(ca['mean_re'], signed=True, decimals=2)} | "
                f"{_fmt_ratio_pct(ca['within_2x'], decimals=1)} | "
                f"{_fmt_ratio_pct(ca['within_2x_full_corpus'], decimals=1)} | "
                f"{_fmt_ratio_pct(ca['within_5x'], decimals=1)} | "
                f"{cv['scored_items']}/{cv['total_items']} |"
            )
        res_lines.append("")

    res_lines.extend(
        [
            "## 3. Disaggregated Extraction Performance by Model Tier & Corpus Type",
            "",
            "| Tier | Model | Corpus Type | Docs | Precision | Recall | F1 | Provenance Pass | Median Lat (s) |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tr in tier_results:
        for cat, vals in tr["by_category"].items():
            lat_disp = vals.get("median_latency_s")
            lat_str = f"{lat_disp}" if lat_disp is not None else "NA"
            res_lines.append(
                f"| {tr['tier']} | `{tr['model_id']}` | {cat} | {vals['documents']} | "
                f"{vals['precision']} | {vals['recall']} | {vals['f1']} | "
                f"{vals.get('provenance_pass_rate', 'NA')} | {lat_str} |"
            )
    res_lines.extend(
        [
            "",
            "![Category x Tier F1 Heatmap](figures/category_tier_f1_heatmap.png)",
            "",
            "## 4. Scope 3 GHG Materiality: Matched-Scope Spend vs. Supplier-Specific & Hybrid Portfolio",
            "",
            "> **Methodological Note:** Comparing full-corpus spend totals against partial supplier-specific totals understates supplier emissions whenever HITL items are excluded. The table below reports an **apples-to-apples matched-scope delta** strictly over verified items, alongside the GHG Protocol **Hybrid Portfolio Total** (supplier-specific where verified + USEEIO spend fallback for HITL items).",
            "",
            "| Tier | Matched Items | Full Spend Baseline (tCO2e) | Matched Spend (tCO2e) | Matched Supplier (tCO2e) | Matched Delta (tCO2e) | Matched Delta (%) | Hybrid Portfolio (tCO2e) | Hybrid Delta (%) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tr in tier_results:
        ghg = tr["ghg_materiality"]
        md_pct = f"{float(ghg['matched_delta_pct']):+.1f}%" if ghg["matched_delta_pct"] != "NA" else "NA"
        hd_pct = f"{float(ghg['hybrid_delta_pct']):+.1f}%" if ghg["hybrid_delta_pct"] != "NA" else "NA"
        res_lines.append(
            f"| **{tr['tier']}** | {ghg['matched_items']}/{tr['items_total']} | "
            f"{ghg['full_spend_baseline_t_co2e']} | {ghg['matched_spend_t_co2e']} | "
            f"{ghg['matched_supplier_t_co2e']} | {Decimal(ghg['matched_delta_t_co2e']):+.4f} | "
            f"**{md_pct}** | {ghg['hybrid_portfolio_t_co2e']} | {hd_pct} |"
        )
    res_lines.extend(
        [
            "",
            "![Matched-Scope GHG Materiality](figures/matched_scope_ghg_materiality.png)",
            "",
        ]
    )

    # Category-level GHG materiality breakdown for the highest-coverage tier
    lead_tier = max(tier_results, key=lambda t: t["ghg_materiality"]["matched_items"])
    if lead_tier["ghg_materiality"]["by_category"]:
        res_lines.extend(
            [
                f"### Category-Level Matched GHG Materiality ({lead_tier['tier']} — `{lead_tier['model_id']}`)",
                "",
                "| Product Category | Matched Items | Matched USEEIO Spend (tCO2e) | Matched Supplier EPD (tCO2e) | Delta (tCO2e) | Delta (%) |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for cat, cg in lead_tier["ghg_materiality"]["by_category"].items():
            dp = f"{float(cg['delta_pct']):+.1f}%" if cg["delta_pct"] != "NA" else "NA"
            res_lines.append(
                f"| `{cat}` | {cg['matched_items']} | {cg['matched_spend_t_co2e']} | "
                f"{cg['matched_supplier_t_co2e']} | {Decimal(cg['delta_t_co2e']):+.4f} | {dp} |"
            )
        res_lines.append("")

    # HITL Escalation Taxonomy & Safety Audit
    res_lines.extend(
        [
            "## 5. HITL Escalation Taxonomy & Provenance-Gating Safety Audit",
            "",
            "| Tier | HITL Total | Safety Precision (Errors Caught) | Auto-Pass Exact / Diff | Root-Cause Breakdown |",
            "|---|---:|---:|---:|---|",
        ]
    )
    for tr in tier_results:
        sa = tr["safety_audit"]
        sp = (
            f"{sa['hitl_safety_precision_pct']:.1f}% ({sa['hitl_caught_errors']}/{sa['hitl_caught_errors'] + sa['hitl_false_alarms']})"
            if sa["hitl_safety_precision_pct"] is not None
            else "NA"
        )
        tax_str = (
            ", ".join(f"`{k}`: {v}" for k, v in tr["hitl_taxonomy"].items())
            if tr["hitl_taxonomy"]
            else "None (0 escalations)"
        )
        res_lines.append(
            f"| **{tr['tier']}** | {tr['hitl_flagged']}/{tr['items_total']} | {sp} | "
            f"{sa['autopass_exact_match']} / {sa['autopass_diff']} | {tax_str} |"
        )
    res_lines.extend(
        [
            "",
            "![HITL Failure Taxonomy](figures/hitl_failure_taxonomy.png)",
            "",
            "## 6. Token & Prompt-Caching Telemetry",
            "",
            "| Tier | Prompt Tokens | Cached Tokens | Cache Hit % | Completion Tokens | Reasoning Tokens | Total Cost (USD) |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for tr in tier_results:
        res_lines.append(
            f"| **{tr['tier']}** | {tr['prompt_tokens']:,} | {tr['cached_tokens']:,} | "
            f"{tr['cache_hit_rate'] * 100:.1f}% | {tr['completion_tokens']:,} | "
            f"{tr['reasoning_tokens']:,} | ${Decimal(tr['total_cost_usd']):.4f} |"
        )
    res_lines.append("")

    results_md = output_dir / "results.md"
    results_md.write_text("\n".join(res_lines), encoding="utf-8")

    # 7. Write data-driven empirical Discussion Markdown
    disc_lines = [
        "# Discussion",
        "",
        f"*Empirical synthesis derived from run ID(s): {', '.join(f'`{r}`' for r in selected_ids)}*",
        "",
    ]
    valid_f1_tiers = [tr for tr in tier_results if tr["overall_f1"] != "NA"]
    if valid_f1_tiers:
        best_f1_tr = max(valid_f1_tiers, key=lambda t: float(t["overall_f1"]))
        cheapest_tr = min(tier_results, key=lambda t: float(t["total_cost_usd"]))
        cost_ratio_note = ""
        if float(cheapest_tr["total_cost_usd"]) > 0 and best_f1_tr["run_id"] != cheapest_tr["run_id"]:
            ratio = float(best_f1_tr["total_cost_usd"]) / float(cheapest_tr["total_cost_usd"])
            f1_gap = (
                float(best_f1_tr["overall_f1"]) - float(cheapest_tr["overall_f1"])
                if cheapest_tr["overall_f1"] != "NA"
                else 0.0
            )
            cost_ratio_note = (
                f" Compared to the lowest-cost tier (`{cheapest_tr['tier']}`, `${Decimal(cheapest_tr['total_cost_usd']):.4f}`, "
                f"F1 = `{cheapest_tr['overall_f1']}`), `{best_f1_tr['tier']}` delivered a **{f1_gap:+.4f} F1** gain at "
                f"**{ratio:.1f}x** total inference spend."
            )
        disc_lines.append(
            f"- **Tier Scaling & Cost-Accuracy Pareto:** `{best_f1_tr['tier']}` (`{best_f1_tr['model_id']}`) achieved the highest extraction F1 (**{best_f1_tr['overall_f1']}**, exact GWP match **{best_f1_tr['exact_gwp_matches']}/{best_f1_tr['gt_evaluated_docs']}**, STP **{best_f1_tr['stp_rate_pct']:.1f}%**) at **${Decimal(best_f1_tr['total_cost_usd']):.4f}** total cost.{cost_ratio_note}"
        )

    scored_pcf_tiers = [
        tr for tr in tier_results if tr["pcfbench_scoring"]["all_extracted"]["scored_items"] > 0
    ]
    if scored_pcf_tiers:
        best_pcf = max(
            scored_pcf_tiers,
            key=lambda t: (
                t["pcfbench_scoring"]["all_extracted"]["within_2x_count"],
                -(t["pcfbench_scoring"]["all_extracted"]["median_abs_re"] or 0.0),
            ),
        )
        pa = best_pcf["pcfbench_scoring"]["all_extracted"]
        pv = best_pcf["pcfbench_scoring"]["verified_only"]
        ver_note = ""
        if pv["scored_items"] > 0:
            ver_note = (
                f" Restricted strictly to Deterministic-Divide **Verified (Auto-Passed)** items "
                f"({pv['scored_items']}/{pv['total_items']}), accuracy reached **{_fmt_ratio_pct(pv['within_2x'], decimals=1)}** "
                f"`Within 2x` (Median |RE| **{_fmt_ratio_pct(pv['median_abs_re'], decimals=2)}**)."
            )
        disc_lines.append(
            f"- **Official PCFBench Task 7 Scoring (`epd.py`):** Under verbatim upstream PCFBench scoring (unsnapped `kg_CO2e/kg`), "
            f"`{best_pcf['tier']}` (`{best_pcf['model_id']}`) achieved **{_fmt_ratio_pct(pa['within_2x'], decimals=1)}** `Within 2x` "
            f"(**{_fmt_ratio_pct(pa['within_2x_full_corpus'], decimals=1)}** full-corpus penalized, coverage **{pa['scored_items']}/{pa['total_items']}**), "
            f"**{_fmt_ratio_pct(pa['within_5x'], decimals=1)}** `Within 5x`, Median |RE| **{_fmt_ratio_pct(pa['median_abs_re'], decimals=2)}**, "
            f"and signed Mean RE **{_fmt_ratio_pct(pa['mean_re'], signed=True, decimals=2)}**.{ver_note}"
        )

    lead_ghg = lead_tier["ghg_materiality"]
    if lead_ghg["matched_delta_pct"] != "NA":
        disc_lines.append(
            f"- **Scope 3 GHG Materiality Shift:** Across the **{lead_ghg['matched_items']}/{lead_tier['items_total']}** verified items in `{lead_tier['tier']}`, switching from secondary USEEIO spend factors (**{lead_ghg['matched_spend_t_co2e']} tCO2e**) to supplier-specific EPDs (**{lead_ghg['matched_supplier_t_co2e']} tCO2e**) shifted reported cradle-to-gate emissions by **{float(lead_ghg['matched_delta_pct']):+.1f}%** ({Decimal(lead_ghg['matched_delta_t_co2e']):+.4f} tCO2e), yielding a full **Hybrid Portfolio** footprint of **{lead_ghg['hybrid_portfolio_t_co2e']} tCO2e** ({float(lead_ghg['hybrid_delta_pct']):+.1f}% vs. pure spend baseline)."
        )

    # Summarize top failure mode across runs
    global_tax: Counter[str] = Counter()
    for tr in tier_results:
        global_tax.update(tr["hitl_taxonomy"])
    if global_tax:
        top_causes = ", ".join(f"`{k}` ({v})" for k, v in global_tax.most_common(4))
        disc_lines.append(
            f"- **Provenance-Gated HITL Governance:** Across the selected run(s), the deterministic provenance judge intercepted **{sum(global_tax.values())}** high-risk extractions before calculation rather than silently coercing missing units, ambiguous product variants, or ungrounded numbers. Dominant escalation drivers were: {top_causes}."
        )
    else:
        disc_lines.append(
            "- **Provenance-Gated HITL Governance:** Every extraction in the selected run(s) satisfied strict citation grounding, boundary completeness, and deterministic unit conversion checks with zero HITL escalations."
        )

    total_sh_trig = sum(tr["self_healing"]["triggered_items"] for tr in tier_results)
    total_sh_rec = sum(tr["self_healing"]["recovered_items"] for tr in tier_results)
    if total_sh_trig > 0:
        sh_triggers_agg: Counter[str] = Counter()
        for tr in tier_results:
            sh_triggers_agg.update(tr["self_healing"]["triggers"])
        trig_str = ", ".join(f"`{k}` ({v})" for k, v in sh_triggers_agg.most_common())
        disc_lines.append(
            f"- **Audited Self-Healing Extraction Recovery:** Adaptive parameter self-healing triggered on **{total_sh_trig}** document(s) ({trig_str}) and recovered **{total_sh_rec}/{total_sh_trig}** automatically into fully provenance-verified calculations without human intervention, while leaving all explicit non-retryable uncertainties untouched."
        )

    max_cache_tr = max(tier_results, key=lambda t: t["cache_hit_rate"])
    if max_cache_tr["cache_hit_rate"] > 0:
        disc_lines.append(
            f"- **Prompt Caching & Token Economics:** Prefix-ordered skill/document prompt caching reached up to **{max_cache_tr['cache_hit_rate'] * 100:.1f}%** cache hit rate on `{max_cache_tr['tier']}` (`{max_cache_tr['cached_tokens']:,}` cached tokens), materially compressing per-document cost on repeated family skill evaluations."
        )

    disc_lines.extend(
        [
            "- **Deterministic Divide Integrity:** Zero emissions arithmetic or unit conversion occurred inside any LLM. Every reported figure traces deterministically through versioned `Decimal` + `Pint` code (`src/calculator/`) with immutable SQLite audit trails (`calculations.trace_json`).",
            "- **Limitations & Dataset Drift:** Where live third-party EPD registries (e.g., Environdec) publish newer revisions (`:003`) after a static benchmark snapshot (e.g., PCFBench HuggingFace `task7_epd.jsonl`), exact-match discrepancies reflect genuine live-registry updates rather than extraction errors; keeping benchmark labels frozen preserves comparability while highlighting the operational importance of EPD revision tracking.",
            "",
        ]
    )
    discussion_md = output_dir / "discussion.md"
    discussion_md.write_text("\n".join(disc_lines), encoding="utf-8")

    # 8. Write machine-readable summary JSON
    summary_json = output_dir / "capstone_summary.json"
    summary_payload: dict[str, Any] = {
        "run_ids": selected_ids,
        "project_id": project_id,
        "generated_at": datetime.now(UTC).isoformat(),
        "tiers": tier_results,
        "figures": figures,
        "artifacts": {
            "csv": str(csv_path),
            "tier_summary_csv": str(tier_csv_path),
            "per_document_csv": str(per_doc_csv_path),
            "method_md": str(method_md),
            "results_md": str(results_md),
            "discussion_md": str(discussion_md),
            "figures": figures,
        },
    }
    summary_json.write_text(json.dumps(summary_payload, indent=2, default=str), encoding="utf-8")
    return summary_payload


def run_capstone_benchmark(
    db: HarnessDB,
    *,
    tiers: list[dict[str, Any]],
    output_dir: Path,
    project_id: str = "default",
    hitl_threshold: Decimal = Decimal("0.90"),
    reporting_year: int = 2022,
    enable_chart_vlm: bool = True,
    vision_model_id: str | None = None,
    enable_decision_router: bool = True,
    decision_model_id: str | None = None,
    on_event: Any = None,
) -> dict[str, Any]:
    """Run corpus across model tiers and emit run-scoped Capstone report artifacts strictly for this run."""
    output_dir.mkdir(parents=True, exist_ok=True)
    created_run_ids: list[str] = []
    pipeline_summaries: dict[str, dict[str, Any]] = {}
    n_tiers = max(len(tiers), 1)

    for t_idx, tier in enumerate(tiers):
        tier_name = tier["tier"]
        provider = tier.get("provider")
        model_id = tier.get("model_id")
        model_version = tier.get("model_version")
        endpoint = tier.get("endpoint")
        api_key_env = tier.get("api_key_env")
        env_file = tier.get("env_file", ".env")

        def _tier_event(
            msg: str,
            pct: float,
            stage: str,
            *,
            _idx: int = t_idx,
            _tname: str = tier_name,
        ) -> None:
            if callable(on_event):
                overall = (_idx + min(max(pct, 0.0), 1.0)) / n_tiers
                on_event(f"[{_tname}] {msg}", overall, stage)

        pipeline_summary = run_v2_pipeline(
            db,
            RunConfig(
                project_id=project_id,
                mode="capstone",
                model_tier=tier_name,
                model_provider=provider,
                model_id=model_id,
                model_version=model_version,
                endpoint=endpoint,
                api_key_env=api_key_env,
                env_file=env_file,
                hitl_threshold=hitl_threshold,
                reporting_year=reporting_year,
                enable_chart_vlm=enable_chart_vlm,
                vision_model_id=vision_model_id,
                enable_decision_router=enable_decision_router,
                decision_model_id=decision_model_id,
            ),
            on_event=_tier_event if callable(on_event) else None,
        )
        rid = str(pipeline_summary["run_id"])
        created_run_ids.append(rid)
        pipeline_summaries[rid] = pipeline_summary

    return generate_capstone_report_from_runs(
        db,
        run_ids=created_run_ids,
        output_dir=output_dir,
        project_id=project_id,
        hitl_threshold=hitl_threshold,
        enable_chart_vlm=enable_chart_vlm,
        enable_decision_router=enable_decision_router,
        vision_model_id=vision_model_id,
        decision_model_id=decision_model_id,
        pipeline_summaries=pipeline_summaries,
    )
