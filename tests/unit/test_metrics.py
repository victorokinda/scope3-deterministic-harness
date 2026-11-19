from decimal import Decimal

from src.evaluation.metrics import arithmetic_drift, field_metrics


def test_field_metrics_and_drift_are_explicit():
    result = field_metrics(["a", "b"], ["a", "c"])
    assert result.precision == Decimal("0.5")
    assert result.recall == Decimal("0.5")
    assert result.f1 == Decimal("0.5")
    assert arithmetic_drift([Decimal("1"), Decimal("2")], Decimal("1")) == Decimal("0.5")
