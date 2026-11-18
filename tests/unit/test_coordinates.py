from decimal import Decimal

import pytest
from pydantic import ValidationError
from src.exceptions import ContractError
from src.ingestion.coordinates import normalize_pdf_box
from src.models.ingestion import PageSpanBox


def test_page_box_rejects_non_finite_and_inverted_values() -> None:
    with pytest.raises(ValidationError):
        PageSpanBox(
            document_id="d",
            page_number=1,
            page_width=Decimal("10"),
            page_height=Decimal("10"),
            bbox=(Decimal("NaN"), Decimal("1"), Decimal("9"), Decimal("9")),
        )
    with pytest.raises(ContractError):
        normalize_pdf_box((5, 1, 4, 3), 10, 10)


def test_rotated_top_left_box_is_normalized_to_unrotated_page() -> None:
    normalized = normalize_pdf_box((20, 30, 60, 50), 100, 200, rotation=90)
    assert normalized.bbox == (Decimal("30"), Decimal("140"), Decimal("50"), Decimal("180"))
    assert normalized.original_rotation == 90
