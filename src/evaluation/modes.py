"""Optimization (CLI-first skill loop) and Capstone (multi-tier benchmark + report artifacts) modes."""

from __future__ import annotations

import csv
import json
import time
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
from .metrics import field_metrics
from .pcfbench_cv import _preferred_indicator_for_skill, resolve_kgco2e_per_kg, values_match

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
            allow_multi_subcolumn=is_food,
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
            elapsed = float(raw_lat) if isinstance(raw_lat, (int, float)) else 0.0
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
                "latency_s": round(elapsed, 3),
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
    """Run corpus across model tiers, disaggregate by corpus type, and emit Capstone report artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    gt_rows = db.list_ground_truth()
    docs_by_id = {d["document_id"]: d for d in db.list_documents()}
    tier_results: list[dict[str, Any]] = []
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

        # Reuse extractions produced by the pipeline run to keep metrics aligned & avoid duplicate LLM calls
        run_id = pipeline_summary.get("run_id")
        cached_by_doc: dict[str, dict[str, Any]] = {}
        if isinstance(run_id, str) and run_id:
            for ext_row in db.list_run_extractions(run_id):
                cached_by_doc[str(ext_row["document_id"])] = ext_row

        # Dynamically disaggregate across all categories present in ground truth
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

        by_category: dict[str, dict[str, Any]] = {}
        agg_tp = agg_fp = agg_fn = agg_docs = agg_prov = 0
        agg_latencies: list[float] = []
        non_empty_cats = 0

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
                }
                continue
            skill_file = _skill_path_for_category(category)
            score = evaluate_skill_against_ground_truth(
                db,
                skill_path=skill_file,
                model_provider=provider,
                model_id=model_id,
                model_version=model_version,
                endpoint=endpoint,
                api_key_env=api_key_env,
                env_file=env_file,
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
                    if isinstance(pdoc.get("latency_s"), (int, float)):
                        agg_latencies.append(float(pdoc["latency_s"]))

        if non_empty_cats >= 2 and agg_docs > 0:
            p_all = Decimal(agg_tp) / Decimal(agg_tp + agg_fp) if (agg_tp + agg_fp) else None
            r_all = Decimal(agg_tp) / Decimal(agg_tp + agg_fn) if (agg_tp + agg_fn) else None
            f1_all = (
                (Decimal(2) * p_all * r_all / (p_all + r_all))
                if p_all is not None and r_all is not None and (p_all + r_all)
                else None
            )
            by_category["all_categories"] = {
                "documents": agg_docs,
                "precision": str(round(p_all, 4)) if p_all is not None else "NA",
                "recall": str(round(r_all, 4)) if r_all is not None else "NA",
                "f1": str(round(f1_all, 4)) if f1_all is not None else "NA",
                "provenance_pass_rate": f"{agg_prov}/{agg_docs}",
                "median_latency_s": (
                    round(sorted(agg_latencies)[len(agg_latencies) // 2], 3)
                    if agg_latencies
                    else None
                ),
            }

        tier_results.append(
            {
                "tier": tier_name,
                "provider": provider,
                "model_id": model_id,
                "pipeline": pipeline_summary,
                "by_category": by_category,
            }
        )

    # Write CSV metrics table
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
                    ]
                )

    # Write Method / Results / Discussion Markdown snippets
    method_md = output_dir / "method.md"
    method_md.write_text(
        "# Method\n\n"
        "This study evaluates the **Deterministic Divide** Scope 3 pipeline across "
        f"{len(docs_by_id)} ingested supplier documents and {len(tiers)} model tier(s). "
        "Documents are parsed once into a versioned SQLite store (Docling/PyMuPDF with targeted VLM chart fallback). "
        "Skill-guided KIE extracts schema-constrained variables with source citations without LLM arithmetic. "
        "A provenance-completeness judge gates handover to deterministic GHG Protocol Python calculators (Decimal + Pint) "
        "covering both spend-based USEEIO baselines and supplier-specific product calculations.\n",
        encoding="utf-8",
    )

    rows_md = [
        "| Tier | Model | Corpus Type | Docs | Precision | Recall | F1 | Provenance Pass |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for tr in tier_results:
        for cat, vals in tr["by_category"].items():
            rows_md.append(
                f"| {tr['tier']} | `{tr['model_id']}` | {cat} | {vals['documents']} | "
                f"{vals['precision']} | {vals['recall']} | {vals['f1']} | {vals.get('provenance_pass_rate', 'NA')} |"
            )

    results_md = output_dir / "results.md"
    results_md.write_text(
        "# Results\n\n## Disaggregated Extraction Performance by Model Tier & Corpus Type\n\n"
        + "\n".join(rows_md)
        + "\n\n## End-to-End Pipeline Summary\n\n"
        + "\n".join(
            f"- **{tr['tier']} (`{tr['model_id']}`)**: "
            f"{tr['pipeline']['supplier_specific_calculated']}/{tr['pipeline']['items_total']} supplier-specific calculated, "
            f"{tr['pipeline']['hitl_flagged']} routed to HITL, "
            f"spend baseline = {tr['pipeline']['total_spend_kg_co2e']} kg CO2e, "
            f"supplier-specific = {tr['pipeline']['total_supplier_kg_co2e']} kg CO2e."
            for tr in tier_results
        )
        + "\n",
        encoding="utf-8",
    )

    discussion_md = output_dir / "discussion.md"
    discussion_md.write_text(
        "# Discussion\n\n"
        "- **Deterministic Divide integrity**: All emissions arithmetic and unit conversions execute solely in versioned Python code (`src/calculator/`), preventing in-model calculation drift.\n"
        "- **Provenance-gated HITL**: Items lacking complete citations, cradle-to-gate boundaries, or compatible unit bridges are automatically escalated for human review instead of silently coerced.\n"
        "- **Spend-based vs. supplier-specific delta**: Comparing USEEIO spend baselines against supplier-specific EPD/PCF results illustrates materiality differences across supplier product categories.\n",
        encoding="utf-8",
    )

    summary_json = output_dir / "capstone_summary.json"
    summary_payload = {
        "tiers": tier_results,
        "artifacts": {
            "csv": str(csv_path),
            "method_md": str(method_md),
            "results_md": str(results_md),
            "discussion_md": str(discussion_md),
        },
    }
    summary_json.write_text(json.dumps(summary_payload, indent=2, default=str), encoding="utf-8")
    return summary_payload
