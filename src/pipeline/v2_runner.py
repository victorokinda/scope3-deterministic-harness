"""Lean v2 end-to-end pipeline: Spend baseline -> KIE -> Provenance Judge -> Deterministic Calc."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

from ..calculator.eeio import calculate_spend_baseline, load_eeio_table, match_eeio_factor
from ..calculator.engine import calculate_line
from ..calculator.units import DECIMAL_PRECISION, UnitRegistry, convert_activity, map_unit
from ..exceptions import CalculatorError, calculation_error
from ..extraction.client import (
    DEFAULT_EXTRACTION_MAX_TOKENS,
    StructuredExtractionClient,
    _is_reasoning_model_id,
    extract,
)
from ..extraction.profiles import ExtractionProfile
from ..extraction.skills import (
    KNOWN_EPD_FAMILY_SKILLS,
    ClimateSkill,
    load_skill,
    select_skill,
    select_skill_by_id,
)
from ..ingestion.parsers import (
    LayoutBlock,
    LayoutTable,
    ParsedDocument,
    ParsedPage,
    TableCell,
)
from ..ingestion.pipeline import infer_document_category_with_margin
from ..models.calculation import ActivityInput, SelectedMetric
from ..models.enums import (
    CalculationMethod,
    DocumentCategory,
    EpistemicStatus,
    ExceptionCode,
    ScopeCategory,
    TriageState,
)
from ..models.extraction import EPDExtractionResult
from ..routing.decision_router import (
    DecisionRouter,
    OpenAIDecisionClient,
    analyze_dimensional_gap,
)
from ..store.db import HarnessDB
from ..triage.router import route_case
from ..verification.judge import judge_extraction
from ..verification.validators import HARD_AMBIGUITY_CODES, SoftGrade, ValidationContext

EventCallback = Callable[[str, float, str], None]

GWP_NUMBER_RE = re.compile(
    r"(?:gwp(?:[-_\s]*(?:total|fossil))?|carbon\s*footprint|co2e)[^\d\-]{0,40}(\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RunConfig:
    project_id: str = "default"
    mode: str = "default"
    model_tier: str = "default"
    model_provider: str | None = None
    model_id: str | None = None
    model_version: str | None = None
    api_key_env: str | None = None
    endpoint: str | None = None
    env_file: Path | str = ".env"
    skill_path: Path | None = None
    hitl_threshold: Decimal = Decimal("0.90")
    max_repair_attempts: int = 2
    reporting_year: int = 2022
    workers: int = 6
    enable_chart_vlm: bool = False
    vision_model_id: str | None = None
    vision_endpoint: str | None = None
    enable_decision_router: bool = True
    decision_model_id: str | None = None
    decision_endpoint: str | None = None
    pcf_statistic_policy: str = "headline_95th"
    resume_run_id: str | None = None


def parsed_document_from_db(doc_row: dict[str, Any]) -> ParsedDocument:
    """Rehydrate a ParsedDocument from the SQLite document record."""
    payload = doc_row["parsed"]
    if "pages" in payload and payload["pages"]:
        pages = []
        for p in payload["pages"]:
            blocks = tuple(
                LayoutBlock(
                    block_id=b["block_id"],
                    kind=b["kind"],
                    text=b["text"],
                    page_number=int(b["page_number"]),
                    bbox=tuple(b["bbox"]) if b.get("bbox") else None,
                    confidence=b.get("confidence"),
                )
                for b in p.get("blocks", [])
            )
            tables = tuple(
                LayoutTable(
                    table_id=t["table_id"],
                    page_number=int(t["page_number"]),
                    cells=tuple(
                        TableCell(
                            cell_id=c["cell_id"],
                            text=c["text"],
                            row_index=int(c["row_index"]),
                            column_index=int(c["column_index"]),
                        )
                        for c in t.get("cells", [])
                    ),
                    header_rows=tuple(tuple(r) for r in t.get("header_rows", [])),
                )
                for t in p.get("tables", [])
            )
            pages.append(
                ParsedPage(
                    page_number=int(p["page_number"]),
                    width=str(p.get("width", "612")),
                    height=str(p.get("height", "792")),
                    rotation=int(p.get("rotation", 0)),
                    blocks=blocks,
                    tables=tables,
                )
            )
        derived_tables = tuple(
            LayoutTable(
                table_id=t["table_id"],
                page_number=int(t["page_number"]),
                cells=tuple(
                    TableCell(
                        cell_id=c["cell_id"],
                        text=c["text"],
                        row_index=int(c["row_index"]),
                        column_index=int(c["column_index"]),
                    )
                    for c in t.get("cells", [])
                ),
                header_rows=tuple(tuple(r) for r in t.get("header_rows", [])),
            )
            for t in payload.get("derived_tables", [])
        )
        return ParsedDocument(
            document_id=doc_row["document_id"],
            document_sha256=doc_row["sha256"],
            parser_name=doc_row["parser_name"],
            parser_version=doc_row["parser_version"],
            configuration={},
            pages=tuple(pages),
            derived_tables=derived_tables,
        )
    # Fallback for HTML/XLSX capture
    capture = payload.get("capture", {})
    text = str(capture.get("text", "")) or " ".join(
        str(c.get("displayed_value") or "") for c in capture.get("cells", [])
    )
    return ParsedDocument(
        document_id=doc_row["document_id"],
        document_sha256=doc_row["sha256"],
        parser_name=doc_row["parser_name"],
        parser_version=doc_row["parser_version"],
        configuration={},
        pages=(ParsedPage(1, "612", "792", 0, (LayoutBlock("b-1", "text", text or "empty", 1),)),),
    )


class HeuristicOfflineClient:
    """Deterministic zero-network extraction client for offline smoke tests & baseline demos."""

    def __init__(self, doc_row: dict[str, Any]) -> None:
        self.doc_row = doc_row

    def extract(self, *, request: dict[str, Any], system_prompt: str) -> dict[str, Any]:
        _ = system_prompt
        parsed = parsed_document_from_db(self.doc_row)
        category = self.doc_row["category"]
        first_block = parsed.pages[0].blocks[0] if parsed.pages and parsed.pages[0].blocks else None
        full_text = "\n".join(b.text for p in parsed.pages for b in p.blocks)
        table_text = "\n".join(c.text for p in parsed.pages for t in p.tables for c in t.cells)
        combined = f"{full_text}\n{table_text}"

        match = GWP_NUMBER_RE.search(combined)
        raw_val = match.group(1).replace(",", ".") if match else None
        # Find the exact block/page containing the number for grounded citation
        cite_page = 1
        cite_elem = first_block.block_id if first_block else "b-1"
        cite_excerpt = first_block.text[:160] if first_block else self.doc_row["filename"]
        if raw_val:
            for p in parsed.pages:
                for b in p.blocks:
                    if raw_val in b.text:
                        cite_page = p.page_number
                        cite_elem = b.block_id
                        cite_excerpt = b.text[:160]
                        break

        # Detect declared unit hint from text (check explicit physical units before piece)
        lower = combined.casefold()
        if "m3" in lower or "m^3" in lower or "m³" in lower or "cubic meter" in lower:
            du_unit, du_raw = "m^3", "1 m3"
        elif "m2" in lower or "m^2" in lower or "m²" in lower or "square meter" in lower:
            du_unit, du_raw = "m^2", "1 m2"
        elif "tonne" in lower or "metric ton" in lower or "1 t " in lower:
            du_unit, du_raw = "metric_ton", "1 metric_ton"
        elif "1 kg" in lower or "/kg" in lower or "per kg" in lower:
            du_unit, du_raw = "kg", "1 kg"
        elif category == "it_equipment_pcf" or "piece" in lower or "1 server" in lower:
            du_unit, du_raw = "piece", "1 piece"
        else:
            du_unit, du_raw = "kg", "1 kg"

        citations = [
            {
                "citation_id": "cit-1",
                "document_id": self.doc_row["document_id"],
                "document_sha256": self.doc_row["sha256"],
                "source_artifact_id": f"db-{self.doc_row['sha256'][:12]}",
                "page_number": cite_page,
                "element_id": cite_elem,
                "text_excerpt": cite_excerpt or self.doc_row["filename"],
            }
        ]
        lifecycle_values = []
        uncertainties = []
        if raw_val:
            lifecycle_values.append(
                {
                    "value_id": "val-1",
                    "indicator_raw": "GWP-total",
                    "indicator_canonical": "GWP-total",
                    "module_raw": "A1-A3",
                    "module_canonical": "A1-A3",
                    "value_raw": raw_val,
                    "value": raw_val,
                    "unit_raw": f"kg CO2e/{du_unit}",
                    "unit_canonical": f"kg_CO2e/{du_unit}",
                    "product_variant_id": "var-1",
                    "scenario_id": "scen-1",
                    "reported_method": "EN 15804+A2"
                    if category != DocumentCategory.IT_EQUIPMENT_PCF.value
                    else "PCF cradle-to-gate",
                    "boundary_raw": "cradle_to_gate",
                    "citation_ids": ["cit-1"],
                    "mapping_status": "mapped",
                    "epistemic_status": EpistemicStatus.REPORTED.value,
                }
            )
        else:
            uncertainties.append(
                {
                    "code": "NO_GWP_DETECTED_OFFLINE",
                    "severity": "high",
                    "message": "Offline heuristic could not locate a GWP value; run with an LLM provider or review in HITL.",
                    "affected_field_paths": ["/lifecycle_values"],
                    "citation_ids": ["cit-1"],
                }
            )
        return {
            "report_title": self.doc_row["filename"],
            "manufacturer": "Unknown (offline)",
            "product_variants": [
                {
                    "variant_id": "var-1",
                    "product_name_raw": Path(self.doc_row["filename"]).stem,
                    "citation_ids": ["cit-1"],
                }
            ],
            "declared_units": [
                {
                    "raw_text": du_raw,
                    "quantity_raw": "1",
                    "quantity": "1",
                    "canonical_unit": du_unit,
                    "unit_mapping_status": "mapped",
                    "functional_or_declared": "declared",
                    "epistemic_status": EpistemicStatus.REPORTED.value,
                    "citation_ids": ["cit-1"],
                }
            ],
            "conversion_properties": [],
            "lifecycle_values": lifecycle_values,
            "citations": citations,
            "uncertainties": uncertainties,
            "composite_confidence": "0.95" if raw_val else "0.40",
            "validation_status": "needs_review",
        }


def _resolve_skill(category: str, skill_path: Path | None) -> ClimateSkill:
    if skill_path is not None and skill_path.is_file():
        return load_skill(skill_path)
    cat_clean = (category or "").strip()
    if cat_clean == DocumentCategory.IT_EQUIPMENT_PCF.value:
        return select_skill(DocumentCategory.IT_EQUIPMENT_PCF)
    if cat_clean in KNOWN_EPD_FAMILY_SKILLS:
        return select_skill_by_id(cat_clean)
    return select_skill(DocumentCategory.CONSTRUCTION_EPD)


_BENIGN_UNCERTAINTY_CODES = frozenset(
    {
        "CITATION_QUARANTINED",
        "CONVERSION_PROPERTY_QUARANTINED",
        "LIFECYCLE_CLAIM_QUARANTINED",
        "CHART_NOT_EXTRACTED",
        "CONVERSION_PROPERTY_ABSENT",
    }
)
_BOUNDARY_NOTE_CODES = frozenset(
    {
        "CRADLE_TO_GRAVE_TOTAL",
        "CRADLE_TO_GRAVE_ONLY",
        "SCOPE3_CAT1_BOUNDARY_MISMATCH",
        "NON_CRADLE_TO_GATE_BOUNDARY",
        "BOUNDARY_OR_PURPOSE_UNSPECIFIED",
        "GWP_FOSSIL_UNAVAILABLE",
        "GWP_GHG_UNAVAILABLE_WITHOUT_FALLBACK",
        "DECLARED_UNIT_UNSPECIFIED",
        "DECLARED_UNIT_NOT_EXPLICIT",
        "DECLARED_UNIT_IMPLICIT",
        "DECLARED_UNIT_INFERRED",
        "DECLARED_UNIT_QUANTITY_AMBIGUOUS",
        "NO_CRADLE_TO_GATE_ABSOLUTE",
        "MANUFACTURING_ABSOLUTE_NOT_REPORTED",
        "TOTAL_LIFECYCLE_ONLY",
        "FULL_LIFECYCLE_ONLY",
        "VALUE_IS_95TH_PERCENTILE",
        "MANUFACTURING_STAGE_FROM_SENSITIVITY_TABLE",
        "VARIANT_SCOPE_INFERRED",
    }
)
_HARD_AMBIGUITY_CODES = frozenset(
    {
        "AMBIGUOUS_VARIANT",
        "AMBIGUOUS_SCENARIO",
        "BOUNDARY_UNCLEAR",
        "INDICATOR_UNCLEAR",
        "UNIT_UNPARSEABLE",
        "NUMBER_FORMAT_AMBIGUOUS",
        "TABLE_CELL_LINK_UNCERTAIN",
        "CONFLICTING_VALUES",
        "LOW_CONFIDENCE",
    }
)
_PERCENT_UNIT_TOKENS = frozenset({"%", "percent", "percentage", "pct", "share"})


def _is_percentage_claim(claim: Any) -> bool:
    u_canon = str(getattr(claim, "unit_canonical", "") or "").strip().casefold()
    u_raw = str(getattr(claim, "unit_raw", "") or "").strip().casefold()
    return (
        u_canon in _PERCENT_UNIT_TOKENS
        or u_raw in _PERCENT_UNIT_TOKENS
        or u_canon.endswith("%")
        or u_raw.endswith("%")
    )


_EMISSIONS_UNIT_TOKENS = frozenset(
    {
        "kg_co2e",
        "g_co2e",
        "metric_ton_co2e",
        "kg co2e",
        "kgco2e",
        "g co2e",
        "t co2e",
    }
)
_PCT_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_NON_MFG_SLICE_KEYWORDS = (
    "use",
    "hardware use",
    "product use",
    "in-use",
    "transport",
    "transportation",
    "distribution",
    "shipping",
    "eol",
    "end of life",
    "end-of-life",
    "disposal",
    "recycling",
    "renewable energy emissions",
)
_EXPLICIT_MFG_SLICE_KEYWORDS = (
    "manufacturing",
    "manufacture",
    "production",
    "materials",
    "raw material",
    "fabrication",
    "assembly",
)


def _extract_deterministic_manufacturing_share(
    chart_findings: list[dict[str, Any]] | None,
) -> dict[str, Any] | None:
    """Deterministically sum VLM-transcribed manufacturing/production % slices (zero LLM math)."""
    if not chart_findings:
        return None
    for finding in chart_findings:
        if finding.get("status") != "extracted":
            continue
        pno = int(finding.get("page_number") or 1)
        vlm_model = str(finding.get("model") or "vlm")
        for chart in finding.get("charts") or []:
            if not isinstance(chart, dict):
                continue
            series = chart.get("series") or []
            if len(series) < 2:
                continue
            parsed_slices: list[tuple[str, Decimal]] = []
            for entry in series:
                if not isinstance(entry, dict):
                    continue
                label = str(entry.get("label") or "").strip()
                raw_pct = str(entry.get("percentage") or entry.get("value") or "").strip()
                if not label or not raw_pct:
                    continue
                if raw_pct.startswith("<"):
                    # E.g. "<1%" for minor EoL slice
                    parsed_slices.append((label, Decimal("0")))
                    continue
                m = _PCT_TOKEN_RE.search(raw_pct)
                if m:
                    parsed_slices.append((label, Decimal(m.group(1))))
            if len(parsed_slices) < 2:
                continue
            total_pct = sum((val for _, val in parsed_slices), Decimal("0"))
            if not (Decimal("95") <= total_pct <= Decimal("105")):
                continue

            has_lifecycle_anchor = any(
                any(
                    k in lbl.casefold()
                    for k in ("use", "transport", "eol", "end of life", "end-of-life")
                )
                for lbl, _ in parsed_slices
            )
            if not has_lifecycle_anchor:
                continue

            explicit_mfg: list[tuple[str, Decimal]] = []
            component_mfg: list[tuple[str, Decimal]] = []
            excluded: list[tuple[str, Decimal]] = []
            for lbl, val in parsed_slices:
                low = lbl.casefold()
                is_non_mfg = any(k in low for k in _NON_MFG_SLICE_KEYWORDS)
                is_explicit_mfg = any(k in low for k in _EXPLICIT_MFG_SLICE_KEYWORDS)
                if is_explicit_mfg and not is_non_mfg:
                    explicit_mfg.append((lbl, val))
                elif is_non_mfg:
                    excluded.append((lbl, val))
                else:
                    component_mfg.append((lbl, val))

            # If chart has explicit lifecycle buckets (e.g. Dell "1. Manufacturing" or Apple "Production: ..."),
            # sum explicit manufacturing slices; if component-level PAIA chart (e.g. Lenovo Mainboard+HDD+Assembly),
            # include both explicit assembly/manufacturing and component slices.
            chosen = explicit_mfg + component_mfg
            mfg_pct = sum((val for _, val in chosen), Decimal("0"))
            if Decimal("0") < mfg_pct <= Decimal("100"):
                return {
                    "manufacturing_share_pct": mfg_pct,
                    "total_chart_pct": total_pct,
                    "included_slices": [
                        {"label": lbl, "pct": str(val)} for lbl, val in chosen if val > 0
                    ],
                    "excluded_slices": [
                        {"label": lbl, "pct": str(val)} for lbl, val in excluded if val > 0
                    ],
                    "chart_title": str(chart.get("title") or "Lifecycle pie chart"),
                    "page_number": pno,
                    "vlm_model": vlm_model,
                }
    return None


def _select_cradle_to_grave_total_claim(
    extraction: EPDExtractionResult,
) -> tuple[Decimal, Any, tuple[str, ...]] | None:
    """Select grounded cradle-to-grave / total lifecycle GWP claim for deterministic chart-share scaling."""
    numeric_claims = [
        c
        for c in extraction.lifecycle_values
        if c.value is not None and c.value > 0 and not _is_percentage_claim(c)
    ]
    if not numeric_claims:
        return None
    for claim in numeric_claims:
        bucket = _v2_module_bucket(claim, allow_manufacturing=False)
        mod_low = f"{claim.module_raw or ''} {claim.module_canonical or ''}".casefold()
        if bucket == "OUT_OF_GATE" or any(
            k in mod_low for k in ("total", "full", "life cycle", "lifecycle", "cradle", "a1-c")
        ):
            return claim.value, claim, tuple(claim.citation_ids)
    return None


_NON_RETRYABLE_UNCERTAINTY_PREFIXES = (
    "CRADLE_TO_GRAVE",
    "SCOPE3_CAT1_BOUNDARY",
    "NON_CRADLE_TO_GATE",
    "AMBIGUOUS_VARIANT",
    "AMBIGUOUS_SCENARIO",
    "CHART_ONLY",
    "MANUFACTURING_NOT_REPORTED",
    "NO_A1_A3",
)
_DIM_3D_PREFIX_SHEET_RE = re.compile(
    r"^(\d+(?:\.\d+)?|\d+\s*/\s*\d+)\s*"
    r"(mm|millimeter|millimeters|millimetre|millimetres|cm|centimeter|centimeters|"
    r"m|meter|meters|metre|metres|in|inch|inches|ft|foot|feet)\s+"
    r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*"
    r"(ft|feet|foot|in|inch|inches|m|meter|meters|metre|metres|mm|cm)\s+"
    r"(?:sheet|sheets|panel|panels|board|boards|tile|tiles|plate|plates|slab|slabs)$",
    re.IGNORECASE,
)
_DIM_3D_TRIPLE_SHEET_RE = re.compile(
    r"^(\d+(?:\.\d+)?)\s*"
    r"(mm|cm|m|in|ft)?\s*[x×]\s*(\d+(?:\.\d+)?)\s*"
    r"(mm|cm|m|in|ft)?\s*[x×]\s*(\d+(?:\.\d+)?)\s*"
    r"(mm|millimeter|millimeters|cm|m|meter|meters|in|inch|inches|ft|foot|feet)\s+"
    r"(?:sheet|sheets|panel|panels|board|boards|tile|tiles|plate|plates|slab|slabs)$",
    re.IGNORECASE,
)
_DIM_SHEET_RE = re.compile(
    r"^(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*"
    r"(ft|feet|foot|in|inch|inches|m|meter|meters|mm|cm)\s+"
    r"(?:sheet|sheets|panel|panels|board|boards|tile|tiles|plate|plates|roll|rolls)$",
    re.IGNORECASE,
)
_PACKAGED_UNIT_RE = re.compile(
    r"^(\d+(?:\.\d+)?)\s*"
    r"(lb|lbs|pound|pounds|kg|kilogram|kilograms|g|gram|grams|"
    r"metric\s*ton|tonne|tonnes|"
    r"sq\s*ft|square\s*feet|square\s*foot|ft2|ft\^2|m2|m\^2|m²|sq\s*m|"
    r"gal|gallon|gallons|us\s*gal|us\s*gallon|l|liter|liters|litre|litres|"
    r"ft3|ft\^3|yd3|yd\^3|cubic\s*yard|cubic\s*yards|m3|m\^3|m³|"
    r"ft|linear\s*foot|linear\s*feet|m|linear\s*meter|linear\s*meters)\s+"
    r"(?:bag|bags|pail|pails|kit|kits|roll|rolls|bucket|buckets|drum|drums|"
    r"box|boxes|pack|packs|carton|cartons|can|cans|bottle|bottles|tub|tubs|"
    r"sack|sacks|case|cases|bundle|bundles|sheet|sheets|panel|panels|"
    r"spool|spools|coil|coils|bale|bales|pallet|pallets|container|containers|"
    r"tote|totes|cylinder|cylinders|jar|jars)$",
    re.IGNORECASE,
)
_DENOM_MULT_RE = re.compile(r"^(\d+(?:[.,]\d+)?)\s*[_\s]+(.+)$")


def _parse_numeric_or_fraction(token: str) -> Decimal:
    cleaned = token.strip()
    if "/" in cleaned:
        num_s, den_s = cleaned.split("/", 1)
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            return Decimal(num_s.strip()) / Decimal(den_s.strip())
    return Decimal(cleaned)


def _parse_packaged_purchase_unit(
    qty: Decimal, unit_raw: str
) -> tuple[Decimal, str, dict[str, str]]:
    """Deterministically unpack packaged purchase units (e.g. '50 lb bag', '4x8 ft sheet', '19mm 4x8 ft sheet')."""
    cleaned = " ".join(unit_raw.strip().split())
    dim3_prefix = _DIM_3D_PREFIX_SHEET_RE.match(cleaned)
    if dim3_prefix:
        t_val = _parse_numeric_or_fraction(dim3_prefix.group(1))
        t_unit = dim3_prefix.group(2)
        w_val = Decimal(dim3_prefix.group(3))
        h_val = Decimal(dim3_prefix.group(4))
        wh_unit = dim3_prefix.group(5)
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            t_m = convert_activity(t_val, t_unit, "linear_meter")
            w_m = convert_activity(w_val, wh_unit, "linear_meter")
            h_m = convert_activity(h_val, wh_unit, "linear_meter")
            vol_m3 = t_m * w_m * h_m
            eff_qty = qty * vol_m3
        return (
            eff_qty,
            "m^3",
            {
                "packaged_unit_raw": unit_raw,
                "package_multiplier": str(vol_m3),
                "unpacked_unit": "m^3",
                "original_quantity": str(qty),
            },
        )

    dim3_triple = _DIM_3D_TRIPLE_SHEET_RE.match(cleaned)
    if dim3_triple:
        d1 = Decimal(dim3_triple.group(1))
        u1 = dim3_triple.group(2)
        d2 = Decimal(dim3_triple.group(3))
        u2 = dim3_triple.group(4)
        d3 = Decimal(dim3_triple.group(5))
        u3 = dim3_triple.group(6)
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            m1 = convert_activity(d1, u1 or u3, "linear_meter")
            m2 = convert_activity(d2, u2 or u3, "linear_meter")
            m3 = convert_activity(d3, u3, "linear_meter")
            vol_m3 = m1 * m2 * m3
            eff_qty = qty * vol_m3
        return (
            eff_qty,
            "m^3",
            {
                "packaged_unit_raw": unit_raw,
                "package_multiplier": str(vol_m3),
                "unpacked_unit": "m^3",
                "original_quantity": str(qty),
            },
        )

    dim_match = _DIM_SHEET_RE.match(cleaned)
    if dim_match:
        w = Decimal(dim_match.group(1))
        h = Decimal(dim_match.group(2))
        dim_unit = dim_match.group(3).casefold()
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            if dim_unit in {"ft", "feet", "foot"}:
                area = w * h
                out_unit = "ft^2"
            elif dim_unit in {"in", "inch", "inches"}:
                area = (w * h) / Decimal("144")
                out_unit = "ft^2"
            elif dim_unit in {"m", "meter", "meters"}:
                area = w * h
                out_unit = "m^2"
            elif dim_unit == "cm":
                area = (w * h) / Decimal("10000")
                out_unit = "m^2"
            else:
                area = (w * h) / Decimal("1000000")
                out_unit = "m^2"
            eff_qty = qty * area
        return (
            eff_qty,
            out_unit,
            {
                "packaged_unit_raw": unit_raw,
                "package_multiplier": str(area),
                "unpacked_unit": out_unit,
                "original_quantity": str(qty),
            },
        )

    pkg_match = _PACKAGED_UNIT_RE.match(cleaned)
    if pkg_match:
        mult = Decimal(pkg_match.group(1))
        inner_unit = " ".join(pkg_match.group(2).strip().split())
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            eff_qty = qty * mult
        return (
            eff_qty,
            inner_unit,
            {
                "packaged_unit_raw": unit_raw,
                "package_multiplier": str(mult),
                "unpacked_unit": inner_unit,
                "original_quantity": str(qty),
            },
        )

    return qty, unit_raw, {}


def _classify_v2_module(text: str, *, allow_manufacturing: bool = False) -> str | None:
    raw = text.casefold().strip()
    if not raw:
        return None
    compact = raw.replace("–", "-").replace("—", "-").replace("−", "-").replace(" ", "")
    if (
        any(
            tok in compact
            for tok in (
                "cradle-to-grave",
                "cradle_to_grave",
                "cradletograve",
                "downstream",
                "usephase",
                "end-of-life",
                "endoflife",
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
        or compact == "d"
    ):
        return "OUT_OF_GATE"
    if any(
        k in compact
        for k in (
            "a1-a3",
            "a1-3",
            "a1a2a3",
            "a1_a3",
            "a1/a2/a3",
            "a1,a2,a3",
            "a1+a2+a3",
            "a1-a2-a3",
            "cradle-to-gate",
            "cradle_to_gate",
            "cradletogate",
            "upstream+core",
        )
    ):
        return "A1-A3"
    if allow_manufacturing and any(
        k in raw for k in ("manufacturing", "production", "product stage")
    ):
        return "A1-A3"
    # Check explicit EN 15804 module tokens (A1 / A2 / A3) BEFORE generic 'upstream' / 'core' words
    # so combined labels like 'Core A2' map to A2 rather than being shadowed by 'core' -> A3.
    has_tok_a1 = bool(re.search(r"\ba1\b", raw)) or compact == "a1"
    has_tok_a2 = bool(re.search(r"\ba2\b", raw)) or compact == "a2" or "/a2" in compact
    has_tok_a3 = bool(re.search(r"\ba3\b", raw)) or compact == "a3" or "/a3" in compact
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


def _v2_module_bucket(claim: Any, *, allow_manufacturing: bool = False) -> str:
    from_raw = _classify_v2_module(
        str(claim.module_raw or ""), allow_manufacturing=allow_manufacturing
    )
    if from_raw is not None:
        return from_raw
    from_canon = _classify_v2_module(
        str(claim.module_canonical or ""), allow_manufacturing=allow_manufacturing
    )
    if from_canon is not None:
        return from_canon
    return "OTHER"


def _v2_indicator_bucket(claim: Any) -> str:
    ind = f"{claim.indicator_canonical} {claim.indicator_raw}".casefold()
    if "fossil" in ind:
        return "GWP-fossil"
    if "biogenic" in ind:
        return "GWP-biogenic"
    if "luluc" in ind or "land use" in ind:
        return "GWP-luluc"
    if "ghg" in ind:
        return "GWP-GHG"
    if "total" in ind or "gwp" in ind or "climate" in ind or "carbon" in ind:
        return "GWP-total"
    return "OTHER"


def _normalize_gwp_numerator(unit_str: str, unit_raw: str | None = None) -> str:
    if "/" in unit_str:
        num, den = unit_str.split("/", 1)
    else:
        num, den = unit_str, ""

    raw_head = (unit_raw or "").split("/", 1)[0].strip().casefold()
    if raw_head:
        if re.search(r"(?:^|\b)g\s*(?:co2|co₂)", raw_head) and "kg" not in raw_head:
            return f"g_CO2e/{den.strip()}" if den else "g_CO2e"
        if (
            re.search(r"(?:^|\b)(?:t|tonne|metric[\s_]*ton)\s*(?:co2|co₂)", raw_head)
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


def _detect_ambiguous_multi_variant_claims(
    extraction: EPDExtractionResult,
    category: str = "construction_epd",
) -> int:
    """Return distinct value count (>1) when an extraction lists multiple unresolved A1-A3 variants."""
    allow_mfg = category == "it_equipment_pcf"
    by_ind: dict[str, set[Decimal]] = defaultdict(set)
    for c in extraction.lifecycle_values:
        if c.value is None or _is_percentage_claim(c):
            continue
        if _v2_module_bucket(c, allow_manufacturing=allow_mfg) == "A1-A3":
            by_ind[_v2_indicator_bucket(c)].add(c.value)
    for ind_name in ("GWP-total", "GWP-fossil", "GWP-GHG", "OTHER"):
        vals = by_ind.get(ind_name)
        if vals and len(vals) > 1:
            return len(vals)
    return 0


def _select_cradle_to_gate_claim(
    extraction: EPDExtractionResult,
    category: str = "construction_epd",
) -> tuple[Decimal, Any, tuple[str, ...], tuple[str, ...]] | None:
    """Select grounded cradle-to-gate A1-A3 claim (or deterministically sum A1+A2+A3 / Upstream+Core)."""
    allow_mfg = category == "it_equipment_pcf"
    citations_by_id = {c.citation_id: c for c in extraction.citations}
    numeric_claims = [
        c
        for c in extraction.lifecycle_values
        if c.value is not None and not _is_percentage_claim(c)
    ]
    if not numeric_claims:
        return None

    grouped: dict[str, list[Any]] = defaultdict(list)
    for c in numeric_claims:
        grouped[_v2_indicator_bucket(c)].append(c)

    resolved_by_ind: dict[str, tuple[Decimal, Any, tuple[str, ...], tuple[str, ...]]] = {}
    for ind_name in ("GWP-total", "GWP-fossil", "GWP-GHG", "OTHER"):
        claims = grouped.get(ind_name, [])
        gate_claims = [
            c
            for c in claims
            if _v2_module_bucket(c, allow_manufacturing=allow_mfg) in {"A1-A3", "A1", "A2", "A3"}
        ]
        if not gate_claims:
            continue

        by_page: dict[int, list[Any]] = defaultdict(list)
        for c in gate_claims:
            pno = 0
            for cid in c.citation_ids:
                cit = citations_by_id.get(cid)
                if cit is not None and cit.page_number is not None:
                    pno = int(cit.page_number)
                    break
            by_page[pno].append(c)

        def _page_score(items: list[Any]) -> tuple[int, int]:
            buckets = {_v2_module_bucket(c, allow_manufacturing=allow_mfg) for c in items}
            return (1 if "A1-A3" in buckets else 0, len(buckets & {"A1", "A2", "A3"}))

        best_claims = max(
            sorted(by_page.items(), key=lambda kv: kv[0]),
            key=lambda kv: _page_score(kv[1]),
        )[1]
        by_bucket_list: dict[str, list[Any]] = defaultdict(list)
        seen_subkeys: set[tuple[str, str]] = set()
        bare_stage_labels = frozenset(
            {"a1", "a2", "a3", "upstream", "core", "upstream a1", "core a2", "core a3"}
        )
        primary_variant_id = next(
            (
                str(getattr(c, "product_variant_id", "") or "")
                for c in best_claims
                if getattr(c, "product_variant_id", None)
            ),
            "",
        )
        for c in best_claims:
            b = _v2_module_bucket(c, allow_manufacturing=allow_mfg)
            if b in {"A1", "A2", "A3"}:
                c_var = str(getattr(c, "product_variant_id", "") or "")
                if primary_variant_id and c_var and c_var != primary_variant_id:
                    continue
                sub_label = " ".join(
                    str(c.module_raw or c.module_canonical or "").casefold().split()
                )
                is_distinct_named_subcol = bool(
                    sub_label and sub_label not in bare_stage_labels
                )
                if category == "food_beverages" or is_distinct_named_subcol:
                    key = (b, sub_label)
                    if key in seen_subkeys:
                        continue
                    seen_subkeys.add(key)
                    by_bucket_list[b].append(c)
                elif b not in by_bucket_list:
                    by_bucket_list[b].append(c)
            elif b not in by_bucket_list:
                by_bucket_list[b].append(c)

        if "A1-A3" in by_bucket_list:
            c = by_bucket_list["A1-A3"][0]
            resolved_by_ind[ind_name] = (c.value, c, ("A1-A3",), tuple(c.citation_ids))
            continue

        parts: list[Any] = []
        mods_list: list[str] = []
        for k in ("A1", "A2", "A3"):
            if k in by_bucket_list:
                parts.extend(by_bucket_list[k])
                mods_list.append(k)
        mods = tuple(mods_list)
        if len(parts) >= 2:
            with localcontext() as ctx:
                ctx.prec = DECIMAL_PRECISION
                total = sum((p.value for p in parts), Decimal("0"))
            all_cids = tuple(dict.fromkeys(cid for p in parts for cid in p.citation_ids))
            resolved_by_ind[ind_name] = (total, parts[0], mods, all_cids)

    # GHG Protocol Scope 3 gross-emissions guard: if GWP-total is negative due to biogenic
    # carbon sequestration in timber/bio-based EPDs, prefer grounded nonnegative GWP-fossil/GWP-GHG.
    if "GWP-total" in resolved_by_ind and resolved_by_ind["GWP-total"][0] < 0:
        for alt_ind in ("GWP-fossil", "GWP-GHG"):
            if alt_ind in resolved_by_ind and resolved_by_ind[alt_ind][0] >= 0:
                return resolved_by_ind[alt_ind]

    for ind_name in ("GWP-total", "GWP-fossil", "GWP-GHG", "OTHER"):
        if ind_name in resolved_by_ind:
            return resolved_by_ind[ind_name]

    return None


def _resolve_factor_unit_and_scale(
    rep_claim: Any,
    agg_value: Decimal,
    extraction: EPDExtractionResult,
    *,
    category: str = "construction_epd",
) -> tuple[Decimal, str, Decimal]:
    """Compose bare CO2e units with declared_units and deterministically normalize declared quantities."""
    unit_str = _normalize_gwp_numerator(
        (rep_claim.unit_canonical or rep_claim.unit_raw or "").strip(),
        unit_raw=rep_claim.unit_raw,
    )
    declared_qty = Decimal("1")

    du = next(
        (
            u
            for u in extraction.declared_units
            if str(u.canonical_unit or "").strip()
            and str(u.canonical_unit or "").strip().casefold() != "unknown"
            and str(u.canonical_unit or "").strip().casefold() not in _EMISSIONS_UNIT_TOKENS
        ),
        None,
    )

    if "/" not in unit_str and du is not None:
        du_unit = str(du.canonical_unit).strip()
        unit_str = f"{unit_str}/{du_unit}"
        if du.quantity is not None and du.quantity > 0:
            declared_qty = du.quantity
    elif "/" not in unit_str and category == "it_equipment_pcf" and unit_str:
        # IT equipment PCFs/PERs report emissions per single device/product configuration.
        unit_str = f"{unit_str}/piece"
    elif "/" not in unit_str and unit_str:
        # Fallback for European EPDs stating "mass per declared unit: X kg / m3" where the LLM
        # marked declared_units.canonical_unit="unknown" but captured density in conversion_properties.
        has_du_density_cue = any(
            "declared unit" in str(u.raw_text or "").casefold() for u in extraction.declared_units
        )
        if has_du_density_cue:
            inferred_prop = next(
                (
                    p
                    for p in extraction.conversion_properties
                    if p.denominator_unit
                    and str(p.denominator_unit).strip() in {"m^3", "m^2", "piece", "linear_meter"}
                ),
                None,
            )
            if inferred_prop is not None:
                unit_str = f"{unit_str}/{str(inferred_prop.denominator_unit).strip()}"
    elif "/" in unit_str:
        num_part, den_part = unit_str.split("/", 1)
        den_clean = den_part.strip()
        mult_m = _DENOM_MULT_RE.match(den_clean)
        if mult_m:
            mult_val = Decimal(mult_m.group(1).replace(",", "."))
            if mult_val > 0:
                declared_qty = mult_val
                den_clean = mult_m.group(2).strip()
                unit_str = f"{num_part.strip()}/{den_clean}"
        if (
            declared_qty == Decimal("1")
            and du is not None
            and du.quantity is not None
            and du.quantity > 1
        ):
            try:
                if map_unit(den_clean).canonical == map_unit(str(du.canonical_unit)).canonical:
                    raw_u = str(rep_claim.unit_raw or "")
                    q_tok = str(du.quantity_raw or du.quantity).strip()
                    if "/" not in raw_u or (q_tok and q_tok in raw_u):
                        declared_qty = du.quantity
            except CalculatorError:
                pass

    if declared_qty != Decimal("1") and declared_qty > 0:
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            scaled_val = agg_value / declared_qty
    else:
        scaled_val = agg_value

    return scaled_val, unit_str, declared_qty


@dataclass(frozen=True)
class ProvenanceAssessment:
    """Decoupled two-tier provenance & quality assessment (Hard Cat. 1 gates + Soft theta grades)."""

    hard_passed: bool
    has_valid_gate: bool
    has_unique_grounded_claim: bool
    facts: dict[str, bool]
    soft_grades: dict[str, SoftGrade]
    soft_gates: frozenset[str]
    gate_messages: dict[str, str]
    hard_issues: tuple[str, ...]
    soft_notes: tuple[str, ...]


def _assess_provenance(
    extraction: EPDExtractionResult,
    category: str = "construction_epd",
    chart_findings: list[dict[str, Any]] | None = None,
) -> ProvenanceAssessment:
    """Evaluate extraction provenance along decoupled M/B/F dimensions without mega-bundling."""
    hard_issues: list[str] = []
    soft_notes: list[str] = []
    soft_grades: dict[str, SoftGrade] = {}
    soft_gates: set[str] = {"table_cell_linkage"}
    gate_messages: dict[str, str] = {}

    if not extraction.document_sha256:
        hard_issues.append("Missing document SHA-256")
    if not extraction.citations:
        hard_issues.append("Missing source citations")

    multi_variant_count = _detect_ambiguous_multi_variant_claims(extraction, category=category)
    if multi_variant_count > 1:
        hard_issues.append(
            f"Ambiguous multi-variant EPD/PCF: {multi_variant_count} distinct A1-A3 GWP values extracted without single-product selection"
        )

    selected = _select_cradle_to_gate_claim(extraction, category=category)
    chart_share = (
        _extract_deterministic_manufacturing_share(chart_findings)
        if category == "it_equipment_pcf" and selected is None
        else None
    )
    c2g_total = _select_cradle_to_grave_total_claim(extraction) if chart_share is not None else None
    is_chart_derived = selected is None and chart_share is not None and c2g_total is not None
    has_valid_gate = selected is not None or is_chart_derived

    has_claim_citations = False
    has_factor_unit = False
    resolved_unit = ""
    selected_cids: tuple[str, ...] = ()

    if not extraction.lifecycle_values:
        hard_issues.append("No lifecycle GWP claim extracted")
    elif not has_valid_gate:
        mods = sorted(
            {
                str(c.module_canonical or c.module_raw or "unknown")
                for c in extraction.lifecycle_values
            }
        )
        if all(c.value is None for c in extraction.lifecycle_values):
            hard_issues.append("Extracted GWP claim has no numeric value (MND/INA or missing)")
        else:
            hard_issues.append(f"Module boundary '{', '.join(mods)}' is not cradle-to-gate A1-A3")
    else:
        if selected is not None:
            agg_value, rep_claim, _mods, selected_cids = selected
        else:
            assert c2g_total is not None
            agg_value, rep_claim, selected_cids = c2g_total
        has_claim_citations = bool(selected_cids)
        if not has_claim_citations:
            hard_issues.append("GWP claim lacks citation link")
        _scaled, resolved_unit, _dq = _resolve_factor_unit_and_scale(
            rep_claim, agg_value, extraction, category=category
        )
        if not resolved_unit:
            hard_issues.append("Missing canonical factor unit")
        elif "/" not in resolved_unit:
            hard_issues.append(
                f"Factor unit '{resolved_unit}' lacks denominator and no declared unit was extracted"
            )
        else:
            has_factor_unit = True

    has_unique_grounded_claim = (
        has_valid_gate
        and has_claim_citations
        and has_factor_unit
        and multi_variant_count <= 1
        and bool(extraction.citations)
    )

    # 1. B_CLAIM_SUPPORT (claim_support): direct verbatim A1-A3 vs VLM chart-derived share
    if selected is not None and has_claim_citations:
        claim_support_ok = True
        soft_grades["claim_support"] = "pass"
        soft_gates.add("claim_support")
    elif is_chart_derived and has_claim_citations:
        assert chart_share is not None
        claim_support_ok = True
        soft_grades["claim_support"] = "partial"
        soft_gates.add("claim_support")
        note = (
            f"Cradle-to-gate factor derived deterministically from VLM chart share "
            f"({chart_share['manufacturing_share_pct']}% of cradle-to-grave total)."
        )
        gate_messages["claim_support"] = note
        soft_notes.append(note)
    else:
        claim_support_ok = False
        gate_messages["claim_support"] = (
            "No grounded cradle-to-gate claim or valid chart-derived manufacturing share."
        )

    # 2. B_BOUNDARY_UNIT (method_indicator_boundary): hard Cat. 1 gate
    boundary_unit_ok = has_valid_gate and has_factor_unit
    if not boundary_unit_ok:
        gate_messages["method_indicator_boundary"] = (
            "Missing cradle-to-gate boundary or canonical denominator unit."
        )

    # 3. F_COVERAGE (lifecycle_completeness): hard Cat. 1 gate
    lifecycle_ok = bool(extraction.lifecycle_values) and has_valid_gate
    if not lifecycle_ok:
        gate_messages["lifecycle_completeness"] = (
            "Lifecycle GWP coverage is missing or lacks a numeric cradle-to-gate path."
        )

    # 4. B_VARIANT_SCENARIO (product_variant): deterministic multi-variant + severity-graded AMBIGUOUS_VARIANT
    variant_uncs = [
        u
        for u in extraction.uncertainties
        if str(u.code or "").strip().upper() == "AMBIGUOUS_VARIANT"
    ]
    hard_variant_uncs = [
        u for u in variant_uncs if str(u.severity or "high").strip().casefold() != "low"
    ]
    low_variant_uncs = [
        u for u in variant_uncs if str(u.severity or "high").strip().casefold() == "low"
    ]
    has_product_identity = bool(extraction.product_variants or extraction.report_title)
    if multi_variant_count > 1 or not has_product_identity or hard_variant_uncs:
        product_variant_ok = False
        for u in hard_variant_uncs:
            hard_issues.append(f"Uncertainty ({u.code}): {u.message}")
        gate_messages["product_variant"] = (
            "Product variant is missing or unambiguously conflicted across multiple A1-A3 claims."
        )
    elif low_variant_uncs and has_unique_grounded_claim:
        product_variant_ok = True
        soft_grades["product_variant"] = "partial"
        soft_gates.add("product_variant")
        note = f"Low-severity variant note ({low_variant_uncs[0].code}): {low_variant_uncs[0].message}"
        gate_messages["product_variant"] = note
        soft_notes.append(note)
    else:
        product_variant_ok = True
        soft_grades["product_variant"] = "pass"

    # 5. F_VARIATION (table_cell_linkage): soft quality check on citation excerpt & locator linkage
    citations_by_id = {c.citation_id: c for c in extraction.citations}
    if not extraction.citations:
        table_linkage_ok = False
        gate_messages["table_cell_linkage"] = "No source citations available for cell linkage."
    elif selected_cids and all(
        (cit := citations_by_id.get(cid)) is not None
        and bool(cit.text_excerpt)
        and (
            cit.page_number is not None
            or bool(cit.table_id)
            or bool(cit.element_id)
            or bool(cit.xlsx_range)
            or bool(cit.html_url)
        )
        for cid in selected_cids
    ):
        table_linkage_ok = True
        soft_grades["table_cell_linkage"] = "pass"
    else:
        table_linkage_ok = True
        soft_grades["table_cell_linkage"] = "partial"
        note = "Selected claim citation lacks granular excerpt or page/table locator linkage."
        gate_messages["table_cell_linkage"] = note
        soft_notes.append(note)

    # 6. F_DISTINCTION (distinction): remaining non-benign uncertainties (excluding AMBIGUOUS_VARIANT already graded above)
    hard_distinction_uncs: list[Any] = []
    medium_soft_uncs: list[Any] = []
    low_soft_uncs: list[Any] = []
    for u in extraction.uncertainties:
        code_upper = str(u.code or "").strip().upper()
        sev = str(u.severity or "high").strip().casefold()
        if code_upper in _BENIGN_UNCERTAINTY_CODES:
            continue
        if code_upper == "AMBIGUOUS_VARIANT":
            continue
        if has_valid_gate and code_upper in _BOUNDARY_NOTE_CODES:
            continue
        if sev == "high" or (
            sev == "medium" and (code_upper in HARD_AMBIGUITY_CODES or not has_unique_grounded_claim)
        ):
            hard_distinction_uncs.append(u)
            hard_issues.append(f"Uncertainty ({u.code}): {u.message}")
        elif sev == "low" and has_unique_grounded_claim:
            if code_upper in HARD_AMBIGUITY_CODES:
                low_soft_uncs.append(u)
            # Benign non-hard low-severity notes when claim is uniquely grounded do not penalize theta
        elif sev == "medium":
            medium_soft_uncs.append(u)
        else:
            hard_distinction_uncs.append(u)
            hard_issues.append(f"Uncertainty ({u.code}): {u.message}")

    if hard_distinction_uncs:
        distinction_ok = False
        gate_messages["distinction"] = (
            f"Hard uncertainty ({hard_distinction_uncs[0].code}): {hard_distinction_uncs[0].message}"
        )
    elif medium_soft_uncs:
        distinction_ok = False
        soft_grades["distinction"] = "fail"
        soft_gates.add("distinction")
        note = f"Medium uncertainty ({medium_soft_uncs[0].code}): {medium_soft_uncs[0].message}"
        gate_messages["distinction"] = note
        soft_notes.append(note)
    elif low_soft_uncs:
        distinction_ok = True
        soft_grades["distinction"] = "partial"
        soft_gates.add("distinction")
        note = f"Low-severity uncertainty ({low_soft_uncs[0].code}): {low_soft_uncs[0].message}"
        gate_messages["distinction"] = note
        soft_notes.append(note)
    else:
        distinction_ok = True
        soft_grades["distinction"] = "pass"
        soft_gates.add("distinction")

    declared_unit_ok = bool(
        extraction.declared_units or (category == "it_equipment_pcf" and has_valid_gate)
    )
    facts = {
        "declared_unit": declared_unit_ok,
        "product_variant": product_variant_ok,
        "claim_support": claim_support_ok,
        "method_indicator_boundary": boundary_unit_ok,
        "lifecycle_completeness": lifecycle_ok,
        "scenario_selection": has_valid_gate,
        "factor_data_quality": has_valid_gate,
        "hybrid_component_overlap": True,
        "category_policy": True,
        "acquisition_year": True,
        "spend_normalization": True,
        "dimensional_plausibility": has_factor_unit if has_valid_gate else False,
        "lineage_resolution": bool(extraction.document_sha256 and extraction.citations),
        "table_cell_linkage": table_linkage_ok,
        "distinction": distinction_ok,
    }
    return ProvenanceAssessment(
        hard_passed=len(hard_issues) == 0,
        has_valid_gate=has_valid_gate,
        has_unique_grounded_claim=has_unique_grounded_claim,
        facts=facts,
        soft_grades=soft_grades,
        soft_gates=frozenset(soft_gates),
        gate_messages=gate_messages,
        hard_issues=tuple(hard_issues),
        soft_notes=tuple(soft_notes),
    )


def _check_provenance_completeness(
    extraction: EPDExtractionResult,
    category: str = "construction_epd",
    chart_findings: list[dict[str, Any]] | None = None,
) -> tuple[bool, list[str]]:
    """Backward-compatible wrapper returning hard-gate pass status and hard issues."""
    assessment = _assess_provenance(
        extraction, category=category, chart_findings=chart_findings
    )
    return assessment.hard_passed, list(assessment.hard_issues)


def _build_supplier_calculation(
    *,
    item: dict[str, Any],
    extraction: EPDExtractionResult,
    reporting_year: int,
    category: str = "construction_epd",
    chart_findings: list[dict[str, Any]] | None = None,
    override_value: Decimal | None = None,
    override_unit: str | None = None,
    decision_router: DecisionRouter | None = None,
    parsed_doc: ParsedDocument | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Bridge a passed KIE extraction + ledger item into deterministic engine.calculate_line."""
    if not item.get("quantity") or not item.get("unit"):
        raise CalculatorError(
            metadata=type(
                "M",
                (),
                {
                    "code": "MISSING_PHYSICAL_QUANTITY",
                    "message": "Ledger item lacks physical quantity/unit",
                },
            )()  # type: ignore[arg-type]
        )

    selected_gate = _select_cradle_to_gate_claim(extraction, category=category)
    chart_derivation: dict[str, Any] = {}
    boundary_status = "cradle_to_gate"
    if selected_gate is not None:
        agg_value, claim, used_mods, all_cids = selected_gate
    else:
        chart_share = (
            _extract_deterministic_manufacturing_share(chart_findings)
            if category == "it_equipment_pcf"
            else None
        )
        c2g_total = _select_cradle_to_grave_total_claim(extraction) if chart_share else None
        if chart_share is not None and c2g_total is not None:
            total_val, claim, all_cids = c2g_total
            mfg_pct = chart_share["manufacturing_share_pct"]
            with localcontext() as ctx:
                ctx.prec = DECIMAL_PRECISION
                agg_value = total_val * (mfg_pct / Decimal("100"))
            used_mods = ("A1-A3 (chart-derived manufacturing share)",)
            boundary_status = "composite_cradle_to_gate"
            chart_derivation = {
                "chart_derived_cradle_to_gate": True,
                "cradle_to_grave_total_value": str(total_val),
                "manufacturing_share_pct": str(mfg_pct),
                "included_slices": chart_share["included_slices"],
                "excluded_slices": chart_share["excluded_slices"],
                "chart_title": chart_share["chart_title"],
                "chart_page": chart_share["page_number"],
                "vlm_model": chart_share["vlm_model"],
            }
        else:
            claim = extraction.lifecycle_values[0]
            assert claim.value is not None
            agg_value = claim.value
            used_mods = (claim.module_canonical,)
            all_cids = claim.citation_ids

    if override_value is not None:
        factor_val = override_value
        factor_unit = override_unit or claim.unit_canonical or claim.unit_raw
        declared_qty = Decimal("1")
    else:
        factor_val, resolved_unit, declared_qty = _resolve_factor_unit_and_scale(
            claim, agg_value, extraction, category=category
        )
        factor_unit = override_unit or resolved_unit

    orig_qty = Decimal(str(item["quantity"]))
    eff_qty, eff_unit_raw, pkg_meta = _parse_packaged_purchase_unit(orig_qty, str(item["unit"]))
    decision_unit_meta: dict[str, Any] = {}
    try:
        purchase_unit_mapped = map_unit(eff_unit_raw)
    except CalculatorError:
        if decision_router is None:
            raise
        routed_unit = decision_router.route_purchase_unit(
            quantity=orig_qty,
            unit_raw=str(item["unit"]),
            description=str(item.get("description") or ""),
            target_factor_unit=factor_unit,
        )
        if not routed_unit.accepted or routed_unit.effective_quantity is None or not routed_unit.resolved_unit:
            raise
        eff_qty = routed_unit.effective_quantity
        eff_unit_raw = routed_unit.resolved_unit
        purchase_unit_mapped = map_unit(eff_unit_raw)
        decision_unit_meta = {"decision_unit_routing": routed_unit.routing_meta}

    selected = SelectedMetric(
        value_id=claim.value_id,
        source_document_sha256=extraction.document_sha256,
        source_value=factor_val,
        source_unit=factor_unit,
        canonical_unit=factor_unit,
        indicator_raw=claim.indicator_raw,
        indicator_canonical=claim.indicator_canonical,
        boundary_raw=claim.boundary_raw or "cradle_to_gate",
        boundary_canonical="cradle_to_gate",
        scenario_id=claim.scenario_id or "scen-1",
        product_id=extraction.document_id,
        product_variant_id=claim.product_variant_id or "var-1",
        citation_ids=all_cids,
        selection_event_id=f"sel-{extraction.extraction_id}",
    )
    activity = ActivityInput(
        ledger_row_id=str(item["item_id"]),
        quantity_raw=str(eff_qty),
        quantity=eff_qty,
        purchase_unit_raw=eff_unit_raw,
        purchase_unit_canonical=purchase_unit_mapped.canonical,
        product_variant_id=selected.product_variant_id,
        document_id=extraction.document_id,
        selected_metric=selected,
        scope_category=ScopeCategory.CATEGORY_1,
        scope_category_event_id=f"cat-{item['item_id']}",
        calculation_method=CalculationMethod.SUPPLIER_SPECIFIC,
        calculation_method_event_id=f"method-sup-{item['item_id']}",
        reporting_year=reporting_year,
        method_rationale=f"Supplier-specific calculation from {extraction.report_title or extraction.document_id} using skill {extraction.skill_id}@{extraction.skill_version}",
        method_policy_version="v2-supplier-specific-1.0",
        factor_id=claim.value_id,
        factor_boundary_status=boundary_status,
        factor_source_type="supplier_epd_pcf",
        factor_assurance_status="extracted_and_judged",
        included_module_ids=used_mods,
        inclusion_event_ids=(f"inc-{extraction.extraction_id}",),
        bridge_property_ids=tuple(p.property_id for p in extraction.conversion_properties),
    )
    # Bind document-scoped conversion properties (with variant_scope=None on single-product EPDs)
    # to the selected product_id/product_variant_id without overriding explicit cross-variant scopes.
    scoped_props = tuple(
        p.model_copy(
            update={
                "product_scope": extraction.document_id,
                "variant_scope": (
                    selected.product_variant_id if p.variant_scope is None else p.variant_scope
                ),
            }
        )
        for p in extraction.conversion_properties
    )
    registry = UnitRegistry(conversion_properties=scoped_props)
    decision_bridge_meta: dict[str, Any] = {}
    try:
        calc_result = calculate_line(activity, registry=registry)
    except CalculatorError as calc_exc:
        if calc_exc.metadata.code not in {
            ExceptionCode.ERR_UNIT_INCOMPATIBLE,
            ExceptionCode.ERR_BRIDGE_MISSING,
        }:
            raise
        gap = analyze_dimensional_gap(purchase_unit_mapped.canonical, factor_unit)
        if gap is None:
            raise
        if decision_router is None or parsed_doc is None:
            raise calculation_error(
                calc_exc.metadata.code,
                f"{calc_exc.metadata.message} Need {gap.missing_property_label} to bridge "
                f"{gap.purchase_unit_canonical} -> {gap.factor_unit_canonical}.",
                selected.product_variant_id,
                remediation=calc_exc.metadata.remediation,
            ) from calc_exc
        bridge_out = decision_router.find_missing_bridge_property(
            gap=gap,
            ledger_description=str(item.get("description") or ""),
            ledger_unit=str(item.get("unit") or ""),
            parsed_doc=parsed_doc,
            document_id=extraction.document_id,
            document_sha256=extraction.document_sha256,
            product_variant_id=selected.product_variant_id,
        )
        if not bridge_out.accepted or bridge_out.conversion_property is None:
            raise calculation_error(
                ExceptionCode.ERR_BRIDGE_MISSING,
                f"{calc_exc.metadata.message} | {bridge_out.diagnostic}",
                selected.product_variant_id,
                remediation="Confirm the missing physical conversion property in HITL.",
            ) from calc_exc
        scoped_props = (*scoped_props, bridge_out.conversion_property)
        activity = activity.model_copy(
            update={
                "bridge_property_ids": (
                    *activity.bridge_property_ids,
                    bridge_out.conversion_property.property_id,
                )
            }
        )
        registry = UnitRegistry(conversion_properties=scoped_props)
        calc_result = calculate_line(activity, registry=registry)
        decision_bridge_meta = {"decision_bridge_lookup": bridge_out.routing_meta}

    unit_conv: dict[str, Any] = {
        "purchase_unit_raw": str(item["unit"]),
        "purchase_unit_canonical": purchase_unit_mapped.canonical,
        "factor_unit": factor_unit,
        "indicator_used": claim.indicator_canonical,
        "included_modules": list(used_mods),
        "declared_unit_quantity": str(declared_qty),
        "bridge_properties_available": len(scoped_props),
        **pkg_meta,
        **decision_unit_meta,
        **decision_bridge_meta,
        **chart_derivation,
    }
    return calc_result, unit_conv


def _has_non_retryable_uncertainty(extraction: EPDExtractionResult) -> bool:
    for u in extraction.uncertainties:
        code = str(u.code or "").strip().upper()
        if any(code.startswith(prefix) for prefix in _NON_RETRYABLE_UNCERTAINTY_PREFIXES):
            return True
    return False


def _extract_and_judge_item(
    *,
    item: dict[str, Any],
    doc_row: dict[str, Any],
    config: RunConfig,
    resolved_model: Any,
    client_factory: Callable[[dict[str, Any]], StructuredExtractionClient] | None,
    pause_event: threading.Event | None = None,
    decision_router: DecisionRouter | None = None,
) -> dict[str, Any]:
    """Thread-safe worker: runs KIE + deterministic judge (NO SQLite writes or UI callbacks)."""
    category = doc_row["category"]
    parsed_doc = parsed_document_from_db(doc_row)
    category_routing_meta: dict[str, Any] = {}
    if decision_router is not None and config.skill_path is None:
        text_sample = " ".join(b.text for p in parsed_doc.pages[:3] for b in p.blocks)
        heur_cat, margin = infer_document_category_with_margin(
            str(doc_row.get("filename") or ""), text_sample
        )
        if margin <= 1:
            cat_out = decision_router.route_document_category(
                filename=str(doc_row.get("filename") or ""),
                text_sample=text_sample,
                heuristic_category=heur_cat,
                heuristic_margin=margin,
            )
            if cat_out.called_model:
                category = cat_out.category
                category_routing_meta = {
                    "category_routed_by_decision_model": True,
                    "decision_model_id": cat_out.model_id,
                    "routed_category": cat_out.category,
                    "confidence": str(cat_out.confidence),
                    "rationale": cat_out.rationale,
                }
    skill = _resolve_skill(category, config.skill_path)
    profile = ExtractionProfile(
        profile_id="v2-supplier-emissions",
        version="1.0.0",
        purpose="supplier_specific_scope3_calculation",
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

    if client_factory is not None:
        client: StructuredExtractionClient | None = client_factory(doc_row)
        model_cfg = resolved_model.to_model_config()
    elif resolved_model.provider == "offline":
        client = HeuristicOfflineClient(doc_row)
        model_cfg = resolved_model.to_model_config()
    else:
        model_cfg = resolved_model.to_model_config()
        client = None

    item_desc = str(item.get("description") or "").strip()
    item_unit = str(item.get("unit") or "").strip()
    if category == "it_equipment_pcf":
        stat_policy_note = (
            "use the headline 95th-percentile PCF value (not the Note-1 mean)"
            if config.pcf_statistic_policy == "headline_95th"
            else "use the Note-1 mean PCF value when both mean and 95th percentile are reported"
        )
        hint_parts = [
            f"Target IT product: {item_desc}. "
            "Extract the document's reported product carbon footprint (cradle-to-gate / Production / Manufacturing "
            "kg CO2e if reported verbatim, e.g. Apple Production or Dell Manufacturing table; otherwise extract the "
            f"verbatim cradle-to-grave / total lifecycle CO2e value per device — {stat_policy_note}). "
            "IT equipment PCFs/PERs are implicitly per 1 device ('piece'): do NOT put 'kg_CO2e' in declared_units "
            "and do NOT emit DECLARED_UNIT_* uncertainties for implicit '1 device' basis. "
            "Do NOT emit LOW_CONFIDENCE merely because both 95th percentile and mean are printed, and do NOT emit "
            "AMBIGUOUS_VARIANT for internal machine-type alias codes (e.g. '20XW, 20XX') on a single-product sheet. "
            "Do NOT multiply totals by chart percentages yourself — stage-share arithmetic is handled deterministically downstream."
        ]
    else:
        purchase_unit_clause = f" Ledger purchase unit: {item_unit}." if item_unit else ""
        hint_parts = [
            f"Target product: {item_desc}.{purchase_unit_clause} "
            "Extract the document's reported cradle-to-gate A1-A3 GWP-total and GWP-fossil "
            "(or A1, A2, A3 separately if disaggregated), declared unit with exact quantity, "
            "and cited physical conversion properties (density in kg/m3, areal weight in kg/m2, "
            "unit mass in kg/piece, linear mass in kg/m, or single fixed board/panel thickness in mm/cm/m/in) "
            "if reported (if the document only gives a thickness range such as 10-38 mm without a single fixed value, "
            "do NOT invent or average a single thickness). "
            "If an EN 15804 EPD reports a single declared-unit worst-case or representative result table "
            "for the target product family, extract that declared-unit result without flagging AMBIGUOUS_VARIANT. "
            "Do NOT flag unit-system differences (e.g., metric vs. imperial) or packaging containers "
            "(bags, pails, rolls, drums, kits) as uncertainties; unit and packaging conversion are handled deterministically downstream."
        ]
    chart_findings = doc_row.get("chart_findings") or []
    extracted_charts = [
        c for c in chart_findings if c.get("status") == "extracted" and c.get("charts")
    ]
    if extracted_charts:
        hint_parts.append(
            f"VLM-transcribed chart tables are also included in derived tables: {str(extracted_charts)[:600]}"
        )
    repair_instruction: str | None = " ".join(hint_parts)

    extraction_result: EPDExtractionResult | None = None
    judge_passed = False
    prov_complete = False
    reasons: list[str] = []
    theta_str = "0.0"
    triage_state = "NEEDS_REVIEW"
    attempt_usages: list[dict[str, Any]] = []
    self_healing_events: list[dict[str, Any]] = []

    base_attempts = max(config.max_repair_attempts, 1)
    max_allowed_attempts = base_attempts
    healing_extra_granted = False
    cur_max_tokens = DEFAULT_EXTRACTION_MAX_TOKENS
    cur_reasoning_override: str | None = None
    cur_force_omit_reasoning = False
    kie_t0 = time.perf_counter()

    def _effective_reasoning() -> str | None:
        if cur_force_omit_reasoning:
            return None
        if cur_reasoning_override is not None:
            return cur_reasoning_override
        if model_cfg.reasoning_effort is not None:
            return model_cfg.reasoning_effort
        if _is_reasoning_model_id(model_cfg.model_id):
            return "low"
        return None

    attempt = 0
    while attempt < max_allowed_attempts:
        attempt += 1
        usage_before = len(attempt_usages)
        try:
            extraction_result = extract(
                parsed_doc,
                profile,
                skill,
                model_cfg,
                client=client,
                repair_instruction=repair_instruction,
                usage_sink=attempt_usages,
                max_tokens=cur_max_tokens,
                reasoning_effort=cur_reasoning_override,
                force_omit_reasoning=cur_force_omit_reasoning,
            )
        except Exception as exc:
            reasons = [f"Extraction attempt {attempt} failed: {exc}"]
            err_low = str(exc).casefold()
            is_trunc = any(
                tok in err_low for tok in ("max_tokens", "length limit", "lengthfinishreason")
            )
            if is_trunc and cur_max_tokens < 32768:
                old_params = {
                    "max_tokens": cur_max_tokens,
                    "reasoning_effort": _effective_reasoning(),
                }
                cur_max_tokens = 32768
                new_params = {
                    "max_tokens": cur_max_tokens,
                    "reasoning_effort": _effective_reasoning(),
                }
                self_healing_events.append(
                    {
                        "attempt": attempt,
                        "trigger": "max_tokens_truncation",
                        "old_params": old_params,
                        "new_params": new_params,
                        "recovered": False,
                    }
                )
                if not healing_extra_granted:
                    max_allowed_attempts = base_attempts + 1
                    healing_extra_granted = True
                repair_instruction = (
                    "Previous attempt was truncated by max_tokens. Keep text_excerpt concise "
                    "(minimal verbatim table row only) and omit non-GWP indicators so the complete "
                    f"structured JSON fits cleanly. {hint_parts[0]}"
                )
            else:
                repair_instruction = f"Fix extraction error: {exc}. {hint_parts[0]}"
            continue

        assessment = _assess_provenance(
            extraction_result, category=category, chart_findings=chart_findings
        )
        prov_complete = assessment.hard_passed
        j_res = judge_extraction(
            extraction_result.model_dump(mode="json"),
            context=ValidationContext(
                facts=assessment.facts,
                soft_grades=assessment.soft_grades,
                soft_gates=assessment.soft_gates,
                gate_messages=assessment.gate_messages,
                has_unique_grounded_claim=assessment.has_unique_grounded_claim,
                expected_document_sha256=doc_row["sha256"],
                required_fields=("report_title", "lifecycle_values"),
            ),
        )
        decision = route_case(
            j_res.rubric, j_res.validation, threshold=config.hitl_threshold
        )
        theta_str = str(j_res.rubric.theta)
        judge_passed = decision.calculation_allowed and prov_complete
        triage_state = decision.state
        if judge_passed:
            reasons = list(assessment.soft_notes)
            for ev in self_healing_events:
                ev["recovered"] = True
            break
        reasons = list(assessment.hard_issues) + [
            f"{c.criterion_id} ({c.status}): {c.critique}"
            for c in j_res.criteria
            if c.status != "pass"
        ]
        # Never retry explicit non-retryable uncertainties (e.g., AMBIGUOUS_VARIANT, MISSING_SOURCE_CITATION) or pause
        if _has_non_retryable_uncertainty(extraction_result) or (
            pause_event is not None and pause_event.is_set()
        ):
            break

        # Check audited self-healing triggers (reasoning starvation / silent empty skeleton) before j_res.retryable stop
        latest_usage = attempt_usages[-1] if len(attempt_usages) > usage_before else None
        comp_tok = int((latest_usage or {}).get("completion_tokens") or 0)
        reas_tok = int((latest_usage or {}).get("reasoning_tokens") or 0)
        is_starved = (
            not extraction_result.lifecycle_values
            and comp_tok >= 500
            and (reas_tok / comp_tok) >= 0.80
        )
        is_silent_empty = (
            not extraction_result.lifecycle_values and not extraction_result.uncertainties
        )

        if (is_starved or is_silent_empty) and attempt < base_attempts + 1:
            old_eff = _effective_reasoning()
            old_params = {"max_tokens": cur_max_tokens, "reasoning_effort": old_eff}
            trigger_name = "reasoning_starvation" if is_starved else "empty_skeleton"
            if old_eff == "low":
                cur_force_omit_reasoning = True
                cur_reasoning_override = None
            elif is_starved:
                cur_force_omit_reasoning = False
                cur_reasoning_override = "medium"
            cur_max_tokens = max(cur_max_tokens, 24576)
            new_params = {
                "max_tokens": cur_max_tokens,
                "reasoning_effort": _effective_reasoning(),
            }
            self_healing_events.append(
                {
                    "attempt": attempt,
                    "trigger": trigger_name,
                    "old_params": old_params,
                    "new_params": new_params,
                    "recovered": False,
                }
            )
            if not healing_extra_granted:
                max_allowed_attempts = base_attempts + 1
                healing_extra_granted = True
            repair_instruction = (
                "Previous attempt returned empty lifecycle_values without declaring any uncertainty. "
                "Extract all cradle-to-gate GWP claims with verbatim citations directly from the "
                "environmental impact table, or explicitly report an uncertainty code if absent. "
                f"{hint_parts[0]}"
            )
            continue

        if not j_res.retryable:
            break
        if extraction_result.lifecycle_values and all(
            _v2_module_bucket(c, allow_manufacturing=(category == "it_equipment_pcf"))
            == "OUT_OF_GATE"
            for c in extraction_result.lifecycle_values
        ):
            break
        repair_instruction = f"Repair issues: {'; '.join(reasons[:3])}. {hint_parts[0]}"

    latency_s = round(time.perf_counter() - kie_t0, 3)

    return {
        "item": item,
        "doc_row": doc_row,
        "skill": skill,
        "resolved_category": category,
        "category_routing_meta": category_routing_meta,
        "attempt_usages": attempt_usages,
        "self_healing_events": self_healing_events,
        "latency_s": latency_s,
        "extraction_result": extraction_result,
        "judge_passed": judge_passed,
        "prov_complete": prov_complete,
        "reasons": reasons,
        "theta_str": theta_str,
        "triage_state": triage_state,
    }


def _aggregate_llm_telemetry(
    kie_usages: list[dict[str, Any]], decision_usages: list[dict[str, Any]]
) -> dict[str, Any]:
    """Aggregate prompt/completion/cache/cost telemetry across KIE and decision-router calls."""
    all_records = [*kie_usages, *decision_usages]
    prompt_tokens = sum(int(r.get("prompt_tokens") or 0) for r in all_records)
    completion_tokens = sum(int(r.get("completion_tokens") or 0) for r in all_records)
    cached_tokens = sum(int(r.get("cached_tokens") or 0) for r in all_records)
    cache_write_tokens = sum(int(r.get("cache_write_tokens") or 0) for r in all_records)
    reasoning_tokens = sum(int(r.get("reasoning_tokens") or 0) for r in all_records)
    total_cost = Decimal("0")
    has_cost = False
    providers: set[str] = set()
    for r in all_records:
        if r.get("cost_usd") is not None:
            total_cost += Decimal(str(r["cost_usd"]))
            has_cost = True
        if r.get("upstream_provider"):
            providers.add(str(r["upstream_provider"]))
    cache_hit_rate = round(cached_tokens / prompt_tokens, 4) if prompt_tokens > 0 else 0.0
    return {
        "kie_calls": len(kie_usages),
        "decision_calls": len(decision_usages),
        "prompt_tokens": prompt_tokens,
        "cached_tokens": cached_tokens,
        "cache_write_tokens": cache_write_tokens,
        "completion_tokens": completion_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cache_hit_rate": cache_hit_rate,
        "total_cost_usd": str(total_cost.quantize(Decimal("0.000001"))) if has_cost else None,
        "upstream_providers": sorted(providers),
    }


def run_v2_pipeline(
    db: HarnessDB,
    config: RunConfig,
    *,
    client_factory: Callable[[dict[str, Any]], StructuredExtractionClient] | None = None,
    on_event: EventCallback | None = None,
    pause_event: threading.Event | None = None,
    decision_router: DecisionRouter | None = None,
) -> dict[str, Any]:
    """Run the full v2 pipeline item-by-item with cooperative pause & SQLite checkpoint resume."""
    from ..config import resolve_model_for_role

    def _is_paused() -> bool:
        return pause_event is not None and pause_event.is_set()

    role = config.model_tier if config.model_tier in {"frontier", "mid", "budget"} else "default"
    resolved_model = resolve_model_for_role(
        role,
        provider=config.model_provider,
        model_id=config.model_id,
        model_version=config.model_version,
        endpoint=config.endpoint,
        api_key_env=config.api_key_env,
        env_file=config.env_file,
    )
    active_router = decision_router
    if (
        active_router is None
        and config.enable_decision_router
        and resolved_model.provider != "offline"
        and client_factory is None
    ):
        dec_client = OpenAIDecisionClient(
            model_id=config.decision_model_id,
            endpoint=config.decision_endpoint,
            env_file=config.env_file,
        )
        if dec_client.is_configured:
            active_router = DecisionRouter(dec_client)

    items = db.list_ledger_items(config.project_id)
    eeio_catalog = load_eeio_table()

    def emit(msg: str, progress: float, stage: str = "pipeline") -> None:
        if on_event:
            on_event(msg, progress, stage)

    done_spend_ids: set[str] = set()
    done_kie_ids: set[str] = set()
    if config.resume_run_id:
        existing_run = db.get_run(config.resume_run_id)
        if existing_run is None:
            raise ValueError(f"Cannot resume unknown run_id: {config.resume_run_id}")
        run_id = config.resume_run_id
        db.update_run_status(run_id, "running", clear_finished_at=True)
        done_spend_ids = db.list_spend_calculated_item_ids(run_id)
        done_kie_ids = db.list_completed_ledger_item_ids(run_id)
        ckpt = db.get_run_checkpoint_stats(run_id)
        stats: dict[str, Any] = {
            "run_id": run_id,
            "items_total": len(items),
            "spend_baseline_calculated": ckpt["spend_baseline_calculated"],
            "supplier_specific_calculated": ckpt["supplier_specific_calculated"],
            "hitl_flagged": ckpt["hitl_flagged"],
            "total_spend_kg_co2e": ckpt["total_spend_kg_co2e"],
            "total_supplier_kg_co2e": ckpt["total_supplier_kg_co2e"],
            "decision_router_calls": 0,
            "prescreened_non_pcf": 0,
            "decisions": [],
        }
        emit(
            f"Resuming run {run_id}: {len(done_kie_ids)} KIE item(s) and {len(done_spend_ids)} spend baseline(s) already checkpointed in SQLite.",
            0.05,
            "resume",
        )
    else:
        run_id = db.create_run(
            project_id=config.project_id,
            mode=config.mode,
            model_tier=config.model_tier,
            model_provider=resolved_model.provider,
            model_id=resolved_model.model_id,
        )
        stats = {
            "run_id": run_id,
            "items_total": len(items),
            "spend_baseline_calculated": 0,
            "supplier_specific_calculated": 0,
            "hitl_flagged": 0,
            "total_spend_kg_co2e": Decimal("0"),
            "total_supplier_kg_co2e": Decimal("0"),
            "decision_router_calls": 0,
            "prescreened_non_pcf": 0,
            "decisions": [],
        }

    total = max(len(items), 1)

    # Phase 1 (main thread): Deterministic spend baselines & DB document lookups
    total_linked_jobs = 0
    kie_jobs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for idx, item in enumerate(items, start=1):
        pct = (idx / total) * 0.15
        item_id = item["item_id"]
        desc = item["description"]

        if item.get("total_price") and item_id not in done_spend_ids:
            try:
                effective_sector_hint = item.get("eeio_sector")
                eeio_router_meta: dict[str, Any] = {}
                if active_router is not None:
                    pre_match = match_eeio_factor(desc, effective_sector_hint, factors=eeio_catalog)
                    if pre_match.match_basis == "general_construction_fallback":
                        eeio_out = active_router.route_eeio_sector(
                            description=desc, catalog=eeio_catalog
                        )
                        if eeio_out.called_model:
                            stats["decision_router_calls"] += 1
                        if eeio_out.factor_id:
                            effective_sector_hint = eeio_out.factor_id
                            eeio_router_meta = {
                                "eeio_routed_by_decision_model": True,
                                "decision_model_id": eeio_out.model_id,
                                "confidence": str(eeio_out.confidence),
                                "rationale": eeio_out.rationale,
                            }
                spend_res, eeio_match = calculate_spend_baseline(
                    ledger_row_id=item_id,
                    description=desc,
                    spend_amount=Decimal(str(item["total_price"])),
                    currency=item.get("currency") or "USD",
                    reporting_year=config.reporting_year,
                    sector_hint=effective_sector_hint,
                    factors=eeio_catalog,
                )
                db.save_calculation(
                    run_id=run_id,
                    ledger_item_id=item_id,
                    method=CalculationMethod.SPEND_BASED.value,
                    scope_category=str(spend_res.scope_category),
                    total_kg_co2e=str(spend_res.total_kg_co2e),
                    total_t_co2e=str(spend_res.total_metric_ton_co2e),
                    unit_conversion={
                        "currency": item.get("currency") or "USD",
                        "factor_unit": eeio_match.factor.factor_unit,
                    },
                    trace=spend_res.trace.model_dump(mode="json"),
                    provenance={
                        "eeio_factor_id": eeio_match.factor.factor_id,
                        "sector": eeio_match.factor.sector_name,
                        "match_basis": eeio_match.match_basis,
                        "matched_keyword": eeio_match.matched_keyword,
                        "source": eeio_match.factor.source,
                        **eeio_router_meta,
                    },
                )
                stats["spend_baseline_calculated"] += 1
                stats["total_spend_kg_co2e"] += spend_res.total_kg_co2e
                emit(
                    f"[{idx}/{len(items)}] {item_id} spend baseline: {spend_res.total_metric_ton_co2e:.4f} tCO2e ({eeio_match.factor.factor_id})",
                    pct,
                    "eeio",
                )
            except Exception as exc:
                emit(f"[{idx}/{len(items)}] {item_id} spend baseline skipped: {exc}", pct, "eeio")

        linked_id = item.get("linked_document_id")
        doc_row = db.get_document(linked_id) if linked_id else None
        if doc_row is None:
            if item_id not in done_spend_ids:
                emit(
                    f"  -> No linked EPD/PCF in DB for {item_id}; using spend-based baseline only.",
                    pct,
                    "kie",
                )
            continue
        total_linked_jobs += 1
        if item_id in done_kie_ids:
            continue
        kie_jobs.append((item, doc_row))

    completed_kie_count = len(done_kie_ids)
    kie_usage_records: list[dict[str, Any]] = []
    decision_usage_records: list[dict[str, Any]] = []

    def _collect_decision_usage() -> None:
        if active_router is not None:
            drain = getattr(active_router.client, "drain_usage_records", None)
            if callable(drain):
                decision_usage_records.extend(drain())

    def _build_summary() -> dict[str, Any]:
        _collect_decision_usage()
        return {
            "items_total": stats["items_total"],
            "spend_baseline_calculated": stats["spend_baseline_calculated"],
            "supplier_specific_calculated": stats["supplier_specific_calculated"],
            "hitl_flagged": stats["hitl_flagged"],
            "total_spend_kg_co2e": str(stats["total_spend_kg_co2e"]),
            "total_supplier_kg_co2e": str(stats["total_supplier_kg_co2e"]),
            "kie_total": total_linked_jobs,
            "kie_completed": completed_kie_count,
            "kie_remaining": max(total_linked_jobs - completed_kie_count, 0),
            "decision_router_calls": stats["decision_router_calls"],
            "prescreened_non_pcf": stats["prescreened_non_pcf"],
            "llm_telemetry": _aggregate_llm_telemetry(kie_usage_records, decision_usage_records),
        }

    # Phase 1.25: Conservative fail-open Cat. 1 pre-screener to skip VLM/KIE on obvious non-PCF checklists
    if active_router is not None and kie_jobs and not _is_paused():
        kept_jobs: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for item, doc_row in kie_jobs:
            if _is_paused():
                kept_jobs.append((item, doc_row))
                continue
            pre_out = active_router.prescreen_non_pcf_document(
                filename=str(doc_row.get("filename") or ""),
                parsed_doc=parsed_document_from_db(doc_row),
                category=str(doc_row.get("category") or "construction_epd"),
            )
            if pre_out.called_model:
                stats["decision_router_calls"] += 1
            if pre_out.skip_kie:
                completed_kie_count += 1
                stats["hitl_flagged"] += 1
                stats["prescreened_non_pcf"] += 1
                skill_meta = _resolve_skill(str(doc_row.get("category") or "construction_epd"), config.skill_path)
                ext_id = db.save_extraction(
                    run_id=run_id,
                    document_id=doc_row["document_id"],
                    ledger_item_id=item["item_id"],
                    skill_id=skill_meta.skill_id,
                    skill_sha256=skill_meta.sha256,
                    model_id=pre_out.model_id or active_router.client.model_id,
                    payload={},
                    provenance={
                        "document_filename": doc_row["filename"],
                        "document_sha256": doc_row["sha256"],
                        "prescreened_non_pcf": True,
                        "decision_model_id": pre_out.model_id,
                        "prescreen_confidence": str(pre_out.confidence),
                        "prescreen_rationale": pre_out.rationale,
                    },
                )
                reason_msg = (
                    f"[NON_PCF_NO_CO2E] Pre-screened by decision router ({pre_out.model_id}, "
                    f"conf={pre_out.confidence}): {pre_out.rationale}"
                )
                db.save_judgement(
                    run_id=run_id,
                    extraction_id=ext_id,
                    passed=False,
                    triage_state=TriageState.BLOCKED.value,
                    theta="0.000000",
                    provenance_complete=False,
                    reasons=[reason_msg],
                )
                db.update_run_status(run_id, "running", _build_summary())
                emit(
                    f"[Pre-screen] {item['item_id']} ({doc_row['filename']}): BLOCKED [NON_PCF_NO_CO2E] — skipped full KIE/VLM",
                    0.15,
                    "hitl",
                )
                continue
            kept_jobs.append((item, doc_row))
        kie_jobs = kept_jobs

    # Phase 1.5 (optional VLM chart enrichment on IT PCFs & raster-table EPDs when enabled)
    if (
        config.enable_chart_vlm
        and resolved_model.provider != "offline"
        and client_factory is None
        and kie_jobs
        and not _is_paused()
    ):
        from ..ingestion.pipeline import (
            enrich_cached_document_with_vlm,
            needs_vision_table_fallback,
        )

        docs_to_enrich: dict[str, dict[str, Any]] = {}
        for _, d_row in kie_jobs:
            did = d_row["document_id"]
            if did in docs_to_enrich:
                continue
            cf = d_row.get("chart_findings") or []
            already_has_charts = any(
                c.get("status") == "extracted" and bool(c.get("charts")) for c in cf
            )
            already_tried = any(c.get("status") == "extracted" for c in cf)
            already_retried_hi = bool(
                (d_row.get("provenance") or {}).get("chart_vlm_hi_dpi_retried")
            )
            already_tried_table_vlm = bool(
                (d_row.get("provenance") or {}).get("vision_table_vlm_enriched")
            )
            if d_row["category"] == "it_equipment_pcf":
                if not already_has_charts and (not already_tried or not already_retried_hi):
                    docs_to_enrich[did] = d_row
            elif not already_tried_table_vlm and needs_vision_table_fallback(
                parsed_document_from_db(d_row)
            ):
                docs_to_enrich[did] = d_row

        if docs_to_enrich:
            emit(
                f"Running VLM chart extraction on {len(docs_to_enrich)} document(s)...",
                0.15,
                "vlm",
            )
            enriched_by_id: dict[str, dict[str, Any]] = {}
            for idx_v, (did, d_row) in enumerate(docs_to_enrich.items(), start=1):
                if _is_paused():
                    break
                try:
                    updated_doc = enrich_cached_document_with_vlm(
                        d_row,
                        db,
                        model=config.vision_model_id,
                        base_url=config.vision_endpoint,
                        env_file=config.env_file,
                    )
                    enriched_by_id[did] = updated_doc
                    ext_n = sum(
                        len(c.get("charts") or [])
                        for c in (updated_doc.get("chart_findings") or [])
                        if c.get("status") == "extracted"
                    )
                    tbl_n = int((updated_doc.get("provenance") or {}).get("vision_table_count") or 0)
                    emit(
                        f"  [VLM {idx_v}/{len(docs_to_enrich)}] {d_row['filename']}: {ext_n} chart(s), {tbl_n} table(s) extracted",
                        0.15,
                        "vlm",
                    )
                except Exception as exc:
                    emit(
                        f"  [VLM {idx_v}/{len(docs_to_enrich)}] {d_row['filename']} skipped: {exc}",
                        0.15,
                        "vlm",
                    )
            if enriched_by_id:
                kie_jobs = [(it, enriched_by_id.get(dr["document_id"], dr)) for it, dr in kie_jobs]

    # Phase 2: KIE + Judge (bounded-window concurrent pool for responsive pause; main thread persists & calculates)
    def _persist_and_calculate(done_idx: int, total_jobs: int, result: dict[str, Any]) -> None:
        nonlocal completed_kie_count
        item = result["item"]
        doc_row = result["doc_row"]
        skill = result["skill"]
        resolved_category: str = result.get("resolved_category") or doc_row["category"]
        cat_routing_meta: dict[str, Any] = result.get("category_routing_meta") or {}
        if cat_routing_meta.get("category_routed_by_decision_model"):
            stats["decision_router_calls"] += 1
        item_usages: list[dict[str, Any]] = list(result.get("attempt_usages") or [])
        kie_usage_records.extend(item_usages)
        extraction_result: EPDExtractionResult | None = result["extraction_result"]
        judge_passed: bool = result["judge_passed"]
        prov_complete: bool = result["prov_complete"]
        reasons: list[str] = result["reasons"]
        theta_str: str = result["theta_str"]
        triage_state: str = result["triage_state"]
        item_id = item["item_id"]
        desc = item["description"]
        completed_kie_count += 1
        pct = 0.15 + (done_idx / max(total_jobs, 1)) * 0.80

        payload_dict = extraction_result.model_dump(mode="json") if extraction_result else {}
        ext_id = db.save_extraction(
            run_id=run_id,
            document_id=doc_row["document_id"],
            ledger_item_id=item_id,
            skill_id=skill.skill_id,
            skill_sha256=skill.sha256,
            model_id=resolved_model.model_id,
            payload=payload_dict,
            provenance={
                "document_filename": doc_row["filename"],
                "document_sha256": doc_row["sha256"],
                "skill_id": skill.skill_id,
                "skill_version": skill.version,
                "skill_sha256": skill.sha256,
                "chart_findings": doc_row.get("chart_findings", []),
                "llm_usage": item_usages,
                "self_healing_events": list(result.get("self_healing_events") or []),
                "latency_s": float(result.get("latency_s") or 0.0),
                **cat_routing_meta,
            },
        )
        db.save_judgement(
            run_id=run_id,
            extraction_id=ext_id,
            passed=judge_passed,
            triage_state=triage_state,
            theta=theta_str,
            provenance_complete=prov_complete,
            reasons=reasons,
        )

        if judge_passed and extraction_result is not None:
            try:
                sup_res, unit_conv = _build_supplier_calculation(
                    item=item,
                    extraction=extraction_result,
                    reporting_year=config.reporting_year,
                    category=resolved_category,
                    chart_findings=doc_row.get("chart_findings") or [],
                    decision_router=active_router,
                    parsed_doc=parsed_document_from_db(doc_row),
                )
                if "decision_unit_routing" in unit_conv:
                    stats["decision_router_calls"] += 1
                if "decision_bridge_lookup" in unit_conv:
                    stats["decision_router_calls"] += 1
                db.save_calculation(
                    run_id=run_id,
                    ledger_item_id=item_id,
                    method=CalculationMethod.SUPPLIER_SPECIFIC.value,
                    scope_category=str(sup_res.scope_category),
                    total_kg_co2e=str(sup_res.total_kg_co2e),
                    total_t_co2e=str(sup_res.total_metric_ton_co2e),
                    unit_conversion=unit_conv,
                    trace=sup_res.trace.model_dump(mode="json"),
                    provenance={
                        "extraction_id": ext_id,
                        "document_id": doc_row["document_id"],
                        "document_sha256": doc_row["sha256"],
                        "skill_id": skill.skill_id,
                        "citations": [
                            c.model_dump(mode="json") for c in extraction_result.citations
                        ],
                    },
                )
                stats["supplier_specific_calculated"] += 1
                stats["total_supplier_kg_co2e"] += sup_res.total_kg_co2e
                emit(
                    f"[{done_idx}/{total_jobs}] {item_id} ({desc[:40]}): PASSED (theta={theta_str}) -> {sup_res.total_metric_ton_co2e:.4f} tCO2e",
                    pct,
                    "calc",
                )
            except Exception as exc:
                stats["hitl_flagged"] += 1
                err_low = str(exc).casefold()
                block_code = (
                    "MISSING_UNIT_BRIDGE"
                    if any(
                        tok in err_low
                        for tok in ("bridge", "incompatible", "unknown unit", "err_unit", "err_bridge")
                    )
                    else "CALCULATOR_BLOCKED"
                )
                db.save_judgement(
                    run_id=run_id,
                    extraction_id=ext_id,
                    passed=False,
                    triage_state=TriageState.BLOCKED.value,
                    theta=theta_str,
                    provenance_complete=prov_complete,
                    reasons=[f"[{block_code}] Unit conversion / calculator blocked: {exc}"],
                )
                emit(
                    f"[{done_idx}/{total_jobs}] {item_id} ({desc[:40]}): BLOCKED (extraction theta={theta_str}) [{block_code}]: {exc}",
                    pct,
                    "hitl",
                )
        else:
            stats["hitl_flagged"] += 1
            emit(
                f"[{done_idx}/{total_jobs}] {item_id} ({desc[:40]}): {triage_state} (theta={theta_str}): {reasons[0] if reasons else 'incomplete provenance'}",
                pct,
                "hitl",
            )
        db.update_run_status(run_id, "running", _build_summary())

    paused_early = False
    # Group KIE jobs by (category, document_id) so parallel workers hit the exact same
    # skill prefix and shared-document prefix consecutively within provider prompt-cache TTL.
    if len(kie_jobs) > 1 and resolved_model.provider != "offline" and client_factory is None:
        kie_jobs = sorted(
            kie_jobs,
            key=lambda pair: (str(pair[1].get("category") or ""), str(pair[1].get("document_id") or "")),
        )
    effective_workers = (
        1
        if resolved_model.provider == "offline"
        or client_factory is not None
        or config.workers <= 1
        or len(kie_jobs) <= 1
        else min(config.workers, len(kie_jobs))
    )
    total_progress_denom = max(total_linked_jobs, 1)
    if _is_paused() and kie_jobs:
        paused_early = True
    elif effective_workers == 1:
        for item, doc_row in kie_jobs:
            if _is_paused():
                paused_early = True
                break
            res = _extract_and_judge_item(
                item=item,
                doc_row=doc_row,
                config=config,
                resolved_model=resolved_model,
                client_factory=client_factory,
                pause_event=pause_event,
                decision_router=active_router,
            )
            _persist_and_calculate(completed_kie_count + 1, total_progress_denom, res)
    else:
        emit(
            f"Running skill-guided KIE on {len(kie_jobs)} remaining document(s) ({effective_workers} parallel workers)...",
            0.15 + (completed_kie_count / total_progress_denom) * 0.80,
            "kie",
        )
        job_iter = iter(kie_jobs)
        in_flight: set[Future[dict[str, Any]]] = set()
        with ThreadPoolExecutor(max_workers=effective_workers) as pool:
            for _ in range(effective_workers):
                if _is_paused():
                    paused_early = True
                    break
                nxt = next(job_iter, None)
                if nxt is None:
                    break
                it, dr = nxt
                in_flight.add(
                    pool.submit(
                        _extract_and_judge_item,
                        item=it,
                        doc_row=dr,
                        config=config,
                        resolved_model=resolved_model,
                        client_factory=client_factory,
                        pause_event=pause_event,
                        decision_router=active_router,
                    )
                )
            while in_flight:
                done_futs, in_flight = wait(in_flight, return_when=FIRST_COMPLETED)
                for fut in done_futs:
                    _persist_and_calculate(completed_kie_count + 1, total_progress_denom, fut.result())
                if _is_paused():
                    paused_early = True
                    continue
                while len(in_flight) < effective_workers:
                    nxt = next(job_iter, None)
                    if nxt is None:
                        break
                    it, dr = nxt
                    in_flight.add(
                        pool.submit(
                            _extract_and_judge_item,
                            item=it,
                            doc_row=dr,
                            config=config,
                            resolved_model=resolved_model,
                            client_factory=client_factory,
                            pause_event=pause_event,
                            decision_router=active_router,
                        )
                    )

    summary = _build_summary()
    if paused_early and summary["kie_remaining"] > 0:
        db.update_run_status(run_id, "paused", summary)
        pct_paused = 0.15 + (completed_kie_count / total_progress_denom) * 0.80
        emit(
            f"Run {run_id} paused at {completed_kie_count}/{total_linked_jobs} KIE items — checkpoint saved to SQLite.",
            pct_paused,
            "paused",
        )
        return {"run_id": run_id, "status": "paused", **summary}

    db.finish_run(run_id, "completed", summary)
    emit("Run complete.", 1.0, "done")
    return {"run_id": run_id, "status": "completed", **summary}


def apply_hitl_override_and_calculate(
    db: HarnessDB,
    *,
    run_id: str,
    ledger_item_id: str,
    extraction_id: str,
    reviewer: str,
    action: str,
    override_value: Decimal | None,
    override_unit: str | None,
    rationale: str,
    reporting_year: int = 2022,
) -> dict[str, Any]:
    """Record a human HITL decision and, if approved, execute deterministic calculation."""
    review_id = db.save_hitl_review(
        run_id=run_id,
        ledger_item_id=ledger_item_id,
        extraction_id=extraction_id,
        reviewer=reviewer,
        action=action,
        override={
            "value": str(override_value) if override_value is not None else None,
            "unit": override_unit,
        },
        rationale=rationale,
    )
    if action != "approve" or override_value is None or not override_unit:
        return {"review_id": review_id, "calculated": False}

    items = {i["item_id"]: i for i in db.list_ledger_items()}
    item = items.get(ledger_item_id)
    if not item or not item.get("quantity") or not item.get("unit"):
        return {
            "review_id": review_id,
            "calculated": False,
            "error": "Ledger item missing physical quantity/unit",
        }

    extractions = {e["extraction_id"]: e for e in db.list_run_extractions(run_id)}
    ext_row = extractions.get(extraction_id)
    doc_sha = ext_row["provenance"].get("document_sha256", "0" * 64) if ext_row else "0" * 64
    doc_id = ext_row["document_id"] if ext_row else "hitl-doc"

    orig_qty = Decimal(str(item["quantity"]))
    eff_qty, eff_unit_raw, pkg_meta = _parse_packaged_purchase_unit(orig_qty, str(item["unit"]))
    purchase_unit_mapped = map_unit(eff_unit_raw)
    selected = SelectedMetric(
        value_id=f"hitl-val-{review_id}",
        source_document_sha256=doc_sha,
        source_value=override_value,
        source_unit=override_unit,
        canonical_unit=override_unit,
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        boundary_raw="cradle_to_gate",
        boundary_canonical="cradle_to_gate",
        scenario_id="scen-hitl",
        product_id=doc_id,
        product_variant_id="var-hitl",
        citation_ids=(f"hitl-review:{review_id}",),
        selection_event_id=review_id,
    )
    activity = ActivityInput(
        ledger_row_id=ledger_item_id,
        quantity_raw=str(eff_qty),
        quantity=eff_qty,
        purchase_unit_raw=eff_unit_raw,
        purchase_unit_canonical=purchase_unit_mapped.canonical,
        product_variant_id="var-hitl",
        document_id=doc_id,
        selected_metric=selected,
        scope_category=ScopeCategory.CATEGORY_1,
        scope_category_event_id=f"cat-{ledger_item_id}",
        calculation_method=CalculationMethod.SUPPLIER_SPECIFIC,
        calculation_method_event_id=f"method-hitl-{review_id}",
        reporting_year=reporting_year,
        method_rationale=f"HITL approved by {reviewer}: {rationale}",
        method_policy_version="v2-hitl-1.0",
        factor_id=selected.value_id,
        factor_boundary_status="cradle_to_gate",
        factor_source_type="hitl_verified_supplier_document",
        factor_assurance_status="reviewer_confirmed",
        included_module_ids=("A1-A3",),
        inclusion_event_ids=(review_id,),
        reviewer_decision_event_ids=(review_id,),
    )
    res = calculate_line(activity)
    calc_id = db.save_calculation(
        run_id=run_id,
        ledger_item_id=ledger_item_id,
        method=CalculationMethod.SUPPLIER_SPECIFIC.value,
        scope_category=str(res.scope_category),
        total_kg_co2e=str(res.total_kg_co2e),
        total_t_co2e=str(res.total_metric_ton_co2e),
        unit_conversion={
            "purchase_unit": purchase_unit_mapped.canonical,
            "factor_unit": override_unit,
            **pkg_meta,
        },
        trace=res.trace.model_dump(mode="json"),
        provenance={"review_id": review_id, "reviewer": reviewer, "rationale": rationale},
    )
    return {
        "review_id": review_id,
        "calc_id": calc_id,
        "calculated": True,
        "total_t_co2e": str(res.total_metric_ton_co2e),
    }
