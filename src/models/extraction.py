"""Evidence-grounded extraction values consumed by deterministic calculation."""

from datetime import datetime
from decimal import Decimal

from pydantic import Field, model_validator

from .common import Hash256, Id, StrictModel
from .enums import CanonicalUnit, DocumentCategory, EpistemicStatus, LifecycleModule


class ConversionProperty(StrictModel):
    property_id: Id
    property_name_raw: str
    property_name_canonical: str
    value_raw: str
    value: Decimal | None = None
    unit_raw: str
    numerator_unit: CanonicalUnit | None = None
    denominator_unit: CanonicalUnit | None = None
    product_scope: str | None = None
    variant_scope: str | None = None
    citation_ids: tuple[Id, ...]
    mapping_status: str
    epistemic_status: EpistemicStatus

    @model_validator(mode="after")
    def numeric_property_has_citation(self) -> "ConversionProperty":
        if self.mapping_status == "mapped" and not self.citation_ids:
            raise ValueError("canonical property mapping requires source evidence")
        if self.value is not None and not self.citation_ids:
            raise ValueError("accepted numeric property requires a citation")
        return self


class DeclaredUnitClaim(StrictModel):
    raw_text: str
    quantity_raw: str | None = None
    quantity: Decimal | None = None
    canonical_unit: CanonicalUnit
    unit_mapping_status: str
    functional_or_declared: str
    epistemic_status: EpistemicStatus
    citation_ids: tuple[Id, ...]

    @model_validator(mode="after")
    def numeric_unit_has_citation(self) -> "DeclaredUnitClaim":
        if self.unit_mapping_status == "mapped" and not self.citation_ids:
            raise ValueError("canonical unit mapping requires source evidence")
        if self.quantity is not None and (not self.citation_ids or not self.quantity_raw):
            raise ValueError("accepted numeric declared-unit claim requires a citation")
        return self


class LifecycleValue(StrictModel):
    value_id: Id
    module: LifecycleModule
    value: Decimal
    value_raw: str
    unit_raw: str
    canonical_unit: str
    indicator_canonical: str
    product_variant_id: Id
    declared_unit_id: Id
    scenario_id: Id
    method_context: str
    display_decimals: int = Field(ge=0)
    citation_ids: tuple[Id, ...]


class SourceCitation(StrictModel):
    """Evidence pointer aligned with SPEC_01 §4 and SPEC_02 §3."""

    citation_id: Id
    document_id: Id
    document_sha256: Hash256
    source_artifact_id: Id
    page_number: int | None = Field(default=None, ge=1)
    coordinate_space: str = "pdf_points_unrotated_top_left"
    page_width: Decimal | None = None
    page_height: Decimal | None = None
    bbox: tuple[Decimal, Decimal, Decimal, Decimal] | None = None
    element_id: Id | None = None
    table_id: Id | None = None
    row_index: int | None = Field(default=None, ge=0)
    column_index: int | None = Field(default=None, ge=0)
    html_url: str | None = None
    html_content_sha256: Hash256 | None = None
    xlsx_sheet: str | None = None
    xlsx_range: str | None = None
    text_excerpt: str

    @model_validator(mode="after")
    def evidence_location_is_valid(self) -> "SourceCitation":
        if not any(
            (self.page_number, self.element_id, self.table_id, self.html_url, self.xlsx_sheet)
        ):
            raise ValueError(
                "citation must identify a page, element, table, HTML source, or workbook sheet"
            )
        if self.bbox is not None:
            if self.page_width is None or self.page_height is None:
                raise ValueError("citation bounding box requires page dimensions")
            x0, y0, x1, y1 = self.bbox
            if (
                not all(
                    value.is_finite() for value in (*self.bbox, self.page_width, self.page_height)
                )
                or self.page_width <= 0
                or self.page_height <= 0
                or x0 < 0
                or y0 < 0
                or x1 > self.page_width
                or y1 > self.page_height
                or x0 >= x1
                or y0 >= y1
            ):
                raise ValueError("citation bounding box must be finite and within page bounds")
        return self


class LifecycleClaim(StrictModel):
    """Raw and proposed normalized source claim; it contains no calculated value."""

    value_id: Id
    indicator_raw: str
    indicator_canonical: str
    module_raw: str
    module_canonical: str
    value_raw: str
    value: Decimal | None = None
    unit_raw: str
    unit_canonical: str | None = None
    product_variant_id: Id | None = None
    scenario_id: Id | None = None
    reported_method: str | None = None
    reporting_period: str | None = None
    geography: str | None = None
    technology_representativeness: str | None = None
    assurance_status: str | None = None
    assurance_type: str | None = None
    primary_data_share: Decimal | None = None
    secondary_data_share: Decimal | None = None
    allocation_basis: str | None = None
    boundary_raw: str | None = None
    citation_ids: tuple[Id, ...]
    mapping_status: str = "unmapped"
    epistemic_status: EpistemicStatus = EpistemicStatus.REPORTED
    parse_notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def cited_numeric_source(self) -> "LifecycleClaim":
        if self.mapping_status == "mapped" and not self.citation_ids:
            raise ValueError("canonical lifecycle mapping requires source evidence")
        if self.value is not None and not self.citation_ids:
            raise ValueError("accepted numeric claim requires a citation")
        if self.mapping_status == "mapped" and (
            self.indicator_canonical in {"unknown", "unmapped"}
            or self.module_canonical in {"unknown", "unmapped"}
            or self.unit_canonical is None
        ):
            raise ValueError("mapped claim requires canonical indicator, module, and unit")
        return self


class ProductVariantClaim(StrictModel):
    variant_id: Id
    product_name_raw: str
    manufacturer_raw: str | None = None
    model_or_sku_raw: str | None = None
    attributes: dict[str, str] = Field(default_factory=dict)
    citation_ids: tuple[Id, ...]

    @model_validator(mode="after")
    def product_variant_is_cited(self) -> "ProductVariantClaim":
        if not self.citation_ids:
            raise ValueError("product variant claim requires source evidence")
        return self


class ExtractionUncertainty(StrictModel):
    code: str
    severity: str
    message: str
    affected_field_paths: tuple[str, ...]
    citation_ids: tuple[Id, ...] = ()
    alternatives: tuple[str, ...] = ()


class EPDExtractionResult(StrictModel):
    """Phase 3 extraction contract. Distinct from the SPEC_03 calculation handover."""

    extraction_id: Id
    document_id: Id
    document_sha256: Hash256
    category: DocumentCategory
    decision_purpose: str
    extraction_profile_id: Id
    extraction_profile_version: str
    extraction_profile_sha256: Hash256 | None = None
    skill_id: Id
    skill_version: str
    skill_sha256: Hash256
    schema_version: str
    model_provider: str
    model_id: str
    model_version_or_digest: str
    prompt_sha256: Hash256 | None = None
    inference_parameters: dict[str, str | int | Decimal | bool | None]
    generated_at: datetime
    report_title: str | None = None
    report_id: str | None = None
    manufacturer: str | None = None
    product_variants: tuple[ProductVariantClaim, ...] = ()
    declared_units: tuple[DeclaredUnitClaim, ...] = ()
    conversion_properties: tuple[ConversionProperty, ...] = ()
    lifecycle_values: tuple[LifecycleClaim, ...] = ()
    reported_metadata: dict[str, str | None] = Field(default_factory=dict)
    citations: tuple[SourceCitation, ...]
    uncertainties: tuple[ExtractionUncertainty, ...] = ()
    confidence_components: dict[str, Decimal] = Field(default_factory=dict)
    composite_confidence: Decimal = Field(default=Decimal("0"), ge=0, le=1)
    validation_status: str
    attempt_number: int = Field(ge=1, le=3)

    @model_validator(mode="after")
    def references_resolve_and_match_document(self) -> "EPDExtractionResult":
        citations = {item.citation_id: item for item in self.citations}
        if len(citations) != len(self.citations):
            raise ValueError("citation IDs must be unique")
        for citation in self.citations:
            if (
                citation.document_id != self.document_id
                or citation.document_sha256 != self.document_sha256
            ):
                raise ValueError("citation document identity does not match extraction")
        referenced = {
            citation_id for claim in self.lifecycle_values for citation_id in claim.citation_ids
        }
        referenced.update(
            citation_id
            for claim in self.conversion_properties
            for citation_id in claim.citation_ids
        )
        referenced.update(
            citation_id for claim in self.declared_units for citation_id in claim.citation_ids
        )
        referenced.update(cid for variant in self.product_variants for cid in variant.citation_ids)
        if not referenced.issubset(citations):
            raise ValueError("all extraction citation IDs must resolve")
        return self
