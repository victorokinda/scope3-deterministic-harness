"""Fixed binary, versioned M/B/F engineering rubric (not calibrated probability)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from ..models.verification import CriterionResult, RubricScore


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


DEFAULT_RUBRIC = Rubric(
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


def score_rubric(outcomes: dict[str, bool | None], rubric: Rubric = DEFAULT_RUBRIC) -> RubricScore:
    results = tuple(
        CriterionResult(
            criterion_id=criterion.criterion_id,
            component=criterion.component,
            status="uncertain"
            if outcomes.get(criterion.criterion_id) is None
            else ("pass" if outcomes[criterion.criterion_id] else "fail"),
        )
        for criterion in rubric.criteria
    )
    components: dict[str, Decimal] = {}
    for key in ("M", "B", "F"):
        group = [item for item in results if item.component == key]
        passed = sum(item.status == "pass" for item in group)
        components[key] = (Decimal(passed) / Decimal(len(group))).quantize(Decimal("0.000001"))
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
