"""PCFBench Task 7 hybrid split (40 Locked Test + 5-Fold CV) & Deterministic-Divide evaluation."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..calculator.engine import calculate_line
from ..calculator.units import UnitRegistry
from ..extraction.client import StructuredExtractionClient, extract
from ..extraction.profiles import ExtractionProfile
from ..extraction.skills import select_skill_by_id
from ..ingestion.parsers import PyMuPDFParser
from ..models.calculation import ActivityInput, SelectedMetric
from ..models.enums import CalculationMethod, ScopeCategory
from ..models.extraction import EPDExtractionResult
from ..pipeline.v2_runner import HeuristicOfflineClient
from .pcfbench import DEFAULT_PCFBENCH_DIR, load_fetch_manifest, public_case_view


def build_hybrid_split(
    pcfbench_dir: Path | str = DEFAULT_PCFBENCH_DIR,
    *,
    test_size: int = 40,
    n_folds: int = 5,
    seed: int = 42,
    force: bool = False,
) -> dict[str, Any]:
    """Stratified 40 Locked Test + 5-Fold CV split over all successfully downloaded PCFBench PDFs."""
    root = Path(pcfbench_dir).expanduser().resolve()
    split_path = root / "split_manifest.json"
    if split_path.is_file() and not force:
        raise FileExistsError(
            f"Locked split already exists at {split_path}. Pass force=True (--force) to recreate."
        )

    manifest = load_fetch_manifest(root)
    if not manifest:
        raise FileNotFoundError(
            f"fetch_manifest.json not found in {root}. Run `pcfbench fetch` first."
        )

    ready = [
        item
        for item in manifest.get("items", [])
        if item.get("status") in {"downloaded", "cached"}
        and item.get("pdf_path")
        and Path(str(item["pdf_path"])).is_file()
    ]
    if len(ready) < n_folds + 1:
        raise ValueError(
            f"Need at least {n_folds + 1} ready PDFs to build a holdout + {n_folds}-fold split "
            f"(found {len(ready)})."
        )

    effective_test_size = min(test_size, max(1, len(ready) - n_folds))
    rng = random.Random(seed)

    # Group by product_category for proportional stratification
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in ready:
        by_cat[str(item.get("product_category") or "Unknown")].append(item)

    locked_test_ids: list[str] = []
    remaining: list[dict[str, Any]] = []
    # Compute proportional test allocations per category
    allocations: list[tuple[str, int, float]] = []
    for cat in sorted(by_cat):
        group = list(by_cat[cat])
        rng.shuffle(group)
        by_cat[cat] = group
        exact = effective_test_size * len(group) / len(ready)
        base = min(int(exact), max(0, len(group) - 1)) if len(group) > 1 else 0
        allocations.append((cat, base, exact - base))

    assigned = sum(a[1] for a in allocations)
    # Distribute remainder by largest fractional part where group still has spare items
    counts = {cat: base for cat, base, _ in allocations}
    for cat, _, _ in sorted(allocations, key=lambda x: (-x[2], x[0])):
        if assigned >= effective_test_size:
            break
        if counts[cat] < len(by_cat[cat]):
            counts[cat] += 1
            assigned += 1

    for cat in sorted(by_cat):
        take = counts[cat]
        locked_test_ids.extend(item["id"] for item in by_cat[cat][:take])
        remaining.extend(by_cat[cat][take:])

    # Stratify remaining observations evenly across k folds
    rem_by_cat: dict[str, list[str]] = defaultdict(list)
    for item in remaining:
        rem_by_cat[str(item.get("product_category") or "Unknown")].append(str(item["id"]))

    folds: dict[str, list[str]] = {str(i): [] for i in range(n_folds)}
    fold_cursor = 0
    for cat in sorted(rem_by_cat):
        ids = rem_by_cat[cat]
        rng.shuffle(ids)
        for rec_id in ids:
            folds[str(fold_cursor % n_folds)].append(rec_id)
            fold_cursor += 1

    split_payload = {
        "dataset": "Watershed-Climate/PCFBench",
        "task": "task7_epd",
        "created_at": datetime.now(UTC).isoformat(),
        "seed": seed,
        "locked": True,
        "ready_pdf_count": len(ready),
        "requested_test_size": test_size,
        "locked_test_size": len(locked_test_ids),
        "n_folds": n_folds,
        "cv_total_size": len(remaining),
        "locked_test_ids": locked_test_ids,
        "cv_folds": folds,
        "category_counts": {cat: len(by_cat[cat]) for cat in sorted(by_cat)},
    }
    split_path.write_text(json.dumps(split_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return split_payload


def load_split_manifest(pcfbench_dir: Path | str = DEFAULT_PCFBENCH_DIR) -> dict[str, Any] | None:
    path = Path(pcfbench_dir).expanduser() / "split_manifest.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize_unit_token(unit_str: str) -> str:
    return unit_str.strip().replace(" ", "").casefold()


def _select_target_claim(extraction: EPDExtractionResult) -> Any:
    """Pick the best cradle-to-gate GWP-total numeric claim instead of blindly taking index 0."""
    numeric_claims = [c for c in extraction.lifecycle_values if c.value is not None]
    if not numeric_claims:
        return extraction.lifecycle_values[0] if extraction.lifecycle_values else None

    def _score(c: Any) -> tuple[int, int]:
        ind = f"{c.indicator_canonical} {c.indicator_raw}".casefold()
        mod = f"{c.module_canonical} {c.module_raw}".casefold()
        ind_rank = (
            3
            if "gwp-total" in ind or "gwp total" in ind
            else (2 if "gwp-ghg" in ind or "gwp-fossil" in ind else (1 if "gwp" in ind else 0))
        )
        mod_rank = (
            3
            if "a1-a3" in mod or "a1–a3" in mod or "cradle" in mod
            else (1 if mod.startswith("a1") else 0)
        )
        return (ind_rank, mod_rank)

    return max(numeric_claims, key=_score)


def resolve_kgco2e_per_kg(
    extraction: EPDExtractionResult,
) -> tuple[Decimal | None, str | None, bool, str | None]:
    """Return (kgco2e_per_kg, raw_unit, conversion_used, error_reason).

    If KIE already extracted kg CO2e/kg (inline or combined with declared unit 1 kg),
    returns the raw extracted Decimal directly. If the EPD unit or declared quantity
    differs (e.g. per metric_ton, g, 1000 kg, or m^2 with bridge), delegates conversion
    STRICTLY to the deterministic calculator engine (zero LLM arithmetic).
    """
    claim = _select_target_claim(extraction)
    if claim is None:
        return None, None, False, "No lifecycle GWP value extracted"
    if claim.value is None:
        return None, claim.unit_canonical or claim.unit_raw, False, "Extracted claim has null value"

    unit_str = (claim.unit_canonical or claim.unit_raw or "").strip()
    declared_qty = Decimal("1")
    if "/" not in unit_str and extraction.declared_units:
        du = extraction.declared_units[0]
        du_unit = str(du.canonical_unit or "").strip()
        if du_unit and du_unit != "unknown":
            unit_str = f"{unit_str}/{du_unit}"
        if du.quantity is not None and du.quantity > 0:
            declared_qty = du.quantity

    norm = _normalize_unit_token(unit_str)
    if norm in {
        "kg_co2e/kg",
        "kgco2e/kg",
        "kgco2e/1kg",
        "kg_co2e/kilogram",
    } and declared_qty == Decimal("1"):
        return claim.value, unit_str, False, None

    # Unit or declared quantity differs -> strictly invoke deterministic calculator
    try:
        selected = SelectedMetric(
            value_id=claim.value_id,
            source_document_sha256=extraction.document_sha256,
            source_value=claim.value,
            source_unit=unit_str,
            canonical_unit=unit_str,
            indicator_raw=claim.indicator_raw,
            indicator_canonical=claim.indicator_canonical,
            boundary_raw=claim.boundary_raw or "cradle_to_gate",
            boundary_canonical="cradle_to_gate",
            scenario_id=claim.scenario_id or "scen-1",
            product_id=extraction.document_id,
            product_variant_id=claim.product_variant_id or "var-1",
            citation_ids=claim.citation_ids,
            selection_event_id=f"pcf-sel-{extraction.extraction_id}",
        )
        activity_qty = Decimal("1") / declared_qty
        activity = ActivityInput(
            ledger_row_id=f"pcf-unit-check-{extraction.document_id}",
            quantity_raw=str(activity_qty),
            quantity=activity_qty,
            purchase_unit_raw="kilogram",
            purchase_unit_canonical="kg",
            product_variant_id=selected.product_variant_id,
            document_id=extraction.document_id,
            selected_metric=selected,
            scope_category=ScopeCategory.CATEGORY_1,
            scope_category_event_id="pcf-cat",
            calculation_method=CalculationMethod.SUPPLIER_SPECIFIC,
            calculation_method_event_id="pcf-method",
            reporting_year=2025,
            method_rationale="Deterministic unit conversion to 1 kg for PCFBench evaluation",
            method_policy_version="v2.1-pcfbench-1.0",
            factor_id=claim.value_id,
            factor_boundary_status="cradle_to_gate",
            factor_source_type="supplier_epd",
            factor_assurance_status="extracted",
            included_module_ids=(claim.module_canonical,),
            inclusion_event_ids=(f"inc-{extraction.extraction_id}",),
            bridge_property_ids=tuple(p.property_id for p in extraction.conversion_properties),
        )
        registry = UnitRegistry(conversion_properties=extraction.conversion_properties)
        calc = calculate_line(activity, registry=registry)
        return calc.total_kg_co2e, unit_str, True, None
    except Exception as exc:
        return (
            None,
            unit_str,
            True,
            f"Deterministic unit conversion failed ({unit_str} -> kg): {exc}",
        )


def values_match(
    predicted: Decimal | None,
    expected_raw: Any,
    *,
    rel_tol: Decimal = Decimal("0.005"),
    abs_tol: Decimal = Decimal("0.0005"),
) -> bool:
    """Check whether predicted kgCO2e/kg matches PCFBench expected_output['kgco2e']."""
    if predicted is None or expected_raw is None:
        return False
    expected = Decimal(str(expected_raw))
    if predicted == expected:
        return True
    diff = abs(predicted - expected)
    if diff <= abs_tol:
        return True
    if expected != 0 and (diff / abs(expected)) <= rel_tol:
        return True
    return False


def _parse_with_cache(
    pdf_path: Path,
    *,
    doc_id: str,
    doc_sha: str,
    cache_dir: Path,
    parser: PyMuPDFParser,
) -> Any:
    """Cache parsed PDFs on disk by SHA-256 so CV iterations don't re-parse 127 PDFs every run."""
    from ..pipeline.v2_runner import parsed_document_from_db

    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{doc_sha or doc_id}.json"
    if cache_file.is_file():
        cached_payload = json.loads(cache_file.read_text(encoding="utf-8"))
        return parsed_document_from_db(
            {
                "document_id": doc_id,
                "sha256": doc_sha,
                "parser_name": cached_payload.get("parser_name", parser.name),
                "parser_version": cached_payload.get("parser_version", parser.version),
                "parsed": cached_payload,
            }
        )
    parsed = parser.parse(pdf_path, document_id=doc_id, document_sha256=doc_sha)
    cache_file.write_text(parsed.to_json(), encoding="utf-8")
    return parsed


def evaluate_pcfbench_split(
    pcfbench_dir: Path | str = DEFAULT_PCFBENCH_DIR,
    *,
    split: str = "cv",
    fold: int | None = None,
    limit: int | None = None,
    confirm_locked_test: bool = False,
    model_provider: str | None = None,
    model_id: str | None = None,
    model_version: str | None = None,
    endpoint: str | None = None,
    api_key_env: str | None = None,
    env_file: Path | str = ".env",
    skills_dir: Path | None = None,
    client_factory: Callable[[dict[str, Any]], StructuredExtractionClient] | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Evaluate KIE skills across 5-fold CV (or locked test when explicitly confirmed)."""
    import time

    from ..config import resolve_model_for_role

    if split not in {"cv", "test"}:
        raise ValueError("split must be 'cv' or 'test'")
    if split == "test" and not confirm_locked_test:
        raise PermissionError(
            "Refusing to evaluate the locked test EPDs without explicit confirm_locked_test=True "
            "(--confirm-locked-test). Use --split cv for optimization."
        )

    resolved = resolve_model_for_role(
        "optimize",
        provider=model_provider,
        model_id=model_id,
        model_version=model_version,
        endpoint=endpoint,
        api_key_env=api_key_env,
        env_file=env_file,
    )

    root = Path(pcfbench_dir).expanduser().resolve()
    manifest = load_fetch_manifest(root)
    split_manifest = load_split_manifest(root)
    if not manifest or not split_manifest:
        raise FileNotFoundError(
            f"Missing fetch_manifest.json or split_manifest.json in {root}. "
            "Run `pcfbench fetch` and `pcfbench split` first."
        )

    items_by_id = {str(it["id"]): it for it in manifest.get("items", [])}
    parser = PyMuPDFParser()
    parse_cache_dir = root / "parsed_cache"
    profile = ExtractionProfile(
        profile_id="v2.1-pcfbench-task7",
        version="1.0.0",
        purpose="pcfbench_task7_epd_evaluation",
        requested_fields=(
            "report_title",
            "product_variants",
            "declared_units",
            "conversion_properties",
            "lifecycle_values",
        ),
        decimal_separator=".",
        thousands_separator=",",
    )

    if split == "test":
        fold_groups: dict[str, list[str]] = {"locked_test": list(split_manifest["locked_test_ids"])}
    else:
        all_folds = split_manifest["cv_folds"]
        if fold is not None:
            key = str(fold)
            if key not in all_folds:
                raise ValueError(f"Fold {fold} not found in split manifest")
            fold_groups = {f"fold_{key}": list(all_folds[key])}
        else:
            fold_groups = {
                f"fold_{k}": list(v)
                for k, v in sorted(all_folds.items(), key=lambda kv: int(kv[0]))
            }

    if limit is not None and limit > 0:
        remaining_budget = limit
        trimmed: dict[str, list[str]] = {}
        for fname, ids in fold_groups.items():
            if remaining_budget <= 0:
                break
            take = ids[:remaining_budget]
            trimmed[fname] = take
            remaining_budget -= len(take)
        fold_groups = trimmed

    fold_summaries: dict[str, dict[str, Any]] = {}
    family_totals: dict[str, list[bool]] = defaultdict(list)
    skill_hashes: dict[str, str] = {}
    conversions_used = 0
    failures: list[dict[str, Any]] = []
    total_planned = sum(len(v) for v in fold_groups.values())
    processed = 0

    for fold_name, id_list in fold_groups.items():
        passed_count = 0
        for rec_id in id_list:
            processed += 1
            t_item = time.perf_counter()
            record = items_by_id.get(rec_id)
            if not record or not record.get("pdf_path"):
                failures.append({"id": rec_id, "fold": fold_name, "reason": "Missing PDF record"})
                continue

            # Strictly strip expected_output before anything touches extraction
            safe_case = public_case_view(record)
            assert "expected_output" not in safe_case
            expected_kgco2e = record.get("expected_output", {}).get("kgco2e")
            family = str(safe_case["family_skill"] or "general_epd")
            skill = select_skill_by_id(family, skills_dir=skills_dir)
            skill_hashes[skill.skill_id] = f"{skill.version}:{skill.sha256[:12]}"

            pdf_path = Path(str(safe_case["pdf_path"]))
            doc_sha = str(record.get("sha256") or "")
            try:
                parsed = _parse_with_cache(
                    pdf_path,
                    doc_id=rec_id,
                    doc_sha=doc_sha,
                    cache_dir=parse_cache_dir,
                    parser=parser,
                )
            except Exception as exc:
                family_totals[family].append(False)
                failures.append(
                    {
                        "id": rec_id,
                        "epd_code": safe_case["epd_code"],
                        "fold": fold_name,
                        "family_skill": family,
                        "reason": f"PDF parse error: {exc}",
                    }
                )
                if on_progress:
                    on_progress(
                        f"[{processed}/{total_planned}] {safe_case['epd_code']} ({family}) -> PARSE ERROR: {exc}"
                    )
                continue

            doc_row_like = {
                "document_id": rec_id,
                "sha256": doc_sha,
                "filename": pdf_path.name,
                "category": "construction_epd",
                "parser_name": parsed.parser_name,
                "parser_version": parsed.parser_version,
                "parsed": parsed.to_dict(),
            }
            if client_factory is not None:
                client: StructuredExtractionClient | None = client_factory(safe_case)
                mcfg = resolved.to_model_config()
            elif resolved.provider == "offline":
                client = HeuristicOfflineClient(doc_row_like)
                mcfg = resolved.to_model_config()
            else:
                client = None
                mcfg = resolved.to_model_config()

            # Pass product_name & target unit via repair_instruction context (never expected_output!)
            target_context = (
                f"Target product: {safe_case.get('product_name') or 'as reported'}. "
                f"Target unit requested: {safe_case.get('quantity_unit') or 'kilogram'}. "
                "Extract raw reported GWP value, declared unit, and any conversion property verbatim without arithmetic."
            )
            try:
                ext = extract(
                    parsed,
                    profile,
                    skill,
                    mcfg,
                    client=client,
                    repair_instruction=target_context,
                )
                pred_val, raw_unit, conv_used, conv_err = resolve_kgco2e_per_kg(ext)
                if conv_used:
                    conversions_used += 1
                is_pass = conv_err is None and values_match(pred_val, expected_kgco2e)
                reason = conv_err
                if not is_pass and not reason:
                    reason = (
                        f"Value mismatch: predicted {pred_val} kgCO2e/kg (raw unit={raw_unit}) "
                        f"vs expected {expected_kgco2e}"
                    )
            except Exception as exc:
                pred_val, raw_unit, is_pass, reason = None, None, False, f"KIE failed: {exc}"

            family_totals[family].append(is_pass)
            elapsed_s = time.perf_counter() - t_item
            if is_pass:
                passed_count += 1
                if on_progress:
                    on_progress(
                        f"[{processed}/{total_planned}] {safe_case['epd_code']} ({family}) "
                        f"-> PASS ({pred_val} kgCO2e/kg, {elapsed_s:.1f}s)"
                    )
            else:
                if on_progress:
                    on_progress(
                        f"[{processed}/{total_planned}] {safe_case['epd_code']} ({family}) "
                        f"-> FAIL ({elapsed_s:.1f}s): {str(reason)[:140]}"
                    )
                fail_entry: dict[str, Any] = {
                    "id": rec_id,
                    "epd_code": safe_case["epd_code"],
                    "fold": fold_name,
                    "family_skill": family,
                    "predicted_kgco2e": str(pred_val) if pred_val is not None else None,
                    "predicted_unit": raw_unit,
                    "reason": reason,
                }
                if split == "cv":
                    fail_entry["expected_kgco2e"] = expected_kgco2e
                failures.append(fail_entry)

        n_fold = len(id_list)
        fold_summaries[fold_name] = {
            "total": n_fold,
            "passed": passed_count,
            "pass_rate": round(passed_count / n_fold, 4) if n_fold else 0.0,
        }

    fold_rates = [v["pass_rate"] for v in fold_summaries.values() if v["total"] > 0]
    avg_pass_rate = round(sum(fold_rates) / len(fold_rates), 4) if fold_rates else 0.0
    total_eval = sum(v["total"] for v in fold_summaries.values())
    total_pass = sum(v["passed"] for v in fold_summaries.values())

    by_family = {
        fam: {
            "total": len(flags),
            "passed": sum(flags),
            "pass_rate": round(sum(flags) / len(flags), 4) if flags else 0.0,
        }
        for fam, flags in sorted(family_totals.items())
    }

    run_id = f"pcfbench-{split}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6]}"
    result = {
        "run_id": run_id,
        "split": split,
        "model_provider": resolved.provider,
        "model_id": resolved.model_id,
        "model_version": resolved.model_version,
        "evaluated_at": datetime.now(UTC).isoformat(),
        "total_evaluated": total_eval,
        "total_passed": total_pass,
        "average_fold_pass_rate": avg_pass_rate,
        "deterministic_conversions_used": conversions_used,
        "skill_versions": skill_hashes,
        "folds": fold_summaries,
        "by_family": by_family,
        "failures": failures,
    }

    runs_dir = root / "eval_runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{run_id}.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return result
