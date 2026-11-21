"""Prompt-input preparation and strict profile field selection."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import Field

# Public aliases preserve the ingestion parser's stable structured contracts.
from ..ingestion.parsers import (  # noqa: E402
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


def build_extraction_request(
    document: ParsedDocument,
    profile: ExtractionProfile,
    skill: ClimateSkill,
    model_config: ModelConfig,
    repair_instruction: str | None = None,
) -> ExtractionRequest:
    return ExtractionRequest(
        document=document.to_dict(),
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
