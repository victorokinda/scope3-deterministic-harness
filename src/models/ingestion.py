"""Minimal immutable ingestion/evidence contracts used by existing handovers."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, model_validator

from .common import Hash256, Id, StrictModel
from .enums import DocumentCategory


class ParseArtifact(StrictModel):
    artifact_id: Id
    document_id: Id
    document_sha256: Hash256
    parser_name: str
    parser_version: str
    configuration_sha256: Hash256
    artifact_sha256: Hash256
    created_at: datetime
    status: str


class PageSpanBox(StrictModel):
    document_id: Id
    page_number: int = Field(ge=1)
    page_width: Decimal = Field(gt=0)
    page_height: Decimal = Field(gt=0)
    bbox: tuple[Decimal, Decimal, Decimal, Decimal]
    coordinate_space: str = "pdf_points_unrotated_top_left"
    original_bbox: tuple[Decimal, Decimal, Decimal, Decimal] | None = None
    original_frame: str = "pdf_points_unrotated_top_left"
    original_rotation: int = 0
    rotation_transform: tuple[Decimal, ...] | None = None
    text_excerpt: str = ""
    element_id: str | None = None
    table_id: str | None = None
    row_index: int | None = None
    column_index: int | None = None

    @model_validator(mode="after")
    def coordinates_in_bounds(self) -> "PageSpanBox":
        x0, y0, x1, y1 = self.bbox
        original_values = self.original_bbox or self.bbox
        if (
            not all(
                value.is_finite()
                for value in (
                    self.page_width,
                    self.page_height,
                    *self.bbox,
                    *original_values,
                    *(self.rotation_transform or ()),
                )
            )
            or self.original_rotation not in {0, 90, 180, 270}
            or x0 < 0
            or y0 < 0
            or x1 > self.page_width
            or y1 > self.page_height
            or x0 >= x1
            or y0 >= y1
        ):
            raise ValueError("bounding box must be ordered and within the page")
        return self


class DocumentRegistry(StrictModel):
    document_id: Id
    sha256: Hash256
    original_filename: str
    media_type: str
    byte_length: int = Field(ge=0)
    ingested_at: datetime
    source_uri: str | None = None
    upload_actor: str | None = None
    document_category: DocumentCategory = DocumentCategory.UNKNOWN
    parser_name: str
    parser_version: str
    parse_status: str
    artifact_uri: str
    issuer: str | None = None
    program_operator: str | None = None
    report_title: str | None = None
    report_id: str | None = None
    manufacturer: str | None = None
    manufacturing_site: str | None = None
    product_model: str | None = None
    geography: str | None = None
    publication_date: date | None = None
    validity_start_date: date | None = None
    validity_end_date: date | None = None
    language: str | None = None
    standard_or_method: str | None = None
    supersedes_document_id: str | None = None

    @model_validator(mode="after")
    def stable_identity_and_intake_actor(self) -> "DocumentRegistry":
        from uuid import UUID

        try:
            UUID(self.document_id)
        except ValueError as exc:
            raise ValueError("document_id must be a stable UUID") from exc
        if not self.source_uri and not self.upload_actor:
            raise ValueError("source_uri or upload_actor is required")
        offset = self.ingested_at.utcoffset()
        if offset is None or offset.total_seconds() != 0:
            raise ValueError("ingested_at must be UTC")
        return self


class LedgerRow(StrictModel):
    ledger_row_id: Id
    project_id: Id
    supplier_id: str | None = None
    description: str
    quantity_raw: str
    quantity: Decimal
    purchase_unit_raw: str
    purchase_date: str | None = None
    acquisition_date: str | None = None
    reporting_year: int | None = Field(default=None, ge=1900, le=9999)
    currency: str | None = None
    spend_amount_raw: str | None = None
    accounting_classification: str | None = None
    accounting_policy_reference: str | None = None
    document_ids: tuple[str, ...] = ()
    source_file: str
    source_file_sha256: Hash256
    source_row_number: int = Field(ge=1)
    source_citation_id: str
    raw_values: dict[str, str]

    @model_validator(mode="after")
    def finite_quantity(self) -> "LedgerRow":
        if not self.quantity.is_finite():
            raise ValueError("quantity must be finite")
        return self
