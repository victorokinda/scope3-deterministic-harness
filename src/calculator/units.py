"""Versioned offline unit registry; Decimal is authoritative for arithmetic."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from functools import lru_cache
from typing import Any

from pint import UnitRegistry as PintUnitRegistry

from ..exceptions import calculation_error
from ..models.enums import ExceptionCode
from ..models.extraction import ConversionProperty

REGISTRY_VERSION = "scope3-units-1.0.0"
DECIMAL_PRECISION = 34
ALIASES: dict[str, str] = {
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "g": "g",
    "gram": "g",
    "grams": "g",
    "lb": "lb",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
    "metric_ton": "metric_ton",
    "metric ton": "metric_ton",
    "metric tons": "metric_ton",
    "tonne": "metric_ton",
    "tonnes": "metric_ton",
    "t": "metric_ton",
    "short_ton": "short_ton",
    "short ton": "short_ton",
    "short tons": "short_ton",
    "us ton": "short_ton",
    "us tons": "short_ton",
    "net ton": "short_ton",
    "net tons": "short_ton",
    "m2": "m^2",
    "m²": "m^2",
    "m^2": "m^2",
    "sq m": "m^2",
    "square meter": "m^2",
    "square meters": "m^2",
    "square metre": "m^2",
    "square metres": "m^2",
    "ft2": "ft^2",
    "ft^2": "ft^2",
    "sq ft": "ft^2",
    "square foot": "ft^2",
    "square feet": "ft^2",
    "square foot installed": "ft^2",
    "square foot installed board": "ft^2",
    "square foot membrane": "ft^2",
    "square foot tile": "ft^2",
    "square foot veneer": "ft^2",
    "m3": "m^3",
    "m³": "m^3",
    "m^3": "m^3",
    "cubic meter": "m^3",
    "cubic meters": "m^3",
    "cubic metre": "m^3",
    "cubic metres": "m^3",
    "ft3": "ft^3",
    "ft^3": "ft^3",
    "cubic foot": "ft^3",
    "cubic feet": "ft^3",
    "yd3": "yd^3",
    "yd^3": "yd^3",
    "cubic yard": "yd^3",
    "cubic yards": "yd^3",
    "l": "liter",
    "liter": "liter",
    "liters": "liter",
    "litre": "liter",
    "litres": "liter",
    "gal": "gallon",
    "gallon": "gallon",
    "gallons": "gallon",
    "us gallon": "gallon",
    "us gal": "gallon",
    "board foot": "board_foot",
    "board feet": "board_foot",
    "board_foot": "board_foot",
    "piece": "piece",
    "pieces": "piece",
    "unit": "piece",
    "item": "piece",
    "device": "piece",
    "each": "piece",
    "ea": "piece",
    "laptop": "piece",
    "server": "piece",
    "blade server": "piece",
    "tower server": "piece",
    "monitor": "piece",
    "monitor computer": "piece",
    "storage enclosure": "piece",
    "workstation": "piece",
    "desktop": "piece",
    "switch": "piece",
    "block": "piece",
    "linear_meter": "linear_meter",
    "linear meter": "linear_meter",
    "linear meters": "linear_meter",
    "meter": "linear_meter",
    "meters": "linear_meter",
    "metre": "linear_meter",
    "metres": "linear_meter",
    "m": "linear_meter",
    "mm": "mm",
    "millimeter": "mm",
    "millimeters": "mm",
    "millimetre": "mm",
    "millimetres": "mm",
    "cm": "cm",
    "centimeter": "cm",
    "centimeters": "cm",
    "centimetre": "cm",
    "centimetres": "cm",
    "in": "in",
    "inch": "in",
    "inches": "in",
    "ft": "linear_foot",
    "foot": "linear_foot",
    "feet": "linear_foot",
    "linear_foot": "linear_foot",
    "linear foot": "linear_foot",
    "linear feet": "linear_foot",
    "linear foot cable": "linear_foot",
    "kwh": "kWh",
    "kWh": "kWh",
    "g_co2e": "g_CO2e",
    "g co2e": "g_CO2e",
    "g co2 eq": "g_CO2e",
    "g co2 eq.": "g_CO2e",
    "g co eq 2": "g_CO2e",
    "g co eq. 2": "g_CO2e",
    "g_CO2e": "g_CO2e",
    "kg_co2e": "kg_CO2e",
    "kg CO2e": "kg_CO2e",
    "kg co2e": "kg_CO2e",
    "kg co2 eq": "kg_CO2e",
    "kg co2 eq.": "kg_CO2e",
    "kg co2-eq": "kg_CO2e",
    "kg co2-eq.": "kg_CO2e",
    "kg co₂ eq": "kg_CO2e",
    "kg co₂ eq.": "kg_CO2e",
    "kg co eq 2": "kg_CO2e",
    "kg co eq. 2": "kg_CO2e",
    "metric_ton_co2e": "metric_ton_CO2e",
    "t CO2e": "metric_ton_CO2e",
    "t co2e": "metric_ton_CO2e",
    "t co2 eq": "metric_ton_CO2e",
    "t co2 eq.": "metric_ton_CO2e",
    "t co eq 2": "metric_ton_CO2e",
    "t co eq. 2": "metric_ton_CO2e",
}

_CO2E_VARIANT_RE = re.compile(
    r"^(kg|g|t|tonne|tonnes|metric[\s_]+ton)\s*co(?:2|₂)?[\s\-]*(?:eq\.?|equiv\.?|equivalent|e)\s*(?:2|₂)?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MappedUnit:
    raw: str
    canonical: str
    event: str


def map_unit(raw: str) -> MappedUnit:
    key = " ".join(raw.strip().split())
    canonical = ALIASES.get(key, ALIASES.get(key.casefold()))
    if canonical is None:
        m = _CO2E_VARIANT_RE.match(key)
        if m:
            prefix = m.group(1).casefold()
            if prefix == "kg":
                canonical = "kg_CO2e"
            elif prefix == "g":
                canonical = "g_CO2e"
            else:
                canonical = "metric_ton_CO2e"
    if canonical is None:
        raise calculation_error(
            ExceptionCode.ERR_UNIT_UNKNOWN,
            f"Unknown unit alias: {raw!r}",
            remediation="Provide an evidenced explicit unit mapping.",
        )
    return MappedUnit(raw, canonical, "unit-map:" + canonical)


@lru_cache(maxsize=1)
def _pint_registry() -> Any:
    registry: Any = PintUnitRegistry(
        None, autoconvert_offset_to_baseunit=False, on_redefinition="raise"
    )
    definitions = (
        "meter = [length] = m",
        "m2 = meter ** 2",
        "m3 = meter ** 3",
        "ft2 = 0.09290304 * m2",
        "ft3 = 0.028316846592 * m3",
        "yd3 = 0.764554857984 * m3",
        "liter = 0.001 * m3",
        "gallon = 0.003785411784 * m3",
        "board_foot = 0.002359737216 * m3",
        "kg = [mass] = kilogram",
        "g = 0.001 * kg = gram",
        "lb = 0.45359237 * kg",
        "metric_ton = 1000 * kg",
        "short_ton = 907.18474 * kg",
        "piece = [count]",
        "linear_meter = meter",
        "linear_foot = 0.3048 * meter",
        "mm = 0.001 * meter = millimeter",
        "cm = 0.01 * meter = centimeter",
        "inch = 0.0254 * meter",
        "kWh = [energy]",
        "g_CO2e = 0.001 * kg_CO2e",
        "kg_CO2e = kg",
        "metric_ton_CO2e = 1000 * kg_CO2e",
    )
    for definition in definitions:
        registry.define(definition)
    return registry


class UnitRegistry:
    def __init__(self, conversion_properties: Sequence[ConversionProperty] = ()) -> None:
        self.pint: Any = _pint_registry()
        self.conversion_properties = tuple(conversion_properties)

    @staticmethod
    def validate_factor_unit(unit: str) -> None:
        if any(token in unit for token in ("degC", "degree_Celsius", "degF", "degree_Fahrenheit")):
            raise calculation_error(
                ExceptionCode.ERR_UNIT_INCOMPATIBLE,
                "Affine temperature units are not valid calculation units.",
                remediation="Use a supported linear physical or emissions unit.",
            )


def convert_activity(value: Decimal, source: str, target: str) -> Decimal:
    source_map, target_map = map_unit(source), map_unit(target)
    validate_dimensions(source, target)
    if source_map.canonical == target_map.canonical:
        return value
    dimension_tables: tuple[dict[str, Decimal], ...] = (
        {
            "kg": Decimal(1),
            "g": Decimal("0.001"),
            "lb": Decimal("0.45359237"),
            "metric_ton": Decimal(1000),
            "short_ton": Decimal("907.18474"),
        },
        {"m^2": Decimal(1), "ft^2": Decimal("0.09290304")},
        {
            "m^3": Decimal(1),
            "yd^3": Decimal("0.764554857984"),
            "ft^3": Decimal("0.028316846592"),
            "board_foot": Decimal("0.002359737216"),
            "liter": Decimal("0.001"),
            "gallon": Decimal("0.003785411784"),
        },
        {
            "linear_meter": Decimal(1),
            "linear_foot": Decimal("0.3048"),
            "mm": Decimal("0.001"),
            "cm": Decimal("0.01"),
            "in": Decimal("0.0254"),
        },
        {
            "g_CO2e": Decimal("0.001"),
            "kg_CO2e": Decimal(1),
            "metric_ton_CO2e": Decimal(1000),
        },
    )
    for table in dimension_tables:
        if source_map.canonical in table and target_map.canonical in table:
            with localcontext() as context:
                context.prec = DECIMAL_PRECISION
                return value * table[source_map.canonical] / table[target_map.canonical]
    raise calculation_error(
        ExceptionCode.ERR_UNIT_INCOMPATIBLE,
        f"Incompatible units: {source} to {target}.",
        remediation="Supply a compatible unit or an evidenced product-scoped bridge.",
    )


def validate_dimensions(source: str, target: str) -> None:
    registry = _pint_registry()
    pint_map = {
        "m^2": "m2",
        "m^3": "m3",
        "ft^2": "ft2",
        "ft^3": "ft3",
        "yd^3": "yd3",
        "in": "inch",
    }
    source_unit = map_unit(source).canonical
    target_unit = map_unit(target).canonical
    source_pint = pint_map.get(source_unit, source_unit)
    target_pint = pint_map.get(target_unit, target_unit)
    try:
        if (
            registry.parse_units(source_pint).dimensionality
            != registry.parse_units(target_pint).dimensionality
        ):
            raise calculation_error(
                ExceptionCode.ERR_UNIT_INCOMPATIBLE,
                f"Pint dimensions differ for {source} and {target}.",
                remediation="Use dimensionally compatible units or a cited bridge.",
            )
    except (AttributeError, KeyError, ValueError) as exc:
        raise calculation_error(
            ExceptionCode.ERR_UNIT_UNKNOWN,
            f"Unit registry cannot resolve {source} or {target}.",
            remediation="Add an explicit versioned alias and registry definition.",
        ) from exc


def multiply_decimal(left: Decimal, right: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        return left * right
