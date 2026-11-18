# SPEC_03 — Deterministic Calculator and Scripts

**Version:** 1.2
**Status:** Contract baseline

**Tier 3B master mapping:** Stage 4 module; T3B-04 master specification; see [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

**Supporting Tier 3A requirements:** Stage 4 deterministic computation; requirements `Q03_SPEND_LIMITS`, `Q03_PHYSICAL`, `Q03_METHODOLOGY_SCOPE`, `Q09_CALCULATION_BOUNDARY`, `Q10_UNCERTAINTY`.

## 1. Calculator boundary

Only validated, explicitly selected records enter calculation. Calculation code performs unit conversion, module aggregation, activity multiplication, line aggregation, and project aggregation. LLM/KIE/judge code must never execute or propose arithmetic results. Use Python `Decimal` for source/accounting quantities and `Pint` for dimensional validation/conversion; do not round intermediate values. Pin Decimal context and calculator version in each calculation record.

### 1.1 Governing guidance and tool applicability

This contract implements the local GHG Protocol *Technical Guidance for Calculating Scope 3 Emissions* (2013, v1.0), Introduction and Category 1/2 chapters (printed pp. 7, 13–14, 18, 20–37), and Appendix D. It is an inventory-calculation contract, not a product-footprint standard. The reviewed local PDF SHA-256 is `d231248e0d64a9b500164ca45bba1509020e54de813a9fb97439d5ee02265432`; preserve this guidance version/hash in release metadata. The calculation-tools catalog requires attention to quality control and activity-data quality before estimating, notes that multiple tools may be needed, and lists sector tools for industries such as cement, iron/steel, aluminum, pulp/paper, wood, and lime; it lists no IT-hardware-specific product tool. Cross-sector combustion/electricity/mobile and GWP tools do not themselves provide an IT-hardware cradle-to-gate product factor. Sector tools may support a compatible supplier/hybrid process component only when scope, boundary, units, geography, and assumptions fit and are recorded; they are not automatically product factors. Source chapters: [Category 1](https://ghgprotocol.org/sites/default/files/2022-12/Chapter1.pdf), [Category 2](https://ghgprotocol.org/sites/default/files/2022-12/Chapter2.pdf), [Scope 3 Calculation Guidance index](https://ghgprotocol.org/scope-3-calculation-guidance-2), and the [Calculation Tools and Guidance catalog](https://ghgptechassistance.zendesk.com/hc/en-us/categories/27448673565716-Calculation-Tools-and-Guidance).

The four Category 1/2 methods below are ordered by specificity in the guidance, not an accuracy ranking or mandatory method-selection hierarchy. GHG Protocol explicitly cautions that supplier-specific/hybrid data may be less accurate than average data when source reliability or allocation is weak. A project policy may prefer product-specific documentation as its default route, but that is a disclosed policy choice, not a claim of universally superior accuracy. Method selection is informed by significance, goals, availability, and data quality. Record alternatives, rationale, actor, timestamp, screening/significance basis where used, evidence, and policy version. KIE may extract evidence and flag suitability/quality gaps; it must not silently select a method.

## 2. Handover contract

```python
from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field

class CalculationStrict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class ScopeCategory(StrEnum):
    CATEGORY_1 = "scope3_category_1_purchased_goods_services"
    CATEGORY_2 = "scope3_category_2_capital_goods"

class SelectedMetric(CalculationStrict):
    value_id: str
    source_document_sha256: str
    source_value: Decimal
    source_unit: str
    canonical_unit: str  # e.g. kg CO2e / m2, kg CO2e / piece
    indicator_raw: str
    indicator_canonical: str
    boundary_raw: str
    boundary_canonical: str  # standard module set or explicitly reported PCF boundary
    scenario_id: str
    product_id: str
    product_variant_id: str
    citation_ids: tuple[str, ...]
    selection_event_id: str

class HybridComponentInput(CalculationStrict):
    component_id: str
    component_type: str  # allocated_scope1_2 | material | inbound_input_transport | waste | other_process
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
    citation_ids: tuple[str, ...]
    decision_event_id: str

class ActivityInput(CalculationStrict):
    ledger_row_id: str
    quantity_raw: str
    quantity: Decimal
    purchase_unit_raw: str
    purchase_unit_canonical: str
    product_variant_id: str
    document_id: str
    selected_metric: SelectedMetric | None  # absent for spend-based and component-only hybrid records
    scope_category: ScopeCategory
    scope_category_event_id: str
    calculation_method: str  # supplier_specific | hybrid | average_data | spend_based
    calculation_method_event_id: str
    reporting_year: int
    acquisition_date: str | None = None
    method_rationale: str
    method_policy_version: str
    factor_id: str | None
    factor_boundary_status: str  # cradle_to_gate | mapped_cradle_to_gate | composite_cradle_to_gate | incompatible | unknown
    factor_period: str | None = None
    factor_geography: str | None = None
    factor_technology: str | None = None
    factor_source_type: str | None  # supplier_primary | secondary | eeio | other
    factor_assurance_status: str  # assured | unassured | unknown | not_applicable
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

class ValidatedCalculationInput(CalculationStrict):
    handover_id: str
    project_id: str
    activities: tuple[ActivityInput, ...]
    requested_aggregation_id: str
    aggregation_decision_event_id: str
    skill_versions: tuple[str, ...]
    schema_version: str
    validator_version: str
    created_at: datetime

class SpendBasedInput(CalculationStrict):
    baseline_id: str
    ledger_row_id: str
    spend_amount: Decimal
    currency: str
    spend_activity_year: int
    spend_category: str
    spend_factor_id: str
    spend_factor: Decimal
    factor_unit: str
    factor_currency: str
    factor_reference_year: int
    factor_source_citation_ids: tuple[str, ...]
    spend_category_mapping_event_id: str
    currency_rate_id: str | None = None
    currency_rate: Decimal | None = None
    currency_rate_date: str | None = None
    deflator_id: str | None = None
    deflator_value: Decimal | None = None
    deflator_from_year: int | None = None
    deflator_to_year: int | None = None
    method_decision_event_id: str
    reporting_year: int
    factor_geography: str
    factor_boundary_status: str
    inflation_index_id: str | None = None
    inflation_index_source_citation_ids: tuple[str, ...] = ()
    spend_currency_rate_source_citation_ids: tuple[str, ...] = ()
```

Add typed `HybridComponentInput` and `SpendBasedInput` contracts. Enforce method-conditional presence: supplier-specific and average-data require a selected product factor; hybrid requires one or more evidenced component inputs and no overlap; spend-based requires spend input and does not require a product PCF metric. Reject irrelevant/inconsistent method fields. Add typed hybrid component inputs for allocated supplier Scope 1/2 emissions; material inputs and cradle-to-gate factors; inbound input-material transport to the tier-1 supplier; production-waste outputs and treatment factors; and other in-boundary process/fugitive sources. Each component carries its value/quantity, unit, factor, source, allocation basis, quality/uncertainty metadata, and citations. Components must be disjoint: secondary factors fill uncovered emissions only and exclude components already represented by supplier-specific inputs. Reject unresolved overlap. Tier-1 supplier-to-reporting-company transport is Category 4 and excluded.

Pre-calculation validators resolve every event and citation, confirm selected variant and scenario, reject unknown/ambiguous mappings, check selected indicator/boundary and dimension, ensure quantities are finite/nonnegative unless a documented credit convention is explicitly supported, and check allocation totals. A reviewer-provided bridge property is acceptable only with evidence, value/unit, product scope, reviewer, reason, and event reference. No industry default bridge is permitted in MVP.

## 3. Pint unit registry

Canonical base activity dimensions: mass (`kg`, `g`, `metric_ton`), area (`m^2`), volume (`m^3`), count (`piece`), and length (`linear_meter`). Energy (`kWh`) may be retained for equipment activity where the ledger/PCF basis explicitly uses it. Emissions numerator is `kg_CO2e`; reporting unit is `metric_ton_CO2e` (`1 metric_ton = 1000 kg`). Define aliases only in a versioned registry; retain each raw unit string and mapping event. Currency is not a physical unit and is not converted in this calculator.

Dimensional conversions:

| Ledger activity | EPD/PCF denominator | Direct conversion | Bridge required |
|---|---|---|---|
| kg | kg | yes | no |
| metric ton | kg | yes | no |
| g | kg | yes | no |
| m2 | m2 | yes | no |
| m3 | m3 | yes | no |
| piece | piece | yes | no |
| m2 | kg | no | areal mass kg/m2 |
| m3 | kg | no | density kg/m3 |
| piece | kg | no | mass kg/piece |
| linear meter | kg | no | line mass kg/m |
| linear meter | piece | no | cited, product/variant-scoped count-per-length `piece/m` or `piece/linear_meter` |
| any incompatible dimension | any | no | reject; no guessed factor |

The registry must reject offset, affine, or context-dependent conversions for activity/emission factors unless separately specified. Pint verifies dimensionality; Decimal arithmetic performs final multiplication/conversion under a pinned context. If Pint quantity magnitude is used internally, conversion to Decimal must be tested and deterministic.

## 4. Calculation rules

### 4.1 EPD module handling

For one product, indicator, and scenario: if only combined A1–A3 is present and selected, use that value. If separate A1, A2, A3 are selected and all required modules are present, calculate their sum. Never sum combined A1–A3 together with its component modules. If both are reported, compare the displayed component sum to the combined value using a tolerance derived from reported display precision; record the comparison. If the difference exceeds tolerance, raise `ERR_AGGREGATE_CONFLICT` and route to review. If components are rounded and source precision is not available, retain the values as displayed and use the explicitly versioned decimal rounding-interval rule; do not invent hidden precision. Missing components produce `ERR_BOUNDARY_INCOMPLETE` unless the combined value is selected and supported.

Only sum modules when indicator, product/variant, declared unit, scenario, and method context match. No across-module summation outside A1–A3 is implied. Module D stays a separately reported potential benefit/load and is excluded from product/project totals by default; inclusion requires an explicitly configured reporting scenario and logged decision, with separate presentation.

### 4.2 Activity conversion and emissions

For compatible activity `q` and selected factor `EF` expressed per denominator unit:

`converted_activity = q × unit_conversion_factor`  
`line_kgCO2e = converted_activity × EF_kgCO2e_per_denominator_unit`  
`line_tCO2e = line_kgCO2e / 1000`

For mass bridges: `kg = m2 × (kg/m2)` or `kg = m3 × (kg/m3)`; then apply a kg-based factor. A linear-meter activity may convert to piece only through a cited, product/variant-scoped count-per-length property (`piece/m` or `piece/linear_meter`); then apply a per-piece factor. Bridge records must state numerator and denominator units, evidence citations, product scope, and variant scope. Multi-hop conversion uses explicit, ordered bridge records with dimensional checks at every step. No bridge extrapolation between variants without a logged, justified human decision.

### 4.3 Category boundary and annual recognition

Category 1 covers cradle-to-gate emissions of goods/services purchased or acquired in the reporting year, excluding items assigned to another Scope 3 category. Tier-1 supplier-to-reporting-company transport is Category 4 and excluded. The Category 1 activity basis is the quantity purchased/acquired in that reporting year, not an unrelated operational consumption amount. If consumed quantity is used as a proxy, retain its period and stock/inventory reconciliation; flag or block it if it cannot represent in-year purchases. Category 2 covers capital goods under the reporting company's own financial-accounting classification. Construction products/materials and IT hardware are not assigned Cat1 versus Cat2 from product type alone. Preserve the entity's accounting-policy basis and reviewed, event-linked classification; the engine does not give accounting advice. Prevent double counting between Cat1 and Cat2.

For Category 2, recognize full cradle-to-gate production emissions in the year the capital good is acquired. Do not depreciate, amortize, or discount emissions over asset life. Preserve purchase/acquisition date/year and reporting year. An EPD A1–A3 result can be used when product match, declared unit, indicator, applicability, and boundary are suitable; never silently include A4 or other stages. A non-cradle-to-gate PCF is blocked unless evidence supports deterministic extraction of eligible upstream production components. Asset use-phase emissions are outside this capital-goods production calculation.

### 4.4 Calculation methods, PCFs, and aggregation

The calculator supports these Category 1/2 methods; all factors must be cradle-to-gate or explicitly evidenced and mapped to that boundary:

1. **Supplier-specific:** purchased quantity/unit × product-level supplier-specific cradle-to-gate factor. Retain reporting period, geography, technology, assurance status/type, source/method, and primary/secondary data share where reported. Assurance is metadata, not proof of correctness.
2. **Hybrid:** sum disjoint components: allocated supplier Scope 1/2 plus upstream material, input transport to tier-1 supplier, production waste, and other in-boundary emissions based on supplier activity data and appropriate factors. Secondary factors fill uncovered components only; component boundaries and exclusions must demonstrate no overlap. Record allocation method/basis and uncertainty.
3. **Average-data** (Category 2 guidance may call this average-product): physical mass or other relevant product units × industry-average cradle-to-gate factor per same unit. Record temporal, geographic, technological representativeness, completeness, reliability, and source.
4. **Spend-based:** market spend by product type × cradle-to-gate EEIO factor per economic value. Normalize activity year to factor reference year with cited inflation/deflator data; if currencies differ, use a cited dated FX rate. Record factor geography, year, category, currency, and source. Missing normalization evidence blocks calculation.

An EPD/PCF is eligible as supplier-specific input only when its product applicability, boundary, indicator, declared unit, and scenario are evidenced. Do not synthesize missing lifecycle modules from an aggregate PCF. If project aggregation combines incompatible boundaries, indicators, standards, or scenario bases, retain separate subtotals and mark the combined result unavailable unless a versioned compatibility policy and evidence justify combination. Where broad spend screening and targeted product calculations coexist, report method-stratified subtotals; do not imply equivalent precision or silently merge methods.

### Portfolio aggregation and method routing

GHG Protocol permits a company to use a combination of calculation methods for different Scope 3 activities, including different activities within the same category. It gives examples of supplier-specific/hybrid calculations for significant purchases and average-data or spend-based calculations for other goods, and explicitly permits combining material-based and spend-based results across different purchased goods/services. Therefore this product may route each procurement ledger line to one method, calculate a line result, and sum the non-overlapping line results into a Category 1 or Category 2 subtotal. This portfolio is a **mixed-method approach**; it is not itself the GHG Protocol **hybrid method**.

For a given line/activity quantity, count the emissions exactly once. Do not calculate the same purchased units under supplier-specific, average-data, and spend-based methods and add all three. If a line must be split between methods (for example, a supplier-specific documented quantity and an uncovered remainder estimated with average data), store explicit, disjoint quantities/coverage, reconcile their sum to the ledger quantity, and event the split. Extrapolation from representative supplier data must likewise state the sampled coverage, population, and extrapolation rule so it does not overlap with other direct or estimated amounts. The defined hybrid method is reserved for one purchased good/service whose product cradle-to-gate emissions are assembled from allocated supplier-specific emissions/activity plus secondary factors for uncovered lifecycle components; the factor/component boundaries must not overlap.

Sum absolute line emissions (e.g. kg CO2e) only when they describe the same reporting period/category boundary and compatible GHG indicator/GWP basis. Keep scope categories separately reported, then sum them only under the inventory's non-overlapping category assignments. Preserve method-stratified subtotals and all source/factor provenance even when a compatible category total is produced. If the line factors use incompatible boundaries, GWP characterization bases, or indicators and cannot be deterministically harmonized from supported source data, do not produce a single combined total; show separate subtotals and route the incompatibility for review. The entity must use consistent 100-year GWP values across scope inventories and disclose the source of those values.

Method routing is per line or explicitly declared homogeneous stratum. A selection event records selected method, alternatives considered, rationale, significance/screening and data-quality inputs, policy version, and authorized actor. The more specific method is not presumed more accurate. No silent fallback is allowed; missing factor, bridge, source, or suitable boundary blocks or routes to HITL.

### 4.5 Data quality and uncertainty

Assess and retain source/activity data quality and factor representativeness before estimation. Preserve temporal, geographic, technological, completeness, reliability, verification, and primary-versus-secondary attributes when available; missing attributes remain unknown. Proxy factors require a recorded similarity basis and quality review, never an unmarked default. If validated source precision, input ranges, or bridge-property uncertainty bounds exist, propagate them deterministically and report a range with assumptions. Otherwise report the point result with stated source precision and explicit uncertainty status; do not manufacture a probability interval. This external guidance supplements, and must not be attributed to, stakeholder interviews.

## 5. Determinism, precision, and trace

Calculation outputs preserve unrounded Decimal values, displayed values, rounding mode/scale, input digest, handover digest, calculator code/version, unit-registry digest, Decimal context, formula ID, each conversion hop, module comparison, intermediate quantity, emissions factor, and final result. Reports round only at presentation/export according to a versioned policy; no line-level rounding before aggregation. Replay of identical handover/configuration must produce the identical canonical output bytes and hash.

## 6. Exception codes

`ERR_UNIT_MISMATCH`, `ERR_MISSING_DENSITY_BRIDGE`, `ERR_MISSING_AREAL_MASS_BRIDGE`, `ERR_MISSING_PIECE_MASS_BRIDGE`, `ERR_BOUNDARY_INCOMPLETE`, `ERR_AGGREGATE_CONFLICT`, `ERR_AMBIGUOUS_SCENARIO`, `ERR_INDICATOR_MISMATCH`, `ERR_PRODUCT_VARIANT_MISMATCH`, `ERR_ALLOCATION_INCOMPLETE`, `ERR_COMPONENT_OVERLAP`, `ERR_FACTOR_QUALITY_INCOMPLETE`, `ERR_SPEND_NORMALIZATION_MISSING`, `ERR_CATEGORY_CLASSIFICATION_UNRESOLVED`, `ERR_UNDOCUMENTED_DECISION`, `ERR_UNSUPPORTED_PCF_MAPPING`, `ERR_INVALID_QUANTITY`, `ERR_NONCOMPARABLE_AGGREGATION`. Each includes affected row/value IDs, evidence, remediation, and whether calculation is blocked.

## 7. Acceptance criteria

No arithmetic executes before handover validation. Unit mismatch and missing bridge block the record. Every formula input and decision resolves to an immutable event/evidence reference. Aggregate/component conflicts are measured and handled by explicit precision tolerance. Replaying the same handover is byte-stable. Construction and equipment subtotals remain available even where a combined project total is not valid.
