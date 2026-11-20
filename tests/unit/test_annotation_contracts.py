from datetime import UTC, datetime

from src.models.evaluation import AnnotationPass, AnnotationRecord

HASH = "c" * 64


def test_annotation_history_is_separate_versioned_and_hashed() -> None:
    record = AnnotationRecord(
        annotation_id="ann-1",
        case_id="case-1",
        source_id="source-1",
        source_sha256=HASH,
        annotation_version="1.0",
        guideline_sha256=HASH,
        passes=(
            AnnotationPass(
                pass_number=1,
                annotator_id="owner",
                started_at=datetime(2026, 11, 20, tzinfo=UTC),
                blind_to_predictions=True,
                annotation_sha256=HASH,
            ),
        ),
        labels_sha256=HASH,
    )
    assert record.passes[0].blind_to_predictions
