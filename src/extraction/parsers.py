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
    r"a1[\s\-–—]*a3|upstream|core\s*process|lca\s*results|environmental\s*impact|"
    r"density|grammage|conversion\s*factor|mass\s*per|kg\s*co2)\b",
    re.IGNORECASE,
)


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


def _compact_document_for_llm(document: ParsedDocument) -> dict[str, Any]:
    """Strip bulky coordinate arrays and filter boilerplate pages on long EPDs (>8 pages)."""
    filter_pages = len(document.pages) > 8
    pages_compact = []
    for page in document.pages:
        if filter_pages and page.page_number > 3:
            page_text = " ".join(
                [*(b.text for b in page.blocks), *(c.text for t in page.tables for c in t.cells)]
            )
            if not _RELEVANT_PAGE_RE.search(page_text):
                continue
        blocks = [{"block_id": b.block_id, "text": b.text} for b in page.blocks if b.text.strip()]
        tables = []
        for tbl in page.tables:
            cells = [
                {
                    "cell_id": c.cell_id,
                    "r": c.row_index,
                    "c": c.column_index,
                    "text": c.text,
                }
                for c in tbl.cells
                if c.text.strip()
            ]
            if cells:
                tables.append(
                    {
                        "table_id": tbl.table_id,
                        "header_rows": [list(r) for r in tbl.header_rows],
                        "cells": cells,
                    }
                )
        pages_compact.append(
            {
                "page_number": page.page_number,
                "blocks": blocks,
                "tables": tables,
            }
        )
    return {
        "document_id": document.document_id,
        "document_sha256": document.document_sha256,
        "pages": pages_compact,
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
        profile=profile.model_dump(mode="json"),
        skill=skill.model_dump(mode="json"),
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
