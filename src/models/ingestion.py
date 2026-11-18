"""Minimal immutable ingestion/evidence contracts used by existing handovers."""

from datetime import datetime
from decimal import Decimal

from pydantic import Field, model_validator

from .common import Hash256, Id, StrictModel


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

    @model_validator(mode="after")
    def coordinates_in_bounds(self) -> "PageSpanBox":
        x0, y0, x1, y1 = self.bbox
        if (
            x0 < 0
            or y0 < 0
            or x1 > self.page_width
            or y1 > self.page_height
            or x0 >= x1
            or y0 >= y1
        ):
            raise ValueError("bounding box must be ordered and within the page")
        return self
