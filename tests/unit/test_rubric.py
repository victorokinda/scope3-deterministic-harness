from decimal import Decimal

from src.verification.rubric import DEFAULT_RUBRIC, score_rubric


def test_rubric_is_reproducible_and_uses_spec_weights() -> None:
    first = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    second = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    assert first == second
    assert first.theta == Decimal("1.000000")
    assert first.weights == {"M": Decimal("0.30"), "B": Decimal("0.35"), "F": Decimal("0.35")}


def test_threshold_is_inclusive_at_ninety_percent() -> None:
    score = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    assert score.theta >= Decimal("0.90")
