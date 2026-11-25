from decimal import Decimal

import pytest
from src.calculator.bridges import resolve_bridge
from src.exceptions import CalculatorError
from src.models.extraction import ConversionProperty


def prop(name: str, value: str, unit: str) -> ConversionProperty:
    return ConversionProperty(
        property_id="p1",
        property_name_raw=name,
        property_name_canonical=name,
        value_raw=value,
        value=Decimal(value),
        unit_raw=unit,
        numerator_unit="kg",
        denominator_unit="m^2",
        product_scope="product-a",
        variant_scope="variant-a",
        citation_ids=("cite-1",),
        mapping_status="mapped",
        epistemic_status="reported",
    )


def test_scoped_cited_bridge_resolves() -> None:
    result = resolve_bridge(
        Decimal("2"),
        "m^2",
        "kg",
        (prop("areal_mass", "3", "kg/m2"),),
        product_variant_id="variant-a",
        product_id="product-a",
    )
    assert result.converted_value == Decimal("6")
    assert result.property_ids == ("p1",)


def test_missing_or_wrong_scope_bridge_blocks() -> None:
    with pytest.raises(CalculatorError):
        resolve_bridge(
            Decimal("2"), "m^2", "kg", (), product_variant_id="variant-a", product_id="product-a"
        )


def test_bridge_ambiguity_invalid_value_and_unsupported_pair_block() -> None:
    with pytest.raises(CalculatorError):
        resolve_bridge(
            Decimal("1"),
            "m^2",
            "kg",
            (prop("areal_mass", "2", "kg/m2"), prop("areal_mass", "3", "kg/m2")),
            product_variant_id="variant-a",
            product_id="product-a",
        )
    with pytest.raises(CalculatorError):
        resolve_bridge(
            Decimal("1"),
            "m^2",
            "kg",
            (prop("areal_mass", "0", "kg/m2"),),
            product_variant_id="variant-a",
            product_id="product-a",
        )
    with pytest.raises(CalculatorError):
        resolve_bridge(Decimal("1"), "piece", "m^2", (), product_variant_id="variant-a")


def test_bridge_requires_citation_and_exact_property_unit() -> None:
    cited = prop("density", "2", "kg/m2")
    uncited = cited.model_copy(update={"citation_ids": ()})
    with pytest.raises(CalculatorError):
        resolve_bridge(Decimal("1"), "m^2", "kg", (uncited,), product_variant_id="variant-a")
    with pytest.raises(CalculatorError):
        resolve_bridge(
            Decimal("2"),
            "m^2",
            "kg",
            (prop("areal_mass", "3", "kg/m2"),),
            product_variant_id="other",
            product_id="product-a",
        )


def test_cited_count_per_length_bridge_requires_declared_dimensions_and_scope() -> None:
    count_per_length = ConversionProperty(
        property_id="count-per-meter",
        property_name_raw="units per meter",
        property_name_canonical="count_per_length",
        value_raw="2",
        value=Decimal("2"),
        unit_raw="piece/m",
        numerator_unit="piece",
        denominator_unit="linear_meter",
        product_scope="product-a",
        variant_scope="variant-a",
        citation_ids=("cite-count-density",),
        mapping_status="mapped",
        epistemic_status="reported",
    )
    trace = resolve_bridge(
        Decimal("3"),
        "linear_meter",
        "piece",
        (count_per_length,),
        product_variant_id="variant-a",
        product_id="product-a",
    )
    assert trace.converted_value == Decimal("6")
    assert trace.property_ids == ("count-per-meter",)
    invalid_dimensions = count_per_length.model_copy(update={"denominator_unit": "piece"})
    with pytest.raises(CalculatorError):
        resolve_bridge(
            Decimal("3"),
            "linear_meter",
            "piece",
            (invalid_dimensions,),
            product_variant_id="variant-a",
            product_id="product-a",
        )


def test_inverse_density_and_compatible_unit_bridges() -> None:
    density = ConversionProperty(
        property_id="prop-dens",
        property_name_raw="density",
        property_name_canonical="density",
        value_raw="604.32",
        value=Decimal("604.32"),
        unit_raw="kg / m3",
        numerator_unit="kg",
        denominator_unit="m^3",
        product_scope="product-a",
        variant_scope="variant-a",
        citation_ids=("cite-d",),
        mapping_status="mapped",
        epistemic_status="reported",
    )
    # Inverse bridge: lb -> kg -> m^3 using density kg/m^3
    trace_inv = resolve_bridge(
        Decimal("100"),
        "lb",
        "m^3",
        (density,),
        product_variant_id="variant-a",
        product_id="product-a",
    )
    expected_m3 = (Decimal("100") * Decimal("0.45359237")) / Decimal("604.32")
    assert abs(trace_inv.converted_value - expected_m3) < Decimal("1e-9")

    # Forward bridge: gallon -> m^3 -> kg using density kg/m^3
    trace_fwd = resolve_bridge(
        Decimal("5"),
        "gallon",
        "kg",
        (density,),
        product_variant_id="variant-a",
        product_id="product-a",
    )
    expected_kg = (Decimal("5") * Decimal("0.003785411784")) * Decimal("604.32")
    assert abs(trace_fwd.converted_value - expected_kg) < Decimal("1e-9")
