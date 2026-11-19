"""Reproducible metric primitives; undefined denominators are explicit."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from statistics import median


@dataclass(frozen=True)
class FieldMetrics:
    true_positive: int
    false_positive: int
    false_negative: int
    precision: Decimal | None
    recall: Decimal | None
    f1: Decimal | None


def field_metrics(expected: Sequence[object], predicted: Sequence[object]) -> FieldMetrics:
    if len(expected) != len(predicted):
        raise ValueError("expected and predicted lengths must match")
    tp = sum(a == b for a, b in zip(expected, predicted, strict=True))
    fp = sum(a != b and b is not None for a, b in zip(expected, predicted, strict=True))
    fn = sum(a != b and a is not None for a, b in zip(expected, predicted, strict=True))
    p = Decimal(tp) / Decimal(tp + fp) if tp + fp else None
    r = Decimal(tp) / Decimal(tp + fn) if tp + fn else None
    f1 = (Decimal(2) * p * r / (p + r)) if p is not None and r is not None and p + r else None
    return FieldMetrics(tp, fp, fn, p, r, f1)


def arithmetic_drift(outputs: Sequence[Decimal], reference: Decimal) -> Decimal:
    if not outputs:
        raise ValueError("at least one repeated output is required")
    return Decimal(sum(value != reference for value in outputs)) / Decimal(len(outputs))


def triage_confusion(
    gold: Sequence[bool], referred: Sequence[bool]
) -> dict[str, int | Decimal | None]:
    if len(gold) != len(referred) or not gold:
        raise ValueError("triage labels must be nonempty and aligned")
    tp = sum(a and b for a, b in zip(gold, referred, strict=True))
    fp = sum((not a) and b for a, b in zip(gold, referred, strict=True))
    fn = sum(a and (not b) for a, b in zip(gold, referred, strict=True))
    tn = len(gold) - tp - fp - fn
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "false_auto_pass_rate": Decimal(fn) / Decimal(tp + fn) if tp + fn else None,
    }


def latency_summary(seconds: Sequence[Decimal]) -> dict[str, Decimal | int]:
    if not seconds or any(value < 0 for value in seconds):
        raise ValueError("latency observations must be nonempty and nonnegative")
    ordered = sorted(seconds)
    p90_index = max(0, (9 * len(ordered) + 9) // 10 - 1)
    return {
        "count": len(ordered),
        "median_seconds": Decimal(str(median(ordered))),
        "p90_seconds": ordered[p90_index],
    }


def manual_effort_reduction(
    manual_active_seconds: Decimal, system_active_seconds: Decimal
) -> Decimal:
    if manual_active_seconds <= 0 or system_active_seconds < 0:
        raise ValueError("manual time must be positive and system time nonnegative")
    return (manual_active_seconds - system_active_seconds) / manual_active_seconds


def lineage_completeness(present: int, required: int) -> Decimal:
    if required <= 0 or not 0 <= present <= required:
        raise ValueError("lineage counts must satisfy 0 <= present <= required and required > 0")
    return Decimal(present) / Decimal(required)
