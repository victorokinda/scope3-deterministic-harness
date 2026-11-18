from decimal import Decimal

import pytest
from pydantic import ValidationError
from src.models.ingestion import PageSpanBox, ParseArtifact


def test_hash_requires_lowercase_sha256() -> None:
    with pytest.raises(ValidationError):
        ParseArtifact(
            artifact_id="a",
            document_id="d",
            document_sha256="A" * 64,
            parser_name="p",
            parser_version="1",
            configuration_sha256="a" * 64,
            artifact_sha256="b" * 64,
            created_at="2026-01-01T00:00:00Z",
            status="ok",
        )


def test_models_forbid_extra_fields_and_are_frozen() -> None:
    with pytest.raises(ValidationError):
        PageSpanBox(
            document_id="d",
            page_number=1,
            page_width=Decimal("10"),
            page_height=Decimal("10"),
            bbox=(Decimal("1"), Decimal("1"), Decimal("9"), Decimal("9")),
            extra="no",
        )
    box = PageSpanBox(
        document_id="d",
        page_number=1,
        page_width=Decimal("10"),
        page_height=Decimal("10"),
        bbox=(Decimal("1"), Decimal("1"), Decimal("9"), Decimal("9")),
    )
    with pytest.raises(ValidationError):
        box.page_number = 2


def test_coordinate_bounds_are_checked() -> None:
    with pytest.raises(ValidationError):
        PageSpanBox(
            document_id="d",
            page_number=1,
            page_width=Decimal("10"),
            page_height=Decimal("10"),
            bbox=(Decimal("1"), Decimal("1"), Decimal("11"), Decimal("9")),
        )


def test_invalid_triage_transition_is_rejected() -> None:
    from src.models.enums import TriageState
    from src.models.lineage import DecisionEvent

    with pytest.raises(ValidationError):
        DecisionEvent(
            event_id="e",
            event_type="state_change",
            case_id="c",
            project_id="p",
            actor_type="system",
            actor_id="worker",
            timestamp="2026-01-01T00:00:00Z",
            new_state_hash="a" * 64,
            reason_code="test",
            rationale="test",
            prior_state=TriageState.BLOCKED,
            resulting_state=TriageState.CALCULATED,
        )
