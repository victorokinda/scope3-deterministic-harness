"""Prompt-input preparation and strict profile field selection."""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import Field

# Public aliases preserve the ingestion parser's stable structured contracts.
from ..ingestion.parsers import (
    ParsedDocument,
)
from ..models.common import StrictModel
from ..models.config import ModelConfig
from ..models.extraction import (
    ConversionProperty,
    DeclaredUnitClaim,
    ExtractionUncertainty,
    LifecycleClaim,
    ProductVariantClaim,
    SourceCitation,
)
from .profiles import ExtractionProfile
from .skills import ClimateSkill

_RELEVANT_PAGE_RE = re.compile(
    r"\b(gwp|co2|climate\s*change|global\s*warming|declared\s*unit|functional\s*unit|"
    r"unità\s*dichiarata|unidad\s*declarada|impatti\s*ambientali|potenziali\s*impatti|"
    r"cambiamento\s*climatico|riscaldamento\s*globale|impact\s*category\s*indicators|"
    r"environmental\s*performance\s*indicators|"
    r"a1[\s\-–—]*a3|upstream|core\s*process|lca\s*results|environmental\s*impact|"
    r"density|grammage|conversion\s*factor|mass\s*per|kg\s*co2)\b",
    re.IGNORECASE,
)
_GWP_PAGE_RE = re.compile(
    r"(gwp|global\s*warming|climate\s*change|potenziali\s*impatti|cambiamento\s*climatico|"
    r"riscaldamento\s*globale|calentamiento\s*global|impact\s*category\s*indicators|"
    r"environmental\s*performance\s*indicators|kg\s*co\s*2|co2\s*eq|co₂\s*eq|a1[\s\-–—]*a3)",
    re.IGNORECASE,
)
_UNIT_SPEC_RE = re.compile(
    r"(declared\s*unit|functional\s*unit|reference\s*(?:flow|unit)|product\s*unit|"
    r"unit\s*of\s*declaration|unità\s*dichiarata|unidad\s*declarada|"
    r"density|densit|grammage|mass\s*per|kg/m2|g/m2|kg/m3|"
    r"product\s*weight|net\s*weight|composition|composizione|"
    r"\b1\s*(?:m2|m²|m3|m³|kg|tonne|metric\s*ton|ft2|sq\s*ft|piece)\b)",
    re.IGNORECASE,
)
_DECIMAL_OR_SCI_RE = re.compile(r"[+-]?\d+[.,]\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]\d+")


@dataclass(frozen=True)
class ExtractionRequest:
    document: dict[str, Any]
    profile: dict[str, Any]
    skill: dict[str, Any]
    model: dict[str, Any]
    repair_instruction: str | None = None


class ExtractionPayload(StrictModel):
    """Strict provider response shape, separate from server-owned run metadata."""

    report_title: str | None = None
    report_id: str | None = None
    manufacturer: str | None = None
    product_variants: tuple[ProductVariantClaim, ...] = ()
    declared_units: tuple[DeclaredUnitClaim, ...] = ()
    conversion_properties: tuple[ConversionProperty, ...] = ()
    lifecycle_values: tuple[LifecycleClaim, ...] = ()
    reported_metadata: dict[str, str | None] = Field(default_factory=dict)
    citations: tuple[SourceCitation, ...] = ()
    uncertainties: tuple[ExtractionUncertainty, ...] = ()
    confidence_components: dict[str, Decimal] = Field(default_factory=dict)
    composite_confidence: Decimal = Decimal("0")
    validation_status: str = "needs_review"


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _table_to_markdown(tbl: Any) -> str:
    """Serialize a LayoutTable into a compact pipe-delimited Markdown table preserving headers."""
    rows_map: dict[int, list[tuple[int, str]]] = {}
    for cell in tbl.cells:
        clean = _norm_ws(cell.text).replace("|", "/")
        rows_map.setdefault(int(cell.row_index), []).append((int(cell.column_index), clean))
    if not rows_map:
        return ""
    lines: list[str] = []
    sorted_row_ids = sorted(rows_map)
    first_row_cols = [
        txt for _, txt in sorted(rows_map[sorted_row_ids[0]], key=lambda item: item[0])
    ]
    for hrow in getattr(tbl, "header_rows", ()) or ():
        h_clean = [_norm_ws(str(x)).replace("|", "/") for x in hrow]
        if any(h_clean) and h_clean != first_row_cols:
            lines.append("| " + " | ".join(h_clean) + " |")
    for row_idx in sorted_row_ids:
        cols = [txt for _, txt in sorted(rows_map[row_idx], key=lambda item: item[0])]
        if any(cols):
            lines.append("| " + " | ".join(cols) + " |")
    return "\n".join(lines)


def _dedupe_blocks_against_tables(blocks: tuple[Any, ...], tables: list[Any]) -> str:
    """Join block text while dropping lines already verbatim inside the page's Markdown tables."""
    cell_tokens: set[str] = set()
    for tbl in tables:
        for cell in tbl.cells:
            norm = _norm_ws(cell.text)
            if len(norm) >= 3:
                cell_tokens.add(norm)
    kept_lines: list[str] = []
    seen_lines: set[str] = set()
    for blk in blocks:
        for raw_line in blk.text.splitlines():
            norm = _norm_ws(raw_line)
            if not norm or norm in seen_lines:
                continue
            if cell_tokens and norm in cell_tokens:
                continue
            seen_lines.add(norm)
            kept_lines.append(norm)
    return "\n".join(kept_lines)


MAX_COMPACT_DOC_CHARS = 60_000


def _select_relevant_pages(document: ParsedDocument) -> set[int]:
    """Deterministically score & select cover/unit/impact-table pages on long EPDs (>6 pages)."""
    all_page_nums = {p.page_number for p in document.pages}
    if len(document.pages) <= 6:
        return all_page_nums

    derived_by_page: dict[int, list[Any]] = {}
    vlm_derived_pages: set[int] = set()
    for dtbl in document.derived_tables:
        pno = int(dtbl.page_number)
        derived_by_page.setdefault(pno, []).append(dtbl)
        if str(getattr(dtbl, "table_id", "")).startswith("vlm-"):
            vlm_derived_pages.add(pno)

    keep: set[int] = set()
    if document.pages:
        keep.add(document.pages[0].page_number)  # Always keep page 1 (cover/title)
    if len(document.pages) >= 2:
        keep.add(document.pages[1].page_number)  # Always keep page 2 (general info / declared unit)
    # Only unconditionally keep VLM-transcribed tables (or small <=4-page derived sets);
    # large PyMuPDF derived-table sets (e.g. 100-page concrete mix catalogs) must be scored normally.
    if vlm_derived_pages:
        keep.update(vlm_derived_pages)
    elif len(derived_by_page) <= 4:
        keep.update(derived_by_page.keys())

    unit_scores: list[tuple[int, int]] = []
    impact_scores: list[tuple[int, int]] = []
    regex_fallback: set[int] = set()

    for page in document.pages:
        pno = page.page_number
        page_tables = [*page.tables, *derived_by_page.get(pno, [])]
        page_text = "\n".join(
            [*(b.text for b in page.blocks), *(c.text for t in page_tables for c in t.cells)]
        )
        if _RELEVANT_PAGE_RE.search(page_text):
            regex_fallback.add(pno)
        if pno == document.pages[0].page_number:
            continue

        num_hits = len(_DECIMAL_OR_SCI_RE.findall(page_text))
        gwp_hits = len(_GWP_PAGE_RE.findall(page_text))
        unit_hits = len(_UNIT_SPEC_RE.findall(page_text))
        has_tables = len(page_tables) > 0

        if unit_hits > 0:
            u_score = unit_hits * 3 + (2 if num_hits >= 1 else 0) + (2 if pno <= 5 else 0)
            unit_scores.append((u_score, pno))

        if gwp_hits > 0 and (num_hits >= 3 or has_tables):
            # Strongly favor actual results tables over prose/glossary/interpretation pages
            i_score = (
                min(gwp_hits, 8) * 4
                + min(num_hits, 25) * 2
                + (15 if has_tables else 0)
                - (8 if not has_tables and num_hits < 5 else 0)
            )
            impact_scores.append((i_score, pno))

    for _, pno in sorted(unit_scores, reverse=True)[:3]:
        keep.add(pno)
    top_impact = [pno for _, pno in sorted(impact_scores, reverse=True)[:4]]
    for pno in top_impact:
        keep.add(pno)
        # Keep immediate continuation page if it holds dense scientific-notation table spillovers
        nxt = pno + 1
        if nxt in all_page_nums and nxt not in keep:
            nxt_page = next((p for p in document.pages if p.page_number == nxt), None)
            if nxt_page is not None:
                nxt_txt = " ".join(
                    [
                        *(b.text for b in nxt_page.blocks),
                        *(c.text for t in nxt_page.tables for c in t.cells),
                    ]
                )
                if len(re.findall(r"[+-]?\d+[.,]\d+[eE][+-]?\d+", nxt_txt)) >= 6:
                    keep.add(nxt)

    # Safety fallback: if no high-confidence numeric GWP page was scored, include top regex matches
    if not impact_scores:
        keep.update(pno for pno in all_page_nums if pno <= 3)
        keep.update(sorted(regex_fallback)[:6])

    return keep


def _entry_char_size(entry: dict[str, Any]) -> int:
    size = len(str(entry.get("text", "")))
    for tbl in entry.get("tables", ()):
        size += len(str(tbl.get("md", ""))) + len(str(tbl.get("id", ""))) + 20
    return size + 32


def _truncate_page_entry(entry: dict[str, Any], budget: int) -> dict[str, Any] | None:
    """Trim oversized page text/tables to fit remaining character budget."""
    if budget < 250:
        return None
    out: dict[str, Any] = {"page": entry["page"]}
    remaining = budget - 48
    text = str(entry.get("text", ""))
    tables = list(entry.get("tables", ()))
    if tables:
        text_cap = min(len(text), max(400, remaining // 3))
    else:
        text_cap = remaining
    if len(text) > text_cap:
        out["text"] = text[: max(text_cap - 18, 0)] + " ... [truncated]"
    else:
        out["text"] = text
    remaining -= len(out["text"])
    kept_tables: list[dict[str, str]] = []
    for tbl in tables:
        if remaining < 120:
            break
        md = str(tbl.get("md", ""))
        if len(md) > remaining - 32:
            md = md[: max(remaining - 50, 0)] + "\n... [truncated]"
        kept_tables.append({"id": str(tbl.get("id", "")), "md": md})
        remaining -= len(md) + 24
    if kept_tables:
        out["tables"] = kept_tables
    return out


def _compact_document_for_llm(
    document: ParsedDocument,
    *,
    max_chars: int = MAX_COMPACT_DOC_CHARS,
) -> dict[str, Any]:
    """Compress ParsedDocument via Markdown tables, page scoring, and a hard character cap."""
    selected_pages = _select_relevant_pages(document)
    derived_by_page: dict[int, list[Any]] = {}
    for dtbl in document.derived_tables:
        derived_by_page.setdefault(int(dtbl.page_number), []).append(dtbl)

    pages_compact: list[dict[str, Any]] = []
    used_chars = 0
    truncated = False
    for page in document.pages:
        if page.page_number not in selected_pages:
            continue
        page_tables = [*page.tables, *derived_by_page.get(page.page_number, [])]
        md_tables = []
        for tbl in page_tables:
            md = _table_to_markdown(tbl)
            if md:
                md_tables.append({"id": tbl.table_id, "md": md})
        deduped_text = _dedupe_blocks_against_tables(page.blocks, page_tables)
        entry: dict[str, Any] = {
            "page": page.page_number,
            "text": deduped_text,
        }
        if md_tables:
            entry["tables"] = md_tables

        entry_size = _entry_char_size(entry)
        if used_chars + entry_size <= max_chars:
            pages_compact.append(entry)
            used_chars += entry_size
        else:
            trimmed = _truncate_page_entry(entry, max_chars - used_chars)
            if trimmed is not None:
                pages_compact.append(trimmed)
                used_chars += _entry_char_size(trimmed)
            truncated = True
            break

    result: dict[str, Any] = {
        "document_id": document.document_id,
        "document_sha256": document.document_sha256,
        "total_pages": len(document.pages),
        "pages": pages_compact,
    }
    omitted = len(document.pages) - len(pages_compact)
    if omitted > 0 or truncated:
        result["omitted_pages"] = omitted
        result["prompt_truncated"] = truncated
    return result


def _compact_skill_for_llm(skill: ClimateSkill) -> dict[str, Any]:
    """Project ClimateSkill to runtime-only extraction rules (omit sha256/rubric/fixture metadata)."""
    return {
        "skill_id": skill.skill_id,
        "version": skill.version,
        "shared_core_rules": list(skill.shared_core_rules),
        "terminology_rules": list(skill.terminology_rules),
        "indicator_rules": list(skill.indicator_rules),
        "variant_scenario_rules": list(skill.variant_scenario_rules),
        "prohibited_inferences": list(skill.prohibited_inferences),
        "abstentions": list(skill.abstentions),
        "examples": list(skill.examples),
    }


def build_extraction_request(
    document: ParsedDocument,
    profile: ExtractionProfile,
    skill: ClimateSkill,
    model_config: ModelConfig,
    repair_instruction: str | None = None,
) -> ExtractionRequest:
    return ExtractionRequest(
        document=_compact_document_for_llm(document),
        profile={
            "purpose": profile.purpose,
            "requested_fields": list(profile.requested_fields),
            "decimal_separator": profile.decimal_separator,
            "thousands_separator": profile.thousands_separator,
        },
        skill=_compact_skill_for_llm(skill),
        model={
            "provider": model_config.provider,
            "model_id": model_config.model_id,
            "model_version": model_config.model_version,
            "temperature": "0",
            "seed": model_config.seed,
        },
        repair_instruction=repair_instruction,
    )


def select_requested_fields(payload: dict[str, Any], profile: ExtractionProfile) -> dict[str, Any]:
    allowed = {
        "report_title",
        "report_id",
        "manufacturer",
        "product_variants",
        "declared_units",
        "conversion_properties",
        "lifecycle_values",
        "reported_metadata",
        "citations",
        "uncertainties",
        "confidence_components",
        "composite_confidence",
        "validation_status",
    }
    requested = set(profile.requested_fields)
    if not requested.issubset(allowed):
        raise ValueError(f"profile requests unsupported fields: {sorted(requested - allowed)}")
    result: dict[str, Any] = {}
    for field in requested:
        if field in payload:
            result[field] = payload[field]
    # Evidence and uncertainty are never discarded because they support replay and abstention.
    result["citations"] = payload.get("citations", [])
    result["uncertainties"] = payload.get("uncertainties", [])
    return result
