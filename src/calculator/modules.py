"""A1-A3 module selection and precision-aware reconciliation."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from ..exceptions import calculation_error
from ..models.enums import ExceptionCode
from ..models.extraction import LifecycleValue
from .units import DECIMAL_PRECISION


@dataclass(frozen=True)
class ModuleAggregation:
    selected_value: Decimal
    selected_modules: tuple[str, ...]
    comparison_difference: Decimal | None = None
    comparison_tolerance: Decimal | None = None
    precision_policy: str = "display-rounding-interval-v1"


def aggregate_a1_a3(
    values: Sequence[LifecycleValue],
    precision_policy: str = "display-rounding-interval-v1",
    *,
    select: str | None = None,
) -> ModuleAggregation:
    indexed = {str(v.module): v for v in values if str(v.module) in {"A1", "A2", "A3", "A1-A3"}}
    if len(indexed) != len([v for v in values if str(v.module) in {"A1", "A2", "A3", "A1-A3"}]):
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "Duplicate A1-A3 module values.",
            remediation="Resolve duplicate module selections.",
        )
    contexts = {
        (
            v.indicator_canonical,
            v.product_variant_id,
            v.declared_unit_id,
            v.scenario_id,
            v.method_context,
        )
        for v in indexed.values()
    }
    if len(contexts) > 1:
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "A1-A3 modules have misaligned indicator/product/unit/scenario/method contexts.",
            remediation="Select aligned module values.",
        )
    combined = indexed.get("A1-A3")
    components = [indexed.get(m) for m in ("A1", "A2", "A3")]
    component_complete = all(v is not None for v in components)
    if not combined and not component_complete:
        raise calculation_error(
            ExceptionCode.ERR_BOUNDARY_INCOMPLETE,
            "A1-A3 boundary is incomplete.",
            remediation="Provide combined A1-A3 or all A1, A2, A3 values.",
        )
    diff = tolerance = None
    if combined and component_complete:
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            component_sum = sum((v.value for v in components if v is not None), Decimal(0))
        diff = abs(combined.value - component_sum)
        tolerance = Decimal("0.5") * (
            Decimal(10) ** -combined.display_decimals
            + sum(
                (Decimal(10) ** -v.display_decimals for v in components if v is not None),
                Decimal(0),
            )
        )
        if diff > tolerance:
            raise calculation_error(
                ExceptionCode.ERR_AGGREGATE_CONFLICT,
                "Combined and disaggregated A1-A3 values differ by "
                f"{diff}, exceeding tolerance {tolerance}.",
                combined.value_id,
                remediation="Route the module conflict for review.",
            )
    if select == "components" or (select is None and not combined):
        if not component_complete:
            raise calculation_error(
                ExceptionCode.ERR_BOUNDARY_INCOMPLETE,
                "Selected disaggregated A1-A3 modules are incomplete.",
                remediation="Provide A1, A2, and A3 or select supported combined A1-A3.",
            )
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            total = sum((v.value for v in components if v is not None), Decimal(0))
        return ModuleAggregation(
            total,
            ("A1", "A2", "A3"),
            diff,
            tolerance,
            precision_policy,
        )
    if select not in {None, "combined"}:
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            f"Unknown A1-A3 selection: {select}.",
            remediation="Select combined or components.",
        )
    assert combined is not None
    return ModuleAggregation(combined.value, ("A1-A3",), diff, tolerance, precision_policy)
