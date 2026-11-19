from src.extraction.skills import select_skill
from src.models.enums import DocumentCategory


def test_skill_selection_uses_document_category_and_is_deterministic() -> None:
    first = select_skill(DocumentCategory.CONSTRUCTION_EPD)
    second = select_skill(DocumentCategory.CONSTRUCTION_EPD)
    assert first.skill_id == "construction_epd"
    assert first.sha256 == second.sha256
    assert select_skill(DocumentCategory.IT_EQUIPMENT_PCF).skill_id == "it_equipment_pcf"


def test_unknown_category_does_not_silently_select_a_category_skill() -> None:
    from pytest import raises

    with raises(ValueError, match="no skill"):
        select_skill(DocumentCategory.UNKNOWN)
