"""Cited, product-scoped activity-unit bridge resolution."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from ..exceptions import calculation_error
from ..models.enums import ExceptionCode
from ..models.extraction import ConversionProperty
from .units import DECIMAL_PRECISION


@dataclass(frozen=True)
class ConversionTrace:
    source_value: Decimal
    source_unit: str
    target_unit: str
    converted_value: Decimal
    property_ids: tuple[str, ...]
    citation_ids: tuple[str, ...]


_ALLOWED = {
    ("m^2", "kg"): {"kg/m2", "kg/m^2", "kg / m^2"},
    ("m^3", "kg"): {"kg/m3", "kg/m^3", "kg / m^3"},
    ("piece", "kg"): {"kg/piece", "kg / piece"},
    ("linear_meter", "kg"): {"kg/m", "kg / m"},
    ("linear_meter", "piece"): {
        "piece/m",
        "piece / m",
        "piece/linear_meter",
        "piece / linear_meter",
    },
}


def resolve_bridge(
    activity_value: Decimal,
    source_unit: str,
    target_unit: str,
    properties: Sequence[ConversionProperty],
    *,
    product_variant_id: str,
    product_id: str | None = None,
) -> ConversionTrace:
    key = (source_unit, target_unit)
    expected_units = _ALLOWED.get(key)
    if expected_units is None:
        raise calculation_error(
            ExceptionCode.ERR_UNIT_INCOMPATIBLE,
            f"No supported bridge from {source_unit} to {target_unit}.",
            product_variant_id,
            remediation="Use a directly compatible unit or a specified bridge type.",
        )
    matches = [
        p
        for p in properties
        if p.value is not None
        and p.citation_ids
        and p.unit_raw in expected_units
        and p.product_scope is not None
        and p.variant_scope == product_variant_id
        and p.numerator_unit is not None
        and p.denominator_unit is not None
        and str(p.numerator_unit) == target_unit
        and str(p.denominator_unit) == source_unit
        and (product_id is None or p.product_scope == product_id)
    ]
    if not matches:
        raise calculation_error(
            ExceptionCode.ERR_BRIDGE_MISSING,
            "No cited bridge matches the product and variant scope.",
            product_variant_id,
            remediation="Provide a cited conversion property scoped to this product variant.",
        )
    if len(matches) > 1:
        raise calculation_error(
            ExceptionCode.ERR_BRIDGE_AMBIGUOUS,
            "Multiple cited bridge properties match this conversion.",
            product_variant_id,
            remediation="Resolve the bridge selection with a recorded reviewer decision.",
        )
    prop = matches[0]
    if prop.value is None or not prop.value.is_finite() or prop.value <= 0:
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "Bridge value must be finite and positive.",
            prop.property_id,
            remediation="Correct or review the cited bridge value.",
        )
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        converted_value = activity_value * prop.value
    return ConversionTrace(
        activity_value,
        source_unit,
        target_unit,
        converted_value,
        (prop.property_id,),
        prop.citation_ids,
    )
