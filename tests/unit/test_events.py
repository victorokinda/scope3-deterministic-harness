from src.lineage.events import make_event
from src.lineage.manifest import create_manifest
from src.lineage.verify import verify_manifest


def test_event_hash_and_manifest_chain_verify() -> None:
    event = make_event(
        event_id="e1",
        event_type="decision",
        case_id="c",
        project_id="p",
        reason_code="TEST",
        rationale="test",
        timestamp=__import__("datetime").datetime(2026, 1, 1, tzinfo=__import__("datetime").UTC),
    )
    manifest = create_manifest(
        run_id="r",
        case_id="c",
        project_id="p",
        state="NEEDS_REVIEW",
        events=[event.model_dump(mode="json")],
        handover=None,
        result=None,
        failures=[],
    )
    assert verify_manifest(manifest) == []


def test_transition_state_gate_blocks_calculation() -> None:
    import pytest
    from src.models.enums import TriageState
    from src.pipeline.state import transition

    with pytest.raises(ValueError, match="invalid pipeline transition"):
        transition(TriageState.BLOCKED, TriageState.CALCULATED)
