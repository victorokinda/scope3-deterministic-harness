"""Strict immutable handover and result contracts for calculation."""

from datetime import datetime
from decimal import Decimal

from .common import Hash256, Id, StrictModel
from .enums import CalculationMethod, ScopeCategory


class SelectedMetric(StrictModel):
    value_id: Id
    source_document_sha256: Hash256
    source_value: Decimal
    source_unit: str
    canonical_unit: str
    indicator_raw: str
    indicator_canonical: str
    boundary_raw: str
    boundary_canonical: str
    scenario_id: Id
    product_id: Id
    product_variant_id: Id
    citation_ids: tuple[Id, ...]
    selection_event_id: Id


class HybridComponentInput(StrictModel):
    component_id: Id
    component_type: str
    value_or_quantity: Decimal
    unit: str
    emission_factor_id: str | None = None
    emission_factor: Decimal | None = None
    factor_unit: str | None = None
    coverage_key: str
    allocation_basis: str | None = None
    allocation_fraction: Decimal | None = None
    source_type: str
    factor_boundary_status: str
    quality_metadata: dict[str, str]
    citation_ids: tuple[Id, ...]
    decision_event_id: Id


class SpendBasedInput(StrictModel):
    baseline_id: Id
    ledger_row_id: Id
    spend_amount: Decimal
    currency: str
    spend_activity_year: int
    spend_category: str
    spend_factor_id: Id
    spend_factor: Decimal
    factor_unit: str
    factor_currency: str
    factor_reference_year: int
    factor_source_citation_ids: tuple[Id, ...]
    spend_category_mapping_event_id: Id
    currency_rate_id: str | None = None
    currency_rate: Decimal | None = None
    currency_rate_date: str | None = None
    deflator_id: str | None = None
    deflator_value: Decimal | None = None
    deflator_from_year: int | None = None
    deflator_to_year: int | None = None
    method_decision_event_id: Id
    reporting_year: int
    factor_geography: str
    factor_boundary_status: str
    inflation_index_id: str | None = None
    inflation_index_source_citation_ids: tuple[Id, ...] = ()
    spend_currency_rate_source_citation_ids: tuple[Id, ...] = ()


class ActivityInput(StrictModel):
    ledger_row_id: Id
    quantity_raw: str
    quantity: Decimal
    purchase_unit_raw: str
    purchase_unit_canonical: str
    product_variant_id: Id | None = None
    document_id: str | None = None
    selected_metric: SelectedMetric | None = None
    scope_category: ScopeCategory
    scope_category_event_id: Id
    calculation_method: CalculationMethod
    calculation_method_event_id: Id
    reporting_year: int
    acquisition_date: str | None = None
    method_rationale: str
    method_policy_version: str
    factor_id: str | None = None
    factor_boundary_status: str
    factor_period: str | None = None
    factor_geography: str | None = None
    factor_technology: str | None = None
    factor_source_type: str | None = None
    factor_assurance_status: str
    factor_assurance_type: str | None = None
    primary_data_share: Decimal | None = None
    secondary_data_share: Decimal | None = None
    hybrid_components: tuple[HybridComponentInput, ...] = ()
    spend_based_input: SpendBasedInput | None = None
    method_assumptions: tuple[str, ...] = ()
    included_module_ids: tuple[str, ...]
    inclusion_event_ids: tuple[str, ...]
    bridge_property_ids: tuple[str, ...] = ()
    allocation_event_id: str | None = None
    reviewer_decision_event_ids: tuple[str, ...] = ()


class ValidatedCalculationInput(StrictModel):
    handover_id: Id
    project_id: Id
    activities: tuple[ActivityInput, ...]
    requested_aggregation_id: Id
    aggregation_decision_event_id: Id
    skill_versions: tuple[str, ...]
    schema_version: str
    validator_version: str
    created_at: datetime


class CalculationTrace(StrictModel):
    trace_id: Id
    formula: str
    inputs: dict[str, str]
    operations: tuple[str, ...]
    output_value: str
    output_unit: str
    source_ids: tuple[Id, ...]
    calculator_version: str


class CalculationResult(StrictModel):
    result_id: Id
    handover_id: Id
    project_id: Id
    scope_category: ScopeCategory
    reporting_year: int
    total_kg_co2e: Decimal
    total_metric_ton_co2e: Decimal
    calculation_method: CalculationMethod
    trace_ids: tuple[Id, ...]
    created_at: datetime
    calculator_version: str


class LineCalculationResult(StrictModel):
    ledger_row_id: Id
    scope_category: ScopeCategory
    reporting_year: int
    calculation_method: CalculationMethod
    total_kg_co2e: Decimal
    total_metric_ton_co2e: Decimal
    trace: CalculationTrace


class ProjectResult(StrictModel):
    project_id: Id
    reporting_year: int
    total_kg_co2e: Decimal
    total_metric_ton_co2e: Decimal
    category_totals_kg_co2e: dict[str, Decimal]
    line_results: tuple[LineCalculationResult, ...]
    calculator_version: str
