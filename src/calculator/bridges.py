"""Cited, product-scoped activity-unit bridge resolution."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from ..exceptions import CalculatorError, calculation_error
from ..models.enums import ExceptionCode
from ..models.extraction import ConversionProperty
from .units import DECIMAL_PRECISION, convert_activity, map_unit


@dataclass(frozen=True)
class ConversionTrace:
    source_value: Decimal
    source_unit: str
    target_unit: str
    converted_value: Decimal
    property_ids: tuple[str, ...]
    citation_ids: tuple[str, ...]


_BASE_UNIT_BY_CANONICAL: dict[str, str] = {
    "kg": "kg",
    "g": "kg",
    "lb": "kg",
    "metric_ton": "kg",
    "m^2": "m^2",
    "ft^2": "m^2",
    "m^3": "m^3",
    "yd^3": "m^3",
    "ft^3": "m^3",
    "board_foot": "m^3",
    "liter": "m^3",
    "gallon": "m^3",
    "linear_meter": "linear_meter",
    "linear_foot": "linear_meter",
    "piece": "piece",
}

# Maps (property_denominator_base, property_numerator_base) -> accepted normalized unit_raw strings.
# Forward conversion (src -> tgt) multiplies by value; inverse conversion (tgt -> src) divides by value.
_ALLOWED: dict[tuple[str, str], set[str]] = {
    ("m^2", "kg"): {"kg/m2", "kg/m^2", "kg/m²"},
    ("m^3", "kg"): {"kg/m3", "kg/m^3", "kg/m³"},
    ("piece", "kg"): {"kg/piece"},
    ("linear_meter", "kg"): {"kg/m", "kg/linear_meter"},
    ("linear_meter", "piece"): {"piece/m", "piece/linear_meter"},
}


def _norm_unit_raw(raw: str) -> str:
    return "".join(raw.strip().casefold().split())


def resolve_bridge(
    activity_value: Decimal,
    source_unit: str,
    target_unit: str,
    properties: Sequence[ConversionProperty],
    *,
    product_variant_id: str,
    product_id: str | None = None,
) -> ConversionTrace:
    src_canon = map_unit(source_unit).canonical
    tgt_canon = map_unit(target_unit).canonical
    base_src = _BASE_UNIT_BY_CANONICAL.get(src_canon, src_canon)
    base_tgt = _BASE_UNIT_BY_CANONICAL.get(tgt_canon, tgt_canon)

    forward_key = (base_src, base_tgt)
    inverse_key = (base_tgt, base_src)
    if forward_key in _ALLOWED:
        expected_units = _ALLOWED[forward_key]
        prop_denom_base, prop_num_base = forward_key
        is_inverse = False
    elif inverse_key in _ALLOWED and inverse_key in {("m^2", "kg"), ("m^3", "kg")}:
        expected_units = _ALLOWED[inverse_key]
        prop_denom_base, prop_num_base = inverse_key
        is_inverse = True
    else:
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
        and _norm_unit_raw(p.unit_raw) in expected_units
        and p.product_scope is not None
        and p.variant_scope == product_variant_id
        and p.numerator_unit is not None
        and p.denominator_unit is not None
        and str(p.numerator_unit) == prop_num_base
        and str(p.denominator_unit) == prop_denom_base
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
    try:
        base_activity = (
            convert_activity(activity_value, src_canon, base_src)
            if src_canon != base_src
            else activity_value
        )
    except CalculatorError:
        raise
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        bridged_base = base_activity / prop.value if is_inverse else base_activity * prop.value
    converted_value = (
        convert_activity(bridged_base, base_tgt, tgt_canon)
        if base_tgt != tgt_canon
        else bridged_base
    )
    return ConversionTrace(
        activity_value,
        source_unit,
        target_unit,
        converted_value,
        (prop.property_id,),
        prop.citation_ids,
    )
