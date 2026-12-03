"""Versioned M/B/F engineering rubric with graded partial credit (not calibrated probability)."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from ..models.verification import CriterionResult, RubricScore

CriterionOutcome = bool | Literal["pass", "partial", "fail", "uncertain"] | Decimal | None


@dataclass(frozen=True)
class Criterion:
    criterion_id: str
    component: Literal["M", "B", "F"]
    description: str


@dataclass(frozen=True)
class Rubric:
    version: str
    criteria: tuple[Criterion, ...]
    weights: dict[str, Decimal]


RUBRIC_V1 = Rubric(
    version="1.0.0",
    weights={"M": Decimal("0.30"), "B": Decimal("0.35"), "F": Decimal("0.35")},
    criteria=(
        Criterion("M_SOURCE_IDENTITY", "M", "Source and document integrity"),
        Criterion("M_REQUIRED_METADATA", "M", "Required metadata coverage"),
        Criterion("M_CITATION_RESOLUTION", "M", "Citation resolution"),
        Criterion("B_CLAIM_SUPPORT", "B", "Claim support"),
        Criterion("B_BOUNDARY_UNIT", "B", "Boundary and unit grounding"),
        Criterion("B_VARIANT_SCENARIO", "B", "Product and scenario distinction"),
        Criterion("F_NUMERIC", "F", "Numeric fidelity"),
        Criterion("F_COVERAGE", "F", "Required variable coverage"),
        Criterion("F_VARIATION", "F", "Table variation and cell linkage"),
        Criterion("F_DISTINCTION", "F", "Claim and scenario distinction"),
    ),
)

RUBRIC_V2 = Rubric(
    version="2.0.0",
    weights={"M": Decimal("0.30"), "B": Decimal("0.35"), "F": Decimal("0.35")},
    criteria=(
        Criterion("M_SOURCE_IDENTITY", "M", "Source and document integrity"),
        Criterion("M_REQUIRED_METADATA", "M", "Required metadata coverage"),
        Criterion("M_CITATION_RESOLUTION", "M", "Citation resolution"),
        Criterion("B_CLAIM_SUPPORT", "B", "Direct verbatim vs. chart-derived claim support"),
        Criterion("B_BOUNDARY_UNIT", "B", "Boundary and unit grounding"),
        Criterion("B_VARIANT_SCENARIO", "B", "Product and scenario distinction"),
        Criterion("F_NUMERIC", "F", "Numeric fidelity"),
        Criterion("F_COVERAGE", "F", "Required lifecycle variable coverage"),
        Criterion("F_VARIATION", "F", "Table variation and cell linkage"),
        Criterion("F_DISTINCTION", "F", "Uncertainty hygiene and claim distinction"),
    ),
)

DEFAULT_RUBRIC = RUBRIC_V2

_STATUS_CREDIT: dict[Literal["pass", "partial", "fail", "uncertain"], Decimal] = {
    "pass": Decimal("1"),
    "partial": Decimal("0.5"),
    "fail": Decimal("0"),
    "uncertain": Decimal("0"),
}


def _normalize_outcome(
    value: CriterionOutcome,
) -> Literal["pass", "partial", "fail", "uncertain"]:
    if value is None or value == "uncertain":
        return "uncertain"
    if isinstance(value, bool):
        return "pass" if value else "fail"
    if isinstance(value, Decimal):
        if value >= Decimal("1"):
            return "pass"
        if value > Decimal("0"):
            return "partial"
        return "fail"
    if value in ("pass", "partial", "fail"):
        return value
    return "uncertain"


def score_rubric(
    outcomes: Mapping[str, CriterionOutcome], rubric: Rubric = DEFAULT_RUBRIC
) -> RubricScore:
    results = tuple(
        CriterionResult(
            criterion_id=criterion.criterion_id,
            component=criterion.component,
            status=_normalize_outcome(outcomes.get(criterion.criterion_id)),
        )
        for criterion in rubric.criteria
    )
    components: dict[str, Decimal] = {}
    for key in ("M", "B", "F"):
        group = [item for item in results if item.component == key]
        earned = sum((_STATUS_CREDIT[item.status] for item in group), start=Decimal("0"))
        components[key] = (earned / Decimal(len(group))).quantize(Decimal("0.000001"))
    theta = sum(
        (rubric.weights[key] * components[key] for key in ("M", "B", "F")),
        start=Decimal("0"),
    ).quantize(Decimal("0.000001"))
    return RubricScore(
        rubric_version=rubric.version,
        weights=rubric.weights,
        component_scores=components,
        theta=theta,
        criteria=results,
    )
