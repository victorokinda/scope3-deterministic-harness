import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.ui.queue import ReviewAction, ReviewCase, ReviewStore


def test_review_action_is_validated_and_append_only(tmp_path):
    store = ReviewStore(tmp_path / "events.jsonl")
    case = ReviewCase(case_id="c1", project_id="p1", state="IN_REVIEW", version=1)
    action = ReviewAction(
        actor_id="reviewer-1",
        action="abstain",
        reason_code="OTHER",
        rationale="insufficient evidence",
        no_additional_evidence=True,
    )
    updated = store.apply(case, action, timestamp=datetime(2026, 1, 1, tzinfo=UTC))
    assert updated.state == "REVIEWED_ABSTAINED" and updated.version == 2
    assert len(store.events()) == 1
    with pytest.raises(ValueError):
        store.apply(case, action, timestamp=datetime(2026, 1, 1, tzinfo=UTC))


def test_approval_revalidates_and_records_new_calculation_version(tmp_path):
    manifest = json.loads(Path("tests/fixtures/manifests/clean-a1-a3.json").read_text())
    original = json.dumps(manifest, sort_keys=True)
    store = ReviewStore(tmp_path / "events.jsonl")
    case = ReviewCase("case-clean", "project-clean", "IN_REVIEW", 1, manifest)
    action = ReviewAction(
        actor_id="reviewer-2",
        action="accept",
        reason_code="OTHER",
        rationale="Evidence supports the stored handover.",
        evidence_ids=("fixture-citation",),
    )
    updated = store.apply(case, action, timestamp=datetime(2026, 1, 1, tzinfo=UTC))
    assert updated.state == "CALCULATED" and updated.version == 3
    events = store.events()
    assert [event["event_type"] for event in events] == [
        "reviewer_decision",
        "revalidation_calculation",
    ]
    assert events[-1]["new_values"]["calculation"]
    assert json.dumps(manifest, sort_keys=True) == original
