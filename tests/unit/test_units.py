from decimal import Decimal

import pytest
from src.calculator.units import (
    UnitRegistry,
    convert_activity,
    map_unit,
    multiply_decimal,
    validate_dimensions,
)
from src.exceptions import CalculatorError


def test_alias_mapping_retains_raw_value_and_conversion_is_decimal() -> None:
    mapped = map_unit("m2")
    assert mapped.raw == "m2"
    assert mapped.canonical == "m^2"
    assert convert_activity(Decimal("1000"), "g", "kg") == Decimal("1")


@pytest.mark.parametrize(("source", "target"), [("kg", "m^2"), ("kWh", "kg")])
def test_incompatible_units_raise_typed_error(source: str, target: str) -> None:
    with pytest.raises(CalculatorError):
        convert_activity(Decimal("1"), source, target)


def test_unknown_alias_and_affine_conversion_rejected() -> None:
    with pytest.raises(CalculatorError):
        map_unit("mystery unit")
    with pytest.raises(CalculatorError):
        UnitRegistry().validate_factor_unit("kg_CO2e / degC")


def test_all_supported_identity_dimensions_and_emissions_scaling() -> None:
    for unit in ("m2", "m3", "piece", "linear_meter", "kWh", "mm", "cm", "in"):
        assert convert_activity(Decimal("2"), unit, unit) == Decimal("2")
    assert convert_activity(Decimal("19"), "mm", "linear_meter") == Decimal("0.019")
    assert convert_activity(Decimal("2.5"), "cm", "linear_meter") == Decimal("0.025")
    assert convert_activity(Decimal("1"), "in", "linear_meter") == Decimal("0.0254")
    validate_dimensions("mm", "in")
    assert convert_activity(Decimal("1"), "kg_CO2e", "metric_ton_CO2e") == Decimal("0.001")
    assert convert_activity(Decimal("1"), "metric_ton_CO2e", "kg_CO2e") == Decimal("1000")
    assert multiply_decimal(Decimal("2.5"), Decimal("4")) == Decimal("10.0")
    validate_dimensions("g", "metric_ton")
    UnitRegistry.validate_factor_unit("kg_CO2e / piece")


def test_pint_rejects_incompatible_dimensions() -> None:
    with pytest.raises(CalculatorError):
        validate_dimensions("kg", "m^2")


def test_same_dimension_does_not_imply_emissions_conversion() -> None:
    with pytest.raises(CalculatorError):
        convert_activity(Decimal("1"), "kg", "kg_CO2e")


def test_registry_errors_are_typed(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.calculator.units as units

    class BrokenRegistry:
        @staticmethod
        def parse_units(unit: str) -> object:
            raise ValueError(unit)

    monkeypatch.setattr(units, "_pint_registry", lambda: BrokenRegistry())
    with pytest.raises(CalculatorError):
        units.validate_dimensions("kg", "kg")
