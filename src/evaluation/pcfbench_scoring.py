"""Official Watershed-Climate PCFBench Task 7 (EPD) scoring metrics.

Faithfully implements the upstream PCFBench EPD scoring suite:
https://github.com/watershed-climate/pcfbench/blob/main/pcfbench/scoring/epd.py

Core upstream definitions preserved verbatim:
- ``score_relative_error(predicted, expected)`` = ``(predicted - expected) / expected``
  (returns ``None`` when either value is missing or ``expected == 0``).
- ``run_median_abs_relative_error(values)`` = median of ``|rel_err|`` over non-``None`` items
  (returns ``0.0`` if empty).
- ``run_within_factor_2(values)`` / ``run_within_factor_5(values)`` = fraction of non-``None`` items
  with ``ratio = rel_err + 1.0 > 0`` and ``|log2(ratio)| < log2(factor)`` (strict symmetric bounds:
  ``0.5 < pred/truth < 2.0`` for 2x and ``0.2 < pred/truth < 5.0`` for 5x; returns ``0.0`` if empty).
- ``run_mean_relative_error(values)`` = signed mean of ``rel_err`` over non-``None`` items
  (returns ``0.0`` if empty).

To prevent abstentions or low coverage from inflating apparent accuracy in Capstone evaluations,
``summarize_pcfbench_scores()`` reports BOTH the exact upstream evaluated-only rates and explicit
coverage + full-corpus penalized ``within_2x_full_corpus`` / ``within_5x_full_corpus`` rates.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Sequence
from typing import Any

PCFBENCH_UPSTREAM_URL = (
    "https://github.com/watershed-climate/pcfbench/blob/main/pcfbench/scoring/epd.py"
)


def score_relative_error(
    predicted_kgco2e: float | None,
    expected_kgco2e: float | None,
) -> float | None:
    """Compute signed relative error ``(predicted - expected) / expected`` per PCFBench ``epd.py``."""
    if predicted_kgco2e is None or expected_kgco2e is None or expected_kgco2e == 0:
        return None
    return (float(predicted_kgco2e) - float(expected_kgco2e)) / float(expected_kgco2e)


def is_within_factor(rel_err: float | None, factor: float) -> bool | None:
    """Return whether a single signed relative error lies strictly within symmetric ``factor``."""
    if rel_err is None:
        return None
    if factor <= 1.0:
        raise ValueError(f"factor must be > 1.0, got {factor}")
    ratio = float(rel_err) + 1.0
    if ratio <= 0.0:
        return False
    return abs(math.log2(ratio)) < math.log2(factor)


def run_median_abs_relative_error(values: Iterable[float | None]) -> float:
    """Median absolute relative error across non-``None`` items (upstream ``epd.py``)."""
    vals = [abs(float(v)) for v in values if v is not None]
    if not vals:
        return 0.0
    return float(statistics.median(vals))


def _within_factor(values: Iterable[float | None], factor: float) -> float:
    """Fraction of non-``None`` items strictly within symmetric ``factor`` (upstream ``epd.py``)."""
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return 0.0
    log_f = math.log2(factor)

    def _ok(rel_err: float) -> bool:
        ratio = rel_err + 1.0
        if ratio <= 0.0:
            return False
        return abs(math.log2(ratio)) < log_f

    return sum(1 for v in vals if _ok(v)) / len(vals)


def run_within_factor_2(values: Iterable[float | None]) -> float:
    """Fraction of non-``None`` items strictly within 2x (``0.5 < pred/truth < 2.0``)."""
    return _within_factor(values, 2.0)


def run_within_factor_5(values: Iterable[float | None]) -> float:
    """Fraction of non-``None`` items strictly within 5x (``0.2 < pred/truth < 5.0``)."""
    return _within_factor(values, 5.0)


def run_mean_relative_error(values: Iterable[float | None]) -> float:
    """Signed mean relative error across non-``None`` items (upstream ``epd.py``)."""
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return 0.0
    return sum(vals) / len(vals)


def summarize_pcfbench_scores(rel_errors: Sequence[float | None]) -> dict[str, Any]:
    """Summarize official PCFBench ``epd.py`` metrics alongside explicit coverage & full-corpus rates."""
    total = len(rel_errors)
    scored = [float(v) for v in rel_errors if v is not None]
    n_scored = len(scored)
    coverage_pct = round((n_scored / total) * 100.0, 2) if total > 0 else 0.0

    if n_scored == 0:
        return {
            "total_items": total,
            "scored_items": 0,
            "coverage_pct": coverage_pct,
            "median_abs_re": None,
            "mean_re": None,
            "within_2x": None,
            "within_5x": None,
            "within_2x_count": 0,
            "within_5x_count": 0,
            "within_2x_full_corpus": 0.0 if total > 0 else None,
            "within_5x_full_corpus": 0.0 if total > 0 else None,
        }

    w2_count = sum(1 for v in scored if is_within_factor(v, 2.0) is True)
    w5_count = sum(1 for v in scored if is_within_factor(v, 5.0) is True)
    return {
        "total_items": total,
        "scored_items": n_scored,
        "coverage_pct": coverage_pct,
        "median_abs_re": round(run_median_abs_relative_error(scored), 6),
        "mean_re": round(run_mean_relative_error(scored), 6),
        "within_2x": round(run_within_factor_2(scored), 6),
        "within_5x": round(run_within_factor_5(scored), 6),
        "within_2x_count": w2_count,
        "within_5x_count": w5_count,
        "within_2x_full_corpus": round(w2_count / total, 6) if total > 0 else None,
        "within_5x_full_corpus": round(w5_count / total, 6) if total > 0 else None,
    }
