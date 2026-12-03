from decimal import Decimal

from src.verification.rubric import DEFAULT_RUBRIC, RUBRIC_V1, RUBRIC_V2, score_rubric


def test_rubric_is_reproducible_and_uses_spec_weights() -> None:
    first = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    second = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    assert first == second
    assert first.theta == Decimal("1.000000")
    assert first.weights == {"M": Decimal("0.30"), "B": Decimal("0.35"), "F": Decimal("0.35")}


def test_threshold_is_inclusive_at_ninety_percent() -> None:
    score = score_rubric({item.criterion_id: True for item in DEFAULT_RUBRIC.criteria})
    assert score.theta >= Decimal("0.90")


def test_rubric_v2_partial_credit_math_and_v1_continuity() -> None:
    assert DEFAULT_RUBRIC == RUBRIC_V2
    assert DEFAULT_RUBRIC.version == "2.0.0"
    assert RUBRIC_V1.version == "1.0.0"

    base: dict[str, bool | str] = {item.criterion_id: True for item in RUBRIC_V2.criteria}
    one_b_partial = score_rubric({**base, "B_CLAIM_SUPPORT": "partial"})
    assert one_b_partial.component_scores["B"] == Decimal("0.833333")
    assert one_b_partial.theta == Decimal("0.941667")
    assert one_b_partial.theta >= Decimal("0.90")

    two_b_partials = score_rubric(
        {**base, "B_CLAIM_SUPPORT": "partial", "B_VARIANT_SCENARIO": "partial"}
    )
    assert two_b_partials.component_scores["B"] == Decimal("0.666667")
    assert two_b_partials.theta == Decimal("0.883333")
    assert two_b_partials.theta < Decimal("0.90")

    one_f_partial = score_rubric({**base, "F_DISTINCTION": "partial"})
    assert one_f_partial.component_scores["F"] == Decimal("0.875000")
    assert one_f_partial.theta == Decimal("0.956250")
