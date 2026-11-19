"""PDF coordinate normalization and validation."""

from decimal import Decimal
from typing import NamedTuple

from ..exceptions import ContractError, ExceptionMetadata
from ..models.enums import ExceptionCode
from ..models.ingestion import PageSpanBox


class NormalizedBox(NamedTuple):
    bbox: tuple[Decimal, Decimal, Decimal, Decimal]
    page_width: Decimal
    page_height: Decimal
    original_bbox: tuple[Decimal, Decimal, Decimal, Decimal]
    original_rotation: int
    rotation_transform: tuple[Decimal, ...]


def _coordinate_error(message: str) -> ContractError:
    return ContractError(
        ExceptionMetadata(
            ExceptionCode.COORDINATE_INVALID,
            message,
            (),
            False,
            "Review the source page frame and parser coordinate metadata.",
        )
    )


def normalize_pdf_box(
    bbox: tuple[
        float | int | Decimal, float | int | Decimal, float | int | Decimal, float | int | Decimal
    ],
    page_width: float | int | Decimal,
    page_height: float | int | Decimal,
    *,
    rotation: int = 0,
) -> NormalizedBox:
    """Convert a top-left box on a displayed rotated page to unrotated PDF points."""
    if rotation not in (0, 90, 180, 270):
        raise _coordinate_error("PDF rotation must be 0, 90, 180, or 270 degrees")
    values = tuple(Decimal(str(value)) for value in bbox)
    width, height = Decimal(str(page_width)), Decimal(str(page_height))
    if not all(value.is_finite() for value in (*values, width, height)):
        raise _coordinate_error("coordinates and page dimensions must be finite")
    x0, y0, x1, y1 = values
    if width <= 0 or height <= 0 or x0 < 0 or y0 < 0 or x0 >= x1 or y0 >= y1:
        raise _coordinate_error("bounding box must be ordered, nonnegative, and on a positive page")
    if rotation == 0:
        result = (x0, y0, x1, y1)
        transform = (Decimal(1), Decimal(0), Decimal(0), Decimal(1), Decimal(0), Decimal(0))
    elif rotation == 90:
        result = (y0, height - x1, y1, height - x0)
        transform = (Decimal(0), Decimal(-1), Decimal(1), Decimal(0), Decimal(0), height)
    elif rotation == 180:
        result = (width - x1, height - y1, width - x0, height - y0)
        transform = (Decimal(-1), Decimal(0), Decimal(0), Decimal(-1), width, height)
    else:
        result = (width - y1, x0, width - y0, x1)
        transform = (Decimal(0), Decimal(1), Decimal(-1), Decimal(0), width, Decimal(0))
    # Rotated display dimensions are swapped relative to the unrotated frame.
    bounds_width, bounds_height = (height, width) if rotation in (90, 270) else (width, height)
    if x1 > bounds_width or y1 > bounds_height:
        raise _coordinate_error("bounding box is outside the displayed page")
    rx0, ry0, rx1, ry1 = result
    if rx0 < 0 or ry0 < 0 or rx1 > width or ry1 > height or rx0 >= rx1 or ry0 >= ry1:
        raise _coordinate_error("normalized bounding box is outside the unrotated page")
    original = (values[0], values[1], values[2], values[3])
    return NormalizedBox(result, width, height, original, rotation, transform)


def page_span_box(
    document_id: str,
    page_number: int,
    normalized: NormalizedBox,
    *,
    text_excerpt: str = "",
    element_id: str | None = None,
) -> PageSpanBox:
    return PageSpanBox(
        document_id=document_id,
        page_number=page_number,
        page_width=normalized.page_width,
        page_height=normalized.page_height,
        bbox=normalized.bbox,
        original_bbox=normalized.original_bbox,
        original_rotation=normalized.original_rotation,
        rotation_transform=normalized.rotation_transform,
        text_excerpt=text_excerpt,
        element_id=element_id,
    )
