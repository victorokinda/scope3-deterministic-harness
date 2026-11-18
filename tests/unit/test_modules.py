from decimal import Decimal

import pytest
from src.calculator.modules import aggregate_a1_a3
from src.exceptions import CalculatorError
from src.models.extraction import LifecycleValue


def item(module: str, value: str, decimals: int = 2) -> LifecycleValue:
    return LifecycleValue(
        value_id=module,
        module=module,
        value=Decimal(value),
        value_raw=value,
        unit_raw="kg CO2e/m2",
        canonical_unit="kg_CO2e / m^2",
        indicator_canonical="GWP-total",
        product_variant_id="v",
        declared_unit_id="du",
        scenario_id="s",
        method_context="m",
        display_decimals=decimals,
        citation_ids=("c",),
    )


def test_aggregate_components_and_compare_with_display_precision() -> None:
    result = aggregate_a1_a3(
        (item("A1", "1.00"), item("A2", "2.00"), item("A3", "3.00"), item("A1-A3", "6.0", 1))
    )
    assert result.selected_value == Decimal("6.00")
    assert result.comparison_tolerance == Decimal("0.065")


def test_missing_module_or_material_conflict_blocks() -> None:
    with pytest.raises(CalculatorError):
        aggregate_a1_a3((item("A1", "1"), item("A3", "3")))
    with pytest.raises(CalculatorError):
        aggregate_a1_a3(
            (item("A1", "1.00"), item("A2", "2.00"), item("A3", "3.00"), item("A1-A3", "8.0", 1))
        )


def test_module_duplicate_alignment_and_explicit_selection_errors() -> None:
    with pytest.raises(CalculatorError):
        aggregate_a1_a3((item("A1", "1"), item("A1", "1")))
    misaligned = item("A2", "2").model_copy(update={"scenario_id": "other"})
    with pytest.raises(CalculatorError):
        aggregate_a1_a3((item("A1", "1"), misaligned, item("A3", "3")))
    combined = item("A1-A3", "6")
    with pytest.raises(CalculatorError):
        aggregate_a1_a3((combined,), select="components")
    with pytest.raises(CalculatorError):
        aggregate_a1_a3((combined,), select="unknown")
    selected = aggregate_a1_a3(
        (item("A1", "1"), item("A2", "2"), item("A3", "3")), select="components"
    )
    assert selected.selected_value == Decimal("6")
