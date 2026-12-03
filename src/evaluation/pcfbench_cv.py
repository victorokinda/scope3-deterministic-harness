"""PCFBench Task 7 hybrid split (Locked Test + 5-Fold CV) & Deterministic-Divide evaluation."""

from __future__ import annotations

import json
import random
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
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
from .pcfbench_scoring import score_relative_error, summarize_pcfbench_scores


def build_hybrid_split(
    pcfbench_dir: Path | str = DEFAULT_PCFBENCH_DIR,
    *,
    test_size: int = 40,
    n_folds: int = 5,
    seed: int = 42,
    force: bool = False,
) -> dict[str, Any]:
    """Stratified Locked Test + k-Fold CV split over all successfully downloaded PCFBench PDFs."""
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

    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in ready:
        by_cat[str(item.get("product_category") or "Unknown")].append(item)

    locked_test_ids: list[str] = []
    remaining: list[dict[str, Any]] = []
    allocations: list[tuple[str, int, float]] = []
    for cat in sorted(by_cat):
        group = list(by_cat[cat])
        rng.shuffle(group)
        by_cat[cat] = group
        exact = effective_test_size * len(group) / len(ready)
        base = min(int(exact), max(0, len(group) - 1)) if len(group) > 1 else 0
        allocations.append((cat, base, exact - base))

    assigned = sum(a[1] for a in allocations)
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


def _classify_module_text(text: str) -> str | None:
    raw = text.casefold().strip()
    if not raw:
        return None
    compact = raw.replace("–", "-").replace("—", "-").replace(" ", "")
    if any(
        k in compact
        for k in ("a1-a3", "a1-3", "a1a2a3", "cradle-to-gate", "cradletogate", "upstream+core")
    ):
        return "A1-A3"
    if (
        "downstream" in raw
        or compact == "d"
        or any(
            tok in compact
            for tok in (
                "a4",
                "a5",
                "b1",
                "b2",
                "b3",
                "b4",
                "b5",
                "b6",
                "b7",
                "c1",
                "c2",
                "c3",
                "c4",
                "moduled",
            )
        )
    ):
        return "OUT_OF_GATE"
    if "total" in raw and ("a1" not in compact and "core" not in raw and "upstream" not in raw):
        return "TOTAL_ALL_STAGES"
    # Check explicit EN 15804 module tokens (A1 / A2 / A3) BEFORE generic 'upstream' / 'core' words
    # so combined labels like 'Core A2' map to A2 rather than being shadowed by 'core' -> A3.
    has_tok_a1 = bool(re.search(r"\ba1\b", raw)) or compact == "a1"
    has_tok_a2 = bool(re.search(r"\ba2\b", raw)) or compact == "a2"
    has_tok_a3 = bool(re.search(r"\ba3\b", raw)) or compact == "a3"
    if has_tok_a1 and (has_tok_a2 or has_tok_a3):
        return "A1-A3"
    if has_tok_a1:
        return "A1"
    if has_tok_a2:
        return "A2"
    if has_tok_a3:
        return "A3"
    has_up = "upstream" in raw
    has_core = "core" in raw
    if has_up and has_core:
        return "A1-A3"
    if has_up:
        return "A1"
    if has_core:
        return "A3"
    return None


def _module_bucket(claim: Any) -> str:
    """Classify a LifecycleClaim's module into cradle-to-gate buckets using module_raw first.

    Checking module_raw before module_canonical prevents LLM mislabeling of a single
    'Upstream' or 'Core' column as 'A1-A3' from suppressing deterministic A1+A3 summation.
    """
    from_raw = _classify_module_text(str(claim.module_raw or ""))
    if from_raw is not None:
        return from_raw
    from_canon = _classify_module_text(str(claim.module_canonical or ""))
    if from_canon is not None:
        return from_canon
    return "OTHER"


def _indicator_bucket(claim: Any) -> str:
    ind = f"{claim.indicator_canonical} {claim.indicator_raw}".casefold()
    if "fossil" in ind:
        return "GWP-fossil"
    if "biogenic" in ind:
        return "GWP-biogenic"
    if "luluc" in ind or "land use" in ind:
        return "GWP-luluc"
    if "ghg" in ind:
        return "GWP-GHG"
    if "total" in ind or "gwp" in ind or "climate" in ind:
        return "GWP-total"
    return "OTHER"


def _claim_page(claim: Any, citations_by_id: dict[str, Any] | None) -> int:
    if not citations_by_id:
        return 0
    for cid in getattr(claim, "citation_ids", ()) or ():
        cit = citations_by_id.get(cid)
        if cit is not None and getattr(cit, "page_number", None) is not None:
            return int(cit.page_number)
    return 0


def _aggregate_indicator_claims(
    claims: list[Any],
    citations_by_id: dict[str, Any] | None = None,
    *,
    allow_multi_subcolumn: bool = False,
) -> tuple[Decimal, Any, bool, tuple[str, ...]] | None:
    """Deterministically resolve cradle-to-gate value for one indicator's claims (no double counting).

    When allow_multi_subcolumn=True (Food PCR), sums distinct Upstream/Core sub-columns
    (e.g. Agriculture + Ingredients + Consumer Packaging) on a single table page without
    double-counting bilingual duplicate pages or A1-A3 subtotals.
    """
    valid_claims = [c for c in claims if c.value is not None and _module_bucket(c) != "OUT_OF_GATE"]
    if not valid_claims:
        return None

    # Partition by cited PDF page so bilingual duplicate tables (e.g. Italian p11 + English p18)
    # are never summed together; pick the page with richest cradle-to-gate coverage.
    by_page: dict[int, list[Any]] = defaultdict(list)
    for c in valid_claims:
        by_page[_claim_page(c, citations_by_id)].append(c)

    def _page_score(items: list[Any]) -> tuple[int, int, int]:
        buckets = {_module_bucket(c) for c in items}
        has_gate = int("A1-A3" in buckets or bool(buckets & {"A1", "A2", "A3"}))
        stage_cov = len(buckets & {"A1", "A2", "A3"}) + (2 if "A1-A3" in buckets else 0)
        distinct_subs = len(
            {
                (
                    _module_bucket(c),
                    " ".join(str(c.module_raw or c.module_canonical or "").casefold().split()),
                )
                for c in items
                if _module_bucket(c) in {"A1", "A2", "A3"}
            }
        )
        return (has_gate, stage_cov, distinct_subs)

    best_page_claims = max(
        sorted(by_page.items(), key=lambda kv: kv[0]),
        key=lambda kv: _page_score(kv[1]),
    )[1]

    by_bucket_list: dict[str, list[Any]] = defaultdict(list)
    seen_subkeys: set[tuple[str, str]] = set()
    primary_variant_id = next(
        (
            str(getattr(c, "product_variant_id", "") or "")
            for c in best_page_claims
            if getattr(c, "product_variant_id", None)
        ),
        "",
    )
    for c in best_page_claims:
        b = _module_bucket(c)
        if allow_multi_subcolumn and b in {"A1", "A2", "A3"}:
            c_var = str(getattr(c, "product_variant_id", "") or "")
            if primary_variant_id and c_var and c_var != primary_variant_id:
                continue
            sub_label = " ".join(str(c.module_raw or c.module_canonical or "").casefold().split())
            key = (b, sub_label)
            if key in seen_subkeys:
                continue
            seen_subkeys.add(key)
            by_bucket_list[b].append(c)
        else:
            if b not in by_bucket_list:
                by_bucket_list[b].append(c)

    if "A1-A3" in by_bucket_list:
        c = by_bucket_list["A1-A3"][0]
        return c.value, c, False, ("A1-A3",)

    parts: list[Any] = []
    mods: list[str] = []
    for k in ("A1", "A2", "A3"):
        if k in by_bucket_list:
            parts.extend(by_bucket_list[k])
            mods.append(k)
    if len(parts) >= 2:
        total = sum((p.value for p in parts), Decimal("0"))
        return total, parts[0], True, tuple(mods)

    if len(parts) == 1:
        return parts[0].value, parts[0], False, tuple(mods)

    for fallback in ("OTHER", "TOTAL_ALL_STAGES"):
        if fallback in by_bucket_list:
            c = by_bucket_list[fallback][0]
            return c.value, c, False, (fallback,)
    return None


def _normalize_gwp_unit_numerator(unit_str: str, unit_raw: str | None = None) -> str:
    """Repair bare mass numerators and prevent LLM 1000x g-vs-kg CO2e unit-label slips."""
    import re as _re

    if "/" in unit_str:
        num, den = unit_str.split("/", 1)
    else:
        num, den = unit_str, ""

    # Check raw printed unit first so LLM rewriting "g CO2 eq." -> "kg_CO2e" cannot cause a 1000x error
    raw_head = (unit_raw or "").split("/", 1)[0].strip().casefold()
    if raw_head:
        if _re.search(r"(?:^|\b)g\s*(?:co2|co₂)", raw_head) and "kg" not in raw_head:
            return f"g_CO2e/{den.strip()}" if den else "g_CO2e"
        if (
            _re.search(r"(?:^|\b)(?:t|tonne|metric[\s_]*ton)\s*(?:co2|co₂)", raw_head)
            and "kg" not in raw_head
        ):
            return f"metric_ton_CO2e/{den.strip()}" if den else "metric_ton_CO2e"

    bare_map = {
        "g": "g_CO2e",
        "gram": "g_CO2e",
        "grams": "g_CO2e",
        "kg": "kg_CO2e",
        "kilogram": "kg_CO2e",
        "t": "metric_ton_CO2e",
        "tonne": "metric_ton_CO2e",
        "metric_ton": "metric_ton_CO2e",
    }
    mapped_num = bare_map.get(num.strip().casefold(), num.strip())
    return f"{mapped_num}/{den.strip()}" if den else mapped_num


def resolve_kgco2e_per_kg(
    extraction: EPDExtractionResult,
    *,
    prefer_indicator: str = "GWP-fossil",
    fallback_declared_unit: str | None = None,
    allow_multi_subcolumn: bool = False,
    prefer_total_if_high_biogenic: bool = False,
) -> tuple[Decimal | None, str | None, bool, str | None]:
    """Return (kgco2e_per_kg, unit_and_tag, conversion_used, error_reason).

    1. Deterministically aggregates disaggregated cradle-to-gate modules (Upstream+Core or A1+A2+A3,
       including multi-subcolumn Upstream/Core stages for Food PCR) in Python (zero LLM arithmetic).
    2. For agricultural/food EPDs (Guide §4), selects GWP-total when positive non-CO2 biogenic CH4
       and LULUC emissions add >20% above GWP-fossil.
    3. If unit or declared quantity differs (e.g. metric_ton, 1000 kg, g CO2e/kg, or m^2 with bridge),
       delegates conversion STRICTLY to src/calculator/engine.py::calculate_line.
    """
    numeric_claims = [c for c in extraction.lifecycle_values if c.value is not None]
    if not numeric_claims:
        return None, None, False, "No numeric lifecycle GWP value extracted"

    citations_by_id = {c.citation_id: c for c in extraction.citations}
    grouped: dict[str, list[Any]] = defaultdict(list)
    for c in numeric_claims:
        grouped[_indicator_bucket(c)].append(c)

    order = (
        ("GWP-fossil", "GWP-total", "GWP-GHG", "OTHER")
        if prefer_indicator.casefold() == "gwp-fossil"
        else ("GWP-total", "GWP-fossil", "GWP-GHG", "OTHER")
    )
    resolved_by_ind: dict[str, tuple[Decimal, Any, bool, tuple[str, ...]]] = {}
    for ind_name in ("GWP-fossil", "GWP-total", "GWP-GHG", "OTHER"):
        if ind_name in grouped:
            agg = _aggregate_indicator_claims(
                grouped[ind_name],
                citations_by_id=citations_by_id,
                allow_multi_subcolumn=allow_multi_subcolumn,
            )
            if agg is not None:
                resolved_by_ind[ind_name] = agg

    resolved_agg = None
    chosen_ind = None
    for ind_name in order:
        if ind_name in resolved_by_ind:
            resolved_agg = resolved_by_ind[ind_name]
            chosen_ind = ind_name
            break

    # Guide §4 agricultural guard: retain GWP-total when non-CO2 CH4/LULUC adds >20% above GWP-fossil
    if (
        prefer_total_if_high_biogenic
        and chosen_ind == "GWP-fossil"
        and "GWP-total" in resolved_by_ind
        and resolved_agg is not None
    ):
        fossil_val = resolved_agg[0]
        total_agg = resolved_by_ind["GWP-total"]
        if fossil_val > 0 and total_agg[0] > fossil_val * Decimal("1.20"):
            resolved_agg = total_agg
            chosen_ind = "GWP-total"

    if resolved_agg is None:
        return None, None, False, "No cradle-to-gate GWP claims found"

    agg_value, rep_claim, modules_summed, used_mods = resolved_agg
    unit_str = _normalize_gwp_unit_numerator(
        (rep_claim.unit_canonical or rep_claim.unit_raw or "").strip(),
        unit_raw=rep_claim.unit_raw,
    )
    declared_qty = Decimal("1")
    if "/" not in unit_str and extraction.declared_units:
        du = extraction.declared_units[0]
        du_unit = str(du.canonical_unit or "").strip()
        if du_unit and du_unit != "unknown":
            unit_str = f"{unit_str}/{du_unit}"
        if du.quantity is not None and du.quantity > 0:
            declared_qty = du.quantity
    elif "/" not in unit_str and fallback_declared_unit:
        fb = fallback_declared_unit.strip().casefold()
        if fb in {"kg", "kilogram", "kilograms"}:
            unit_str = f"{unit_str}/kg"

    tag = f"{unit_str} [{chosen_ind}:{'+'.join(used_mods)}]"
    norm = _normalize_unit_token(unit_str)
    if norm in {
        "kg_co2e/kg",
        "kgco2e/kg",
        "kgco2e/1kg",
        "kg_co2e/kilogram",
    } and declared_qty == Decimal("1"):
        return agg_value, tag, modules_summed, None

    try:
        selected = SelectedMetric(
            value_id=rep_claim.value_id,
            source_document_sha256=extraction.document_sha256,
            source_value=agg_value,
            source_unit=unit_str,
            canonical_unit=unit_str,
            indicator_raw=rep_claim.indicator_raw,
            indicator_canonical=rep_claim.indicator_canonical,
            boundary_raw=rep_claim.boundary_raw or "cradle_to_gate",
            boundary_canonical="cradle_to_gate",
            scenario_id=rep_claim.scenario_id or "scen-1",
            product_id=extraction.document_id,
            product_variant_id=rep_claim.product_variant_id or "var-1",
            citation_ids=rep_claim.citation_ids,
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
            factor_id=rep_claim.value_id,
            factor_boundary_status="cradle_to_gate",
            factor_source_type="supplier_epd",
            factor_assurance_status="extracted",
            included_module_ids=used_mods,
            inclusion_event_ids=(f"inc-{extraction.extraction_id}",),
            bridge_property_ids=tuple(p.property_id for p in extraction.conversion_properties),
        )
        registry = UnitRegistry(conversion_properties=extraction.conversion_properties)
        calc = calculate_line(activity, registry=registry)
        return calc.total_kg_co2e, tag, True, None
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
    cache_lock: threading.Lock,
) -> Any:
    """Cache parsed PDFs on disk by SHA-256 so CV iterations don't re-parse PDFs every run."""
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
    with cache_lock:
        if not cache_file.is_file():
            tmp = cache_file.with_suffix(".tmp")
            tmp.write_text(parsed.to_json(), encoding="utf-8")
            tmp.replace(cache_file)
    return parsed


def _preferred_indicator_for_skill(skill: Any) -> str:
    rules_text = " ".join(skill.indicator_rules).casefold()
    if "prefer gwp-fossil" in rules_text:
        return "GWP-fossil"
    if "prefer gwp-total" in rules_text:
        return "GWP-total"
    return "GWP-fossil"


def evaluate_pcfbench_split(
    pcfbench_dir: Path | str = DEFAULT_PCFBENCH_DIR,
    *,
    split: str = "cv",
    fold: int | None = None,
    limit: int | None = None,
    workers: int = 1,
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

    work_items: list[tuple[str, str]] = [
        (fname, rec_id) for fname, ids in fold_groups.items() for rec_id in ids
    ]
    total_planned = len(work_items)
    lock = threading.Lock()
    cache_lock = threading.Lock()
    progress_counter = [0]

    def _eval_one(fold_name: str, rec_id: str) -> dict[str, Any]:
        t_item = time.perf_counter()
        record = items_by_id.get(rec_id)
        if not record or not record.get("pdf_path"):
            return {
                "fold": fold_name,
                "id": rec_id,
                "family": "unknown",
                "passed": False,
                "conv_used": False,
                "failure": {"id": rec_id, "fold": fold_name, "reason": "Missing PDF record"},
            }

        safe_case = public_case_view(record)
        assert "expected_output" not in safe_case
        expected_kgco2e = record.get("expected_output", {}).get("kgco2e")
        family = str(safe_case["family_skill"] or "general_epd")
        skill = select_skill_by_id(family, skills_dir=skills_dir)
        prefer_ind = _preferred_indicator_for_skill(skill)

        pdf_path = Path(str(safe_case["pdf_path"]))
        doc_sha = str(record.get("sha256") or "")
        parser = PyMuPDFParser()
        try:
            try:
                parsed = _parse_with_cache(
                    pdf_path,
                    doc_id=rec_id,
                    doc_sha=doc_sha,
                    cache_dir=parse_cache_dir,
                    parser=parser,
                    cache_lock=cache_lock,
                )
            except Exception as parse_exc:
                # Option E: Scanned PDF fallback (when PyMuPDF raises insufficient native text)
                if (
                    resolved.provider != "offline"
                    and client_factory is None
                    and "insufficient native text" in str(parse_exc).casefold()
                ):
                    import pymupdf

                    from ..ingestion.parsers import LayoutBlock, ParsedDocument, ParsedPage
                    from ..ingestion.pipeline import transcribe_image_tables_with_vlm

                    with pymupdf.open(pdf_path) as raw_pdf:
                        shell_pages = tuple(
                            ParsedPage(
                                page_number=i,
                                width=str(int(p.rect.width)),
                                height=str(int(p.rect.height)),
                                rotation=int(p.rotation),
                                blocks=(
                                    LayoutBlock(
                                        f"p{i}-b1",
                                        "text",
                                        (p.get_text("text") or f"Scanned EPD page {i}").strip(),
                                        i,
                                    ),
                                ),
                            )
                            for i, p in enumerate(raw_pdf, start=1)
                        )
                    shell_doc = ParsedDocument(
                        document_id=rec_id,
                        document_sha256=doc_sha,
                        parser_name="pymupdf_vlm_ocr",
                        parser_version="1.0",
                        configuration={},
                        pages=shell_pages,
                    )
                    vlm_tables = transcribe_image_tables_with_vlm(
                        pdf_path, shell_doc, env_file=env_file, max_pages=6
                    )
                    if not vlm_tables:
                        raise
                    from dataclasses import replace as dc_replace

                    parsed = dc_replace(shell_doc, derived_tables=vlm_tables)
                    cache_file = parse_cache_dir / f"{doc_sha or rec_id}.json"
                    with cache_lock:
                        tmp = cache_file.with_suffix(".tmp")
                        tmp.write_text(parsed.to_json(), encoding="utf-8")
                        tmp.replace(cache_file)
                else:
                    raise
            # Option E: Selective VLM table transcription ONLY when text parsing finds 0 numeric GWP tables
            if (
                resolved.provider != "offline"
                and client_factory is None
                and not parsed.derived_tables
            ):
                from dataclasses import replace as dc_replace

                from ..ingestion.pipeline import (
                    needs_vision_table_fallback,
                    transcribe_image_tables_with_vlm,
                )

                if needs_vision_table_fallback(parsed):
                    vlm_tables = transcribe_image_tables_with_vlm(
                        pdf_path, parsed, env_file=env_file
                    )
                    if vlm_tables:
                        parsed = dc_replace(parsed, derived_tables=vlm_tables)
                        cache_file = parse_cache_dir / f"{doc_sha or rec_id}.json"
                        with cache_lock:
                            tmp = cache_file.with_suffix(".tmp")
                            tmp.write_text(parsed.to_json(), encoding="utf-8")
                            tmp.replace(cache_file)
        except Exception as exc:
            with lock:
                progress_counter[0] += 1
                idx_now = progress_counter[0]
                if on_progress:
                    on_progress(
                        f"[{idx_now}/{total_planned}] {safe_case['epd_code']} ({family}) -> PARSE ERROR: {exc}"
                    )
            return {
                "fold": fold_name,
                "id": rec_id,
                "family": family,
                "skill_id": skill.skill_id,
                "skill_tag": f"{skill.version}:{skill.sha256[:12]}",
                "passed": False,
                "conv_used": False,
                "failure": {
                    "id": rec_id,
                    "epd_code": safe_case["epd_code"],
                    "fold": fold_name,
                    "family_skill": family,
                    "reason": f"PDF parse error: {exc}",
                },
            }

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

        desc_snippet = " ".join(str(safe_case.get("description") or "").split())[:220]
        target_context = (
            f"Target product: {safe_case.get('product_name') or 'as reported'}. "
            + (f"Product context: {desc_snippet}. " if desc_snippet else "")
            + f"Target unit: {safe_case.get('quantity_unit') or 'kilogram'}. "
            "Target scope (PCFBench Task 7 / Guide §1): declared cradle-to-gate emissions (raw materials + consumer packaging through manufacturing; exclude distribution packaging, use phase, end-of-life, and Module D). "
            "Extract ONLY cradle-to-gate stage cells (Upstream/A1, A2, Core/A3, or combined A1-A3) "
            "for GWP-fossil and GWP-total (plus GWP-GHG if explicitly shown; omit B/C/D/Downstream/biogenic/luluc rows unless GWP-total is missing). "
            "If Upstream or Core is split into multiple sub-columns (e.g. Agriculture, Ingredients, Packaging production), extract EVERY sub-column separately using its exact sub-column header as module_raw. "
            "Map Upstream->A1 and Core->A3 (NEVER label an Upstream-only or Core-only column as A1-A3). "
            "Keep text_excerpt short and verbatim containing value_raw. Never sum modules or convert units yourself."
        )
        alt_pred_note = None
        conv_used = False
        fb_unit = str(safe_case.get("quantity_unit") or "") or None
        is_food = family == "food_beverages"
        try:
            ext = None
            pred_val, raw_unit, conv_used, conv_err = None, None, False, None
            max_tries = 2 if (resolved.provider != "offline" and client_factory is None) else 1
            for attempt_idx in range(max_tries):
                instr = target_context
                if attempt_idx > 0:
                    instr = (
                        target_context
                        + " IMPORTANT RETRY: Copy exact numeric value_raw verbatim into text_excerpt "
                        "for BOTH Upstream/A1 and Core/A3 so no cradle-to-gate stage is dropped."
                    )
                try:
                    ext = extract(
                        parsed,
                        profile,
                        skill,
                        mcfg,
                        client=client,
                        repair_instruction=instr,
                    )
                    pred_val, raw_unit, conv_used, conv_err = resolve_kgco2e_per_kg(
                        ext,
                        prefer_indicator=prefer_ind,
                        fallback_declared_unit=fb_unit,
                        allow_multi_subcolumn=is_food,
                        prefer_total_if_high_biogenic=is_food,
                    )
                    # Retry once if quarantine dropped a cradle-to-gate stage leaving only partial A1 or A3
                    had_quarantined_lc = any(
                        u.code == "LIFECYCLE_CLAIM_QUARANTINED" for u in ext.uncertainties
                    )
                    partial_stage = bool(raw_unit and (":A1]" in raw_unit or ":A3]" in raw_unit))
                    if attempt_idx == 0 and max_tries > 1 and had_quarantined_lc and partial_stage:
                        continue
                    break
                except Exception as attempt_exc:
                    if (
                        attempt_idx == 0
                        and max_tries > 1
                        and "timed out" in str(attempt_exc).casefold()
                    ):
                        continue
                    raise
            # Option E retry: if Pass 1 extracted 0 numeric GWP values on a PDF without VLM tables,
            # transcribe top candidate pages with VLM and retry extraction once.
            if (
                pred_val is None
                and conv_err == "No numeric lifecycle GWP value extracted"
                and resolved.provider != "offline"
                and client_factory is None
                and not parsed.derived_tables
            ):
                from dataclasses import replace as dc_replace

                from ..ingestion.pipeline import transcribe_image_tables_with_vlm

                vlm_tables = transcribe_image_tables_with_vlm(pdf_path, parsed, env_file=env_file)
                if vlm_tables:
                    parsed = dc_replace(parsed, derived_tables=vlm_tables)
                    cache_file = parse_cache_dir / f"{doc_sha or rec_id}.json"
                    with cache_lock:
                        tmp = cache_file.with_suffix(".tmp")
                        tmp.write_text(parsed.to_json(), encoding="utf-8")
                        tmp.replace(cache_file)
                    ext = extract(
                        parsed,
                        profile,
                        skill,
                        mcfg,
                        client=client,
                        repair_instruction=target_context,
                    )
                    pred_val, raw_unit, conv_used, conv_err = resolve_kgco2e_per_kg(
                        ext,
                        prefer_indicator=prefer_ind,
                        fallback_declared_unit=fb_unit,
                        allow_multi_subcolumn=is_food,
                        prefer_total_if_high_biogenic=is_food,
                    )
            # Also compute alternate indicator (GWP-total vs GWP-fossil) for CV diagnostics only
            if ext is not None:
                other_ind = "GWP-total" if prefer_ind == "GWP-fossil" else "GWP-fossil"
                alt_val, alt_unit, _, alt_err = resolve_kgco2e_per_kg(
                    ext,
                    prefer_indicator=other_ind,
                    fallback_declared_unit=fb_unit,
                    allow_multi_subcolumn=is_food,
                )
            else:
                alt_val, alt_unit, alt_err = None, None, "No extraction"
            if alt_err is None and alt_val is not None:
                alt_pred_note = f"{alt_val} ({alt_unit})"

            is_pass = conv_err is None and values_match(pred_val, expected_kgco2e)
            reason = conv_err
            if not is_pass and not reason:
                reason = (
                    f"Value mismatch: predicted {pred_val} kgCO2e/kg ({raw_unit}) "
                    f"vs expected {expected_kgco2e}"
                )
        except Exception as exc:
            pred_val, raw_unit, is_pass, reason = None, None, False, f"KIE failed: {exc}"

        elapsed_s = time.perf_counter() - t_item
        with lock:
            progress_counter[0] += 1
            idx_now = progress_counter[0]
            if on_progress:
                if is_pass:
                    on_progress(
                        f"[{idx_now}/{total_planned}] {safe_case['epd_code']} ({family}) "
                        f"-> PASS ({pred_val} kgCO2e/kg, {raw_unit}, {elapsed_s:.1f}s)"
                    )
                else:
                    on_progress(
                        f"[{idx_now}/{total_planned}] {safe_case['epd_code']} ({family}) "
                        f"-> FAIL ({elapsed_s:.1f}s): {str(reason)[:150]}"
                    )

        fail_entry = None
        if not is_pass:
            fail_entry = {
                "id": rec_id,
                "epd_code": safe_case["epd_code"],
                "fold": fold_name,
                "family_skill": family,
                "predicted_kgco2e": str(pred_val) if pred_val is not None else None,
                "predicted_unit": raw_unit,
                "alternate_indicator_estimate": alt_pred_note,
                "reason": reason,
            }
            if split == "cv":
                fail_entry["expected_kgco2e"] = expected_kgco2e

        rel_err = score_relative_error(
            float(pred_val) if pred_val is not None else None,
            float(expected_kgco2e) if expected_kgco2e is not None else None,
        )
        return {
            "fold": fold_name,
            "id": rec_id,
            "family": family,
            "skill_id": skill.skill_id,
            "skill_tag": f"{skill.version}:{skill.sha256[:12]}",
            "passed": is_pass,
            "conv_used": conv_used,
            "relative_error": rel_err,
            "failure": fail_entry,
        }

    outcomes: list[dict[str, Any]] = []
    max_workers = max(1, int(workers))
    if max_workers == 1 or len(work_items) <= 1:
        for fname, rec_id in work_items:
            outcomes.append(_eval_one(fname, rec_id))
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(_eval_one, fname, rec_id) for fname, rec_id in work_items]
            for fut in as_completed(futures):
                outcomes.append(fut.result())

    # Aggregate deterministically
    fold_counts: dict[str, list[bool]] = {fname: [] for fname in fold_groups}
    family_totals: dict[str, list[bool]] = defaultdict(list)
    skill_hashes: dict[str, str] = {}
    conversions_used = 0
    failures: list[dict[str, Any]] = []

    for out in outcomes:
        fold_counts[out["fold"]].append(bool(out["passed"]))
        if out["family"] != "unknown":
            family_totals[out["family"]].append(bool(out["passed"]))
        if out.get("skill_id"):
            skill_hashes[out["skill_id"]] = out["skill_tag"]
        if out.get("conv_used"):
            conversions_used += 1
        if out.get("failure"):
            failures.append(out["failure"])

    fold_summaries = {
        fname: {
            "total": len(flags),
            "passed": sum(flags),
            "pass_rate": round(sum(flags) / len(flags), 4) if flags else 0.0,
        }
        for fname, flags in fold_counts.items()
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

    pcfbench_summary = summarize_pcfbench_scores(
        [out.get("relative_error") for out in outcomes]
    )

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
        "pcfbench_scoring": pcfbench_summary,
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
