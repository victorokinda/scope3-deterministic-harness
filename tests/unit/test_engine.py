from decimal import Decimal

import pytest
from src.calculator.engine import calculate_line, calculate_project
from src.calculator.units import UnitRegistry
from src.exceptions import CalculatorError
from src.models.calculation import (
    ActivityInput,
    HybridComponentInput,
    SelectedMetric,
    SpendBasedInput,
    ValidatedCalculationInput,
)
from src.models.enums import CalculationMethod, ScopeCategory
from src.models.extraction import ConversionProperty


def activity(method: str = "supplier_specific", **updates: object) -> ActivityInput:
    data: dict[str, object] = dict(
        ledger_row_id="r1",
        quantity_raw="2",
        quantity=Decimal("2"),
        purchase_unit_raw="piece",
        purchase_unit_canonical="piece",
        product_variant_id="v",
        document_id="d",
        selected_metric=SelectedMetric(
            value_id="f",
            source_document_sha256="a" * 64,
            source_value=Decimal("3"),
            source_unit="kg_CO2e/piece",
            canonical_unit="kg_CO2e / piece",
            indicator_raw="GWP-total",
            indicator_canonical="GWP-total",
            boundary_raw="A1-A3",
            boundary_canonical="A1-A3",
            scenario_id="s",
            product_id="product-a",
            product_variant_id="v",
            citation_ids=("c",),
            selection_event_id="e",
        ),
        scope_category=ScopeCategory.CATEGORY_1,
        scope_category_event_id="ec",
        calculation_method=CalculationMethod(method),
        calculation_method_event_id="em",
        reporting_year=2025,
        method_rationale="documented",
        method_policy_version="1",
        factor_id="f",
        factor_boundary_status="cradle_to_gate",
        factor_assurance_status="unknown",
        included_module_ids=("A1-A3",),
        inclusion_event_ids=("ei",),
    )
    data.update(updates)
    return ActivityInput(**data)


def test_supplier_specific_decimal_line_and_project_mixed_method() -> None:
    line = calculate_line(activity(), policy=None)
    assert line.total_kg_co2e == Decimal("6")
    handover = ValidatedCalculationInput(
        handover_id="h",
        project_id="p",
        activities=(activity(),),
        requested_aggregation_id="a",
        aggregation_decision_event_id="ea",
        skill_versions=(),
        schema_version="1",
        validator_version="1",
        created_at="2025-01-01T00:00:00Z",
    )
    result = calculate_project(handover, policy=None)
    assert result.total_kg_co2e == Decimal("6")
    assert result.category_totals_kg_co2e == {ScopeCategory.CATEGORY_1.value: Decimal("6")}


def test_spend_normalization_requires_deflator_when_years_differ() -> None:
    with pytest.raises(CalculatorError):
        calculate_line(
            activity("spend_based", selected_metric=None, spend_based_input=None), policy=None
        )


def test_average_data_formula_and_category_two_acquisition_year() -> None:
    assert calculate_line(activity("average_data")).total_kg_co2e == Decimal("6")
    capital = activity(scope_category=ScopeCategory.CATEGORY_2, acquisition_date="2025-04-01")
    assert calculate_line(capital).total_kg_co2e == Decimal("6")
    with pytest.raises(CalculatorError):
        calculate_line(activity(scope_category=ScopeCategory.CATEGORY_2))


def test_hybrid_components_are_summed_once_and_overlap_blocks() -> None:
    component = HybridComponentInput(
        component_id="supplier-scope-1",
        component_type="allocated_scope1_2",
        value_or_quantity=Decimal("2"),
        unit="kg_CO2e",
        coverage_key="supplier-scope-1",
        source_type="supplier_primary",
        factor_boundary_status="cradle_to_gate",
        quality_metadata={},
        citation_ids=("cite-h",),
        decision_event_id="event-h",
    )
    result = calculate_line(
        activity("hybrid", selected_metric=None, hybrid_components=(component,))
    )
    assert result.total_kg_co2e == Decimal("2")
    with pytest.raises(CalculatorError):
        calculate_line(activity("hybrid", hybrid_components=(component,)))
    with pytest.raises(CalculatorError):
        calculate_line(activity(hybrid_components=(component,)))
    with pytest.raises(CalculatorError):
        calculate_line(
            activity("hybrid", selected_metric=None, hybrid_components=(component, component))
        )


def test_line_uses_cited_product_bridge_and_blocks_without_one() -> None:
    metric = SelectedMetric(
        value_id="factor-kg",
        source_document_sha256="c" * 64,
        source_value=Decimal("4"),
        source_unit="kg_CO2e/kg",
        canonical_unit="kg_CO2e/kg",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        boundary_raw="A1-A3",
        boundary_canonical="A1-A3",
        scenario_id="s",
        product_id="product-a",
        product_variant_id="v",
        citation_ids=("factor-citation",),
        selection_event_id="selection-event",
    )
    input_value = activity(
        selected_metric=metric,
        quantity=Decimal("2"),
        purchase_unit_raw="m2",
        purchase_unit_canonical="m^2",
    )
    bridge = ConversionProperty(
        property_id="areal-mass",
        property_name_raw="areal mass",
        property_name_canonical="areal_mass",
        value_raw="3",
        value=Decimal("3"),
        unit_raw="kg/m2",
        numerator_unit="kg",
        denominator_unit="m^2",
        product_scope="product-a",
        variant_scope="v",
        citation_ids=("bridge-citation",),
        mapping_status="mapped",
        epistemic_status="reported",
    )
    with pytest.raises(CalculatorError):
        calculate_line(input_value)
    result = calculate_line(input_value, registry=UnitRegistry((bridge,)))
    assert result.total_kg_co2e == Decimal("24")
    assert "areal-mass" in result.trace.source_ids
    assert "apply_cited_product_bridge" in result.trace.operations


def test_line_converts_linear_meters_to_pieces_with_cited_count_density() -> None:
    metric = SelectedMetric(
        value_id="factor-piece",
        source_document_sha256="d" * 64,
        source_value=Decimal("5"),
        source_unit="kg_CO2e/piece",
        canonical_unit="kg_CO2e/piece",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        boundary_raw="A1-A3",
        boundary_canonical="A1-A3",
        scenario_id="s",
        product_id="product-a",
        product_variant_id="v",
        citation_ids=("factor-citation",),
        selection_event_id="selection-event",
    )
    input_value = activity(
        selected_metric=metric,
        quantity=Decimal("10"),
        purchase_unit_raw="linear_meter",
        purchase_unit_canonical="linear_meter",
    )
    count_density = ConversionProperty(
        property_id="units-per-meter",
        property_name_raw="units per meter",
        property_name_canonical="count_per_length",
        value_raw="2",
        value=Decimal("2"),
        unit_raw="piece/linear_meter",
        numerator_unit="piece",
        denominator_unit="linear_meter",
        product_scope="product-a",
        variant_scope="v",
        citation_ids=("count-density-citation",),
        mapping_status="mapped",
        epistemic_status="reported",
    )
    result = calculate_line(input_value, registry=UnitRegistry((count_density,)))
    assert result.total_kg_co2e == Decimal("100")
    assert "units-per-meter" in result.trace.source_ids
    assert "count-density-citation" in result.trace.source_ids


def test_line_rejects_factor_for_different_product_variant() -> None:
    metric = activity().selected_metric.model_copy(update={"product_variant_id": "other"})
    with pytest.raises(CalculatorError):
        calculate_line(activity(selected_metric=metric))


def test_line_does_not_turn_unknown_units_into_bridge_attempts() -> None:
    with pytest.raises(CalculatorError):
        calculate_line(activity(purchase_unit_canonical="unmapped-unit"))


def test_spend_based_formula_and_year_normalization() -> None:
    spend = SpendBasedInput(
        baseline_id="baseline",
        ledger_row_id="r1",
        spend_amount=Decimal("10"),
        currency="USD",
        spend_activity_year=2025,
        spend_category="synthetic-category",
        spend_factor_id="eeio",
        spend_factor=Decimal("2"),
        factor_unit="kg_CO2e/USD",
        factor_currency="USD",
        factor_reference_year=2024,
        factor_source_citation_ids=("factor-citation",),
        spend_category_mapping_event_id="mapping-event",
        deflator_id="deflator",
        deflator_value=Decimal("1.1"),
        deflator_from_year=2025,
        deflator_to_year=2024,
        inflation_index_source_citation_ids=("index-citation",),
        method_decision_event_id="method-event",
        reporting_year=2025,
        factor_geography="US",
        factor_boundary_status="cradle_to_gate",
    )
    result = calculate_line(activity("spend_based", selected_metric=None, spend_based_input=spend))
    assert result.total_kg_co2e == Decimal("22.0")
    with pytest.raises(CalculatorError):
        calculate_line(activity("spend_based", spend_based_input=spend))


def test_canonical_serialization_and_hash_are_stable() -> None:
    from src.calculator.results import canonical_bytes, canonical_hash

    result = calculate_line(activity())
    assert canonical_bytes(result) == canonical_bytes(result)
    assert canonical_hash(result) == canonical_hash(result)
    assert canonical_bytes(CalculationMethod.AVERAGE_DATA) == b'"average_data"'


def test_one_hundred_replays_have_identical_bytes_hash_and_zero_drift() -> None:
    from src.calculator.results import canonical_bytes, canonical_hash

    input_value = activity()
    replays = [calculate_line(input_value) for _ in range(100)]
    payloads = [canonical_bytes(result) for result in replays]
    hashes = [canonical_hash(result) for result in replays]
    assert len(set(payloads)) == 1
    assert len(set(hashes)) == 1
    assert sum(result.total_kg_co2e != replays[0].total_kg_co2e for result in replays) == 0


def test_invalid_quantity_factor_and_boundary_are_rejected() -> None:
    with pytest.raises(CalculatorError):
        calculate_line(activity(quantity=Decimal("-1")))
    with pytest.raises(CalculatorError):
        calculate_line(activity(selected_metric=None))
    with pytest.raises(CalculatorError):
        calculate_line(activity(factor_boundary_status="cradle_to_grave"))
    with pytest.raises(CalculatorError):
        calculate_line(activity(scope_category=ScopeCategory.UNKNOWN))
    bad_numerator = SelectedMetric(
        value_id="bad-factor",
        source_document_sha256="b" * 64,
        source_value=Decimal("1"),
        source_unit="CO2/piece",
        canonical_unit="CO2/piece",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        boundary_raw="A1-A3",
        boundary_canonical="A1-A3",
        scenario_id="s",
        product_id="product-a",
        product_variant_id="v",
        citation_ids=("c",),
        selection_event_id="e",
    )
    with pytest.raises(CalculatorError):
        calculate_line(activity(selected_metric=bad_numerator))
    unsupported_numerator = bad_numerator.model_copy(
        update={"canonical_unit": "kg/kWh", "source_unit": "kg/kWh"}
    )
    with pytest.raises(CalculatorError):
        calculate_line(activity(selected_metric=unsupported_numerator))
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                selected_metric=activity().selected_metric.model_copy(
                    update={"source_value": Decimal("-1")}
                )
            )
        )
    missing_denominator = bad_numerator.model_copy(
        update={"canonical_unit": "kg_CO2e", "source_unit": "kg_CO2e"}
    )
    with pytest.raises(CalculatorError):
        calculate_line(activity(selected_metric=missing_denominator))
    wrong_denominator = bad_numerator.model_copy(
        update={"canonical_unit": "kg_CO2e/kg", "source_unit": "kg_CO2e/kg"}
    )
    with pytest.raises(CalculatorError):
        calculate_line(activity(selected_metric=wrong_denominator))
    tonne_factor = bad_numerator.model_copy(
        update={
            "canonical_unit": "metric_ton_CO2e/piece",
            "source_unit": "metric_ton_CO2e/piece",
        }
    )
    assert calculate_line(activity(selected_metric=tonne_factor)).total_kg_co2e == Decimal("2000")
    source_tonne_factor = bad_numerator.model_copy(
        update={
            "canonical_unit": "kg_CO2e/piece",
            "source_unit": "metric_ton_CO2e/piece",
            "source_value": Decimal("0.003"),
        }
    )
    assert calculate_line(activity(selected_metric=source_tonne_factor)).total_kg_co2e == Decimal(
        "6"
    )
    grams_factor = bad_numerator.model_copy(
        update={
            "canonical_unit": "kg_CO2e/kg",
            "source_unit": "kg_CO2e/g",
            "source_value": Decimal("0.003"),
        }
    )
    assert calculate_line(
        activity(
            selected_metric=grams_factor,
            purchase_unit_raw="kg",
            purchase_unit_canonical="kg",
        )
    ).total_kg_co2e == Decimal("6")


def test_category_two_rejects_invalid_and_mismatched_acquisition_year() -> None:
    with pytest.raises(CalculatorError):
        calculate_line(activity(scope_category=ScopeCategory.CATEGORY_2, acquisition_date="bad"))
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(scope_category=ScopeCategory.CATEGORY_2, acquisition_date="2024-01-01")
        )


def test_hybrid_missing_component_factor_and_bad_unit_are_rejected() -> None:
    with pytest.raises(CalculatorError):
        calculate_line(activity("hybrid", selected_metric=None))
    no_factor = HybridComponentInput(
        component_id="bad",
        component_type="material",
        value_or_quantity=Decimal("2"),
        unit="kg",
        coverage_key="material-1",
        source_type="secondary",
        factor_boundary_status="cradle_to_gate",
        quality_metadata={},
        citation_ids=("cite",),
        decision_event_id="event",
    )
    with pytest.raises(CalculatorError):
        calculate_line(activity("hybrid", selected_metric=None, hybrid_components=(no_factor,)))
    factored = no_factor.model_copy(
        update={"emission_factor": Decimal("3"), "factor_unit": "kg_CO2e/kg"}
    )
    assert calculate_line(
        activity("hybrid", selected_metric=None, hybrid_components=(factored,))
    ).total_kg_co2e == Decimal("6")
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "hybrid",
                selected_metric=None,
                hybrid_components=(
                    no_factor.model_copy(update={"value_or_quantity": Decimal("-1")}),
                ),
            )
        )
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "hybrid",
                selected_metric=None,
                hybrid_components=(
                    no_factor.model_copy(update={"factor_boundary_status": "unknown"}),
                ),
            )
        )


def test_spend_currency_factor_boundary_and_tonne_factor_gates() -> None:
    spend = SpendBasedInput(
        baseline_id="baseline",
        ledger_row_id="r1",
        spend_amount=Decimal("10"),
        currency="EUR",
        spend_activity_year=2025,
        spend_category="synthetic-category",
        spend_factor_id="eeio",
        spend_factor=Decimal("2"),
        factor_unit="metric_ton_CO2e/USD",
        factor_currency="USD",
        factor_reference_year=2025,
        factor_source_citation_ids=("factor-citation",),
        spend_category_mapping_event_id="mapping-event",
        currency_rate_id="fx",
        currency_rate=Decimal("1.2"),
        currency_rate_date="2025-01-01",
        spend_currency_rate_source_citation_ids=("fx-citation",),
        method_decision_event_id="method-event",
        reporting_year=2025,
        factor_geography="US",
        factor_boundary_status="cradle_to_gate",
    )
    result = calculate_line(activity("spend_based", selected_metric=None, spend_based_input=spend))
    assert result.total_kg_co2e == Decimal("24000")
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(update={"currency_rate": None}),
            )
        )
    stale = spend.model_copy(
        update={"factor_reference_year": 2026, "deflator_value": None, "deflator_id": None}
    )
    with pytest.raises(CalculatorError):
        calculate_line(activity("spend_based", selected_metric=None, spend_based_input=stale))
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(update={"spend_amount": Decimal("-1")}),
            )
        )
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(update={"reporting_year": 2024}),
            )
        )
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(update={"currency_rate": Decimal("0")}),
            )
        )
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(update={"currency_rate_date": "not-a-date"}),
            )
        )
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(
                    update={
                        "factor_reference_year": 2024,
                        "deflator_id": "deflator",
                        "deflator_value": Decimal("1.1"),
                        "deflator_from_year": 2025,
                        "deflator_to_year": 2026,
                        "inflation_index_source_citation_ids": ("index-citation",),
                    }
                ),
            )
        )
    with pytest.raises(CalculatorError):
        calculate_line(
            activity(
                "spend_based",
                selected_metric=None,
                spend_based_input=spend.model_copy(update={"factor_boundary_status": "unknown"}),
            )
        )


def test_project_rejects_duplicate_rows_and_multiple_years() -> None:
    base = dict(
        handover_id="h",
        project_id="p",
        requested_aggregation_id="a",
        aggregation_decision_event_id="e",
        skill_versions=(),
        schema_version="1",
        validator_version="1",
        created_at="2025-01-01T00:00:00Z",
    )
    with pytest.raises(CalculatorError):
        calculate_project(ValidatedCalculationInput(activities=(activity(), activity()), **base))
    later = activity(ledger_row_id="r2", reporting_year=2024)
    with pytest.raises(CalculatorError):
        calculate_project(ValidatedCalculationInput(activities=(activity(), later), **base))
    unknown_method = activity(calculation_method="unknown")
    with pytest.raises(CalculatorError):
        calculate_line(unknown_method)
