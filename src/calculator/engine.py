"""Offline deterministic Cat1/Cat2 activity and project calculation."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from ..exceptions import CalculatorError, calculation_error
from ..models.calculation import (
    ActivityInput,
    CalculationTrace,
    LineCalculationResult,
    ProjectResult,
    SelectedMetric,
    ValidatedCalculationInput,
)
from ..models.enums import CalculationMethod, ExceptionCode
from .bridges import ConversionTrace, resolve_bridge
from .results import canonical_hash
from .units import DECIMAL_PRECISION, REGISTRY_VERSION, UnitRegistry, convert_activity, map_unit

CALCULATOR_VERSION = "scope3-calculator-1.0.0"


@dataclass(frozen=True)
class CalculationPolicy:
    version: str = "calculation-policy-1"
    rounding_mode: str = "ROUND_HALF_EVEN"
    presentation_scale: int = 6


def _factor_for(
    metric: SelectedMetric,
    activity_unit: str,
    activity_quantity: Decimal,
    registry: UnitRegistry,
) -> tuple[Decimal, Decimal, ConversionTrace | None, tuple[str, ...]]:
    if "/" not in metric.canonical_unit or "/" not in metric.source_unit:
        raise calculation_error(
            ExceptionCode.ERR_UNIT_INCOMPATIBLE,
            "Emission factor must include a denominator unit.",
            metric.value_id,
            remediation="Provide an evidenced emissions-per-activity-unit factor.",
        )
    canonical_numerator_raw, canonical_denominator_raw = metric.canonical_unit.split("/", 1)
    source_numerator_raw, source_denominator_raw = metric.source_unit.split("/", 1)
    canonical_numerator = map_unit(canonical_numerator_raw.strip())
    canonical_denominator = map_unit(canonical_denominator_raw.strip())
    source_numerator = map_unit(source_numerator_raw.strip())
    source_denominator = map_unit(source_denominator_raw.strip())
    if canonical_numerator.canonical not in {"g_CO2e", "kg_CO2e", "metric_ton_CO2e"}:
        raise calculation_error(
            ExceptionCode.ERR_UNIT_INCOMPATIBLE,
            "Factor numerator is not a supported CO2e unit.",
            metric.value_id,
            remediation="Map the factor to kg_CO2e or metric_ton_CO2e with evidence.",
        )
    factor = metric.source_value
    if factor < 0:
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "Emission factor cannot be negative without a documented credit convention.",
            metric.value_id,
            remediation="Provide a supported credit convention or correct the factor value.",
        )
    if source_numerator.canonical != canonical_numerator.canonical:
        factor *= convert_activity(
            Decimal(1), source_numerator.canonical, canonical_numerator.canonical
        )
    if source_denominator.canonical != canonical_denominator.canonical:
        factor *= convert_activity(
            Decimal(1), canonical_denominator.canonical, source_denominator.canonical
        )
    factor *= convert_activity(Decimal(1), canonical_numerator.canonical, "kg_CO2e")
    bridge_trace = None
    try:
        converted_activity = convert_activity(
            activity_quantity, activity_unit, canonical_denominator.canonical
        )
    except CalculatorError as exc:
        if exc.metadata.code != ExceptionCode.ERR_UNIT_INCOMPATIBLE:
            raise
        bridge_trace = resolve_bridge(
            activity_quantity,
            activity_unit,
            canonical_denominator.canonical,
            registry.conversion_properties,
            product_variant_id=metric.product_variant_id,
            product_id=metric.product_id,
        )
        converted_activity = bridge_trace.converted_value
    mapping_events = (
        source_numerator.event,
        source_denominator.event,
        canonical_numerator.event,
        canonical_denominator.event,
    )
    return factor, converted_activity, bridge_trace, mapping_events


def calculate_line(
    input: ActivityInput,
    registry: UnitRegistry | None = None,
    policy: CalculationPolicy | None = None,
) -> LineCalculationResult:
    policy = policy or CalculationPolicy()
    registry = registry or UnitRegistry()
    if input.quantity < 0 or not input.quantity.is_finite():
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "Activity quantity must be finite and nonnegative.",
            input.ledger_row_id,
            remediation="Correct the validated quantity or provide a documented credit convention.",
        )
    if str(input.scope_category) == "unknown":
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "Scope category is unresolved.",
            input.ledger_row_id,
            remediation="Record an approved accounting-policy classification.",
        )
    if input.factor_boundary_status not in {
        "cradle_to_gate",
        "mapped_cradle_to_gate",
        "composite_cradle_to_gate",
    }:
        raise calculation_error(
            ExceptionCode.ERR_CALCULATION_BLOCKED,
            "Factor boundary is not eligible for Cat1/Cat2 calculation.",
            input.ledger_row_id,
            remediation=(
                "Select an evidenced cradle-to-gate factor or resolve the boundary through review."
            ),
        )
    if str(input.scope_category) == "scope3_category_2_capital_goods":
        if input.acquisition_date is None:
            raise calculation_error(
                ExceptionCode.ERR_VALIDATION,
                "Category 2 requires an acquisition date.",
                input.ledger_row_id,
                remediation="Provide the evidenced acquisition date for annual recognition.",
            )
        try:
            acquisition_year = date.fromisoformat(input.acquisition_date).year
        except ValueError as exc:
            raise calculation_error(
                ExceptionCode.ERR_VALIDATION,
                "Category 2 acquisition date is not a valid ISO date.",
                input.ledger_row_id,
                remediation="Provide acquisition date in YYYY-MM-DD form.",
            ) from exc
        if acquisition_year != input.reporting_year:
            raise calculation_error(
                ExceptionCode.ERR_VALIDATION,
                "Category 2 emissions must be recognized in acquisition year.",
                input.ledger_row_id,
                remediation="Calculate the capital good in its acquisition reporting year.",
            )
    method = CalculationMethod(input.calculation_method)
    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        if method in {CalculationMethod.SUPPLIER_SPECIFIC, CalculationMethod.AVERAGE_DATA}:
            if input.hybrid_components or input.spend_based_input is not None:
                raise calculation_error(
                    ExceptionCode.ERR_METHOD_INPUT,
                    "Physical factor methods cannot include hybrid or spend inputs.",
                    input.ledger_row_id,
                    remediation="Keep only fields required by the selected physical factor method.",
                )
            metric = input.selected_metric
            if metric is None:
                raise calculation_error(
                    ExceptionCode.ERR_METHOD_INPUT,
                    "This method requires a selected product factor.",
                    input.ledger_row_id,
                    remediation="Provide the method-required factor input.",
                )
            if metric.product_variant_id != input.product_variant_id:
                raise calculation_error(
                    ExceptionCode.ERR_VALIDATION,
                    "Selected factor product variant does not match the activity.",
                    input.ledger_row_id,
                    metric.value_id,
                    remediation="Select a factor for the activity's evidenced product variant.",
                )
            factor, converted_activity, bridge_trace, factor_mapping_events = _factor_for(
                metric, input.purchase_unit_canonical, input.quantity, registry
            )
            result = converted_activity * factor
            formula = "activity_quantity * cradle_to_gate_emission_factor"
            quantity_mapping = map_unit(input.purchase_unit_raw)
            operands = {
                "quantity": str(input.quantity),
                "quantity_raw": input.quantity_raw,
                "quantity_unit_raw": input.purchase_unit_raw,
                "quantity_unit": input.purchase_unit_canonical,
                "quantity_unit_mapping_event": quantity_mapping.event,
                "converted_activity": str(converted_activity),
                "converted_activity_unit": metric.canonical_unit.split("/", 1)[1].strip(),
                "factor": str(metric.source_value),
                "factor_unit_raw": metric.source_unit,
                "factor_unit": metric.canonical_unit,
                "factor_unit_mapping_events": ",".join(factor_mapping_events),
            }
            sources: tuple[str, ...] = (
                input.ledger_row_id,
                metric.value_id,
                *metric.citation_ids,
                metric.selection_event_id,
                *(() if bridge_trace is None else bridge_trace.property_ids),
                *(() if bridge_trace is None else bridge_trace.citation_ids),
            )
            ops: tuple[str, ...] = ("validate_factor_boundary", "validate_dimensions")
            if bridge_trace is not None:
                ops += ("apply_cited_product_bridge",)
            ops += ("multiply_decimal",)
        elif method == CalculationMethod.HYBRID:
            if input.selected_metric is not None or input.spend_based_input is not None:
                raise calculation_error(
                    ExceptionCode.ERR_METHOD_INPUT,
                    "Hybrid method cannot include a whole-product factor or spend input.",
                    input.ledger_row_id,
                    remediation="Supply only the evidenced disjoint hybrid components.",
                )
            if not input.hybrid_components:
                raise calculation_error(
                    ExceptionCode.ERR_METHOD_INPUT,
                    "Hybrid calculation requires evidenced components.",
                    input.ledger_row_id,
                    remediation="Provide disjoint, cited hybrid components.",
                )
            keys = [c.coverage_key for c in input.hybrid_components]
            if len(keys) != len(set(keys)):
                raise calculation_error(
                    ExceptionCode.ERR_HYBRID_OVERLAP,
                    "Hybrid components overlap on a coverage key.",
                    input.ledger_row_id,
                    remediation="Resolve overlap and document component coverage.",
                )
            result = Decimal(0)
            for component in input.hybrid_components:
                if component.value_or_quantity < 0 or (
                    component.emission_factor is not None and component.emission_factor < 0
                ):
                    raise calculation_error(
                        ExceptionCode.ERR_VALIDATION,
                        "Hybrid quantities and factors must be nonnegative.",
                        component.component_id,
                        remediation=(
                            "Correct the component or document a supported credit convention."
                        ),
                    )
                if component.factor_boundary_status not in {
                    "cradle_to_gate",
                    "mapped_cradle_to_gate",
                    "composite_cradle_to_gate",
                }:
                    raise calculation_error(
                        ExceptionCode.ERR_CALCULATION_BLOCKED,
                        "Hybrid component factor boundary is ineligible.",
                        component.component_id,
                        remediation="Use an evidenced in-boundary component factor.",
                    )
                if component.emission_factor is None:
                    if "co2e" not in component.unit.casefold():
                        raise calculation_error(
                            ExceptionCode.ERR_METHOD_INPUT,
                            "Hybrid component lacks an emission factor.",
                            component.component_id,
                            remediation="Provide an evidenced component emissions value or factor.",
                        )
                    result += component.value_or_quantity
                else:
                    result += component.value_or_quantity * component.emission_factor
            formula = "sum(disjoint_hybrid_components)"
            operands = {c.component_id: str(c.value_or_quantity) for c in input.hybrid_components}
            sources = (
                input.ledger_row_id,
                *(c.component_id for c in input.hybrid_components),
                *(
                    i
                    for c in input.hybrid_components
                    for i in (*c.citation_ids, c.decision_event_id)
                ),
            )
            ops = ("validate_disjoint_coverage", "sum_decimal")
        elif method == CalculationMethod.SPEND_BASED:
            if input.selected_metric is not None or input.hybrid_components:
                raise calculation_error(
                    ExceptionCode.ERR_METHOD_INPUT,
                    "Spend-based method cannot include product factor or hybrid inputs.",
                    input.ledger_row_id,
                    remediation="Supply spend input only for the selected spend-based method.",
                )
            spend = input.spend_based_input
            if spend is None:
                raise calculation_error(
                    ExceptionCode.ERR_METHOD_INPUT,
                    "Spend-based calculation requires spend input.",
                    input.ledger_row_id,
                    remediation=(
                        "Provide spend, factor, year, currency, and normalization evidence."
                    ),
                )
            if spend.factor_boundary_status not in {
                "cradle_to_gate",
                "mapped_cradle_to_gate",
                "composite_cradle_to_gate",
            }:
                raise calculation_error(
                    ExceptionCode.ERR_CALCULATION_BLOCKED,
                    "Spend factor boundary is ineligible.",
                    spend.spend_factor_id,
                    remediation="Use an eligible cradle-to-gate EEIO factor.",
                )
            if spend.spend_amount < 0 or spend.spend_factor < 0:
                raise calculation_error(
                    ExceptionCode.ERR_VALIDATION,
                    "Spend amount and emissions factor must be nonnegative.",
                    input.ledger_row_id,
                    remediation=(
                        "Correct the spend/factor or document a supported credit convention."
                    ),
                )
            if (
                spend.spend_activity_year != input.reporting_year
                or spend.reporting_year != input.reporting_year
            ):
                raise calculation_error(
                    ExceptionCode.ERR_VALIDATION,
                    "Spend-based activity year must match the calculation reporting year.",
                    input.ledger_row_id,
                    remediation="Use reporting-year spend and align spend input reporting year.",
                )
            normalized = spend.spend_amount
            if spend.currency != spend.factor_currency:
                if (
                    spend.currency_rate is None
                    or spend.currency_rate_id is None
                    or spend.currency_rate_date is None
                    or not spend.spend_currency_rate_source_citation_ids
                ):
                    raise calculation_error(
                        ExceptionCode.ERR_METHOD_INPUT,
                        "Cross-currency spend requires dated cited FX evidence.",
                        input.ledger_row_id,
                        remediation="Provide dated FX rate, source citation, and rate ID.",
                    )
                if spend.currency_rate <= 0:
                    raise calculation_error(
                        ExceptionCode.ERR_VALIDATION,
                        "Currency conversion rate must be positive.",
                        spend.currency_rate_id,
                        remediation="Provide a positive cited exchange rate.",
                    )
                try:
                    date.fromisoformat(spend.currency_rate_date)
                except ValueError as exc:
                    raise calculation_error(
                        ExceptionCode.ERR_VALIDATION,
                        "Currency conversion date must use ISO YYYY-MM-DD format.",
                        spend.currency_rate_id,
                        remediation="Provide the FX observation date in ISO form.",
                    ) from exc
                normalized *= spend.currency_rate
            if spend.spend_activity_year != spend.factor_reference_year:
                if (
                    spend.deflator_value is None
                    or spend.deflator_id is None
                    or not spend.inflation_index_source_citation_ids
                ):
                    raise calculation_error(
                        ExceptionCode.ERR_METHOD_INPUT,
                        "Spend year differs from factor year without cited deflator.",
                        input.ledger_row_id,
                        remediation="Provide an explicit cited factor-year deflator.",
                    )
                if (
                    spend.deflator_value <= 0
                    or spend.deflator_from_year != spend.spend_activity_year
                    or spend.deflator_to_year != spend.factor_reference_year
                ):
                    raise calculation_error(
                        ExceptionCode.ERR_VALIDATION,
                        "Deflator value and year range must match the spend and factor years.",
                        spend.deflator_id,
                        remediation=(
                            "Provide a positive deflator from the spend year to factor year."
                        ),
                    )
                normalized *= spend.deflator_value
            result = normalized * spend.spend_factor
            if "metric_ton" in spend.factor_unit:
                result *= Decimal(1000)
            formula = "normalized_market_spend * cradle_to_gate_EEIO_factor"
            operands = {
                "spend": str(spend.spend_amount),
                "factor": str(spend.spend_factor),
                "normalized_spend": str(normalized),
            }
            sources = (
                input.ledger_row_id,
                spend.spend_factor_id,
                *spend.factor_source_citation_ids,
                spend.method_decision_event_id,
            )
            ops = (
                "normalize_currency_if_required",
                "normalize_factor_year_if_required",
                "multiply_decimal",
            )
        else:
            raise calculation_error(
                ExceptionCode.ERR_METHOD_INPUT,
                "Unknown calculation method.",
                input.ledger_row_id,
                remediation="Select one of the four supported methods.",
            )
    trace = CalculationTrace(
        trace_id="trace-" + canonical_hash((input.ledger_row_id, operands, str(result)))[0:24],
        formula=formula,
        inputs={
            **operands,
            "decimal_precision": str(DECIMAL_PRECISION),
            "rounding_policy": policy.rounding_mode,
            "registry_version": REGISTRY_VERSION,
        },
        operations=ops,
        output_value=str(result),
        output_unit="kg_CO2e",
        source_ids=tuple(dict.fromkeys(sources)),
        calculator_version=CALCULATOR_VERSION,
    )
    return LineCalculationResult(
        ledger_row_id=input.ledger_row_id,
        scope_category=input.scope_category,
        reporting_year=input.reporting_year,
        calculation_method=method,
        total_kg_co2e=result,
        total_metric_ton_co2e=result / Decimal(1000),
        trace=trace,
    )


def calculate_project(
    inputs: ValidatedCalculationInput, policy: CalculationPolicy | None = None
) -> ProjectResult:
    ids = [a.ledger_row_id for a in inputs.activities]
    if len(ids) != len(set(ids)):
        raise calculation_error(
            ExceptionCode.ERR_CATEGORY_DUPLICATE,
            "A ledger line appears more than once in the calculation handover.",
            remediation=(
                "Remove duplicate activity rows or provide explicitly disjoint line splits."
            ),
        )
    lines = tuple(calculate_line(activity, policy=policy) for activity in inputs.activities)
    years = {line.reporting_year for line in lines}
    if len(years) > 1:
        raise calculation_error(
            ExceptionCode.ERR_VALIDATION,
            "Project aggregation contains multiple reporting years.",
            inputs.project_id,
            remediation="Aggregate each reporting year separately.",
        )
    with localcontext() as ctx:
        ctx.prec = DECIMAL_PRECISION
        total = sum((line.total_kg_co2e for line in lines), Decimal(0))
        metric_ton_total = total / Decimal(1000)
        category_totals = {
            category: sum(
                (line.total_kg_co2e for line in lines if line.scope_category == category),
                Decimal(0),
            )
            for category in {line.scope_category for line in lines}
        }
    return ProjectResult(
        project_id=inputs.project_id,
        reporting_year=next(iter(years), 0),
        total_kg_co2e=total,
        total_metric_ton_co2e=metric_ton_total,
        category_totals_kg_co2e=category_totals,
        line_results=lines,
        calculator_version=CALCULATOR_VERSION,
    )
