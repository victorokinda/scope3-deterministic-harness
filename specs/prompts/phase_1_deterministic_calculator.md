# Phase 1 Coding Agent Prompt — Deterministic Calculator

```markdown
# Phase 1: Deterministic Calculation & Unit Reconciliation Engine

## @Context / Contract References
Read `specs/SPEC_00_Vision_Goals_and_Architecture.md`, `SPEC_02_KIE_and_Climate_Reasoning.md`, `SPEC_03_Deterministic_Calculator_and_Scripts.md`, `SPEC_04_HITL_User_Interface_and_Audit_Lineage.md`, and `RESEARCH_REQUIREMENTS_TRACEABILITY.md`. Inspect Phase 0 contracts/fixtures, current calculator code, pyproject settings, and tests. Build deterministic calculation before any LLM integration.

## Task & Implementation Instructions
Implement `src/calculator/units.py`, `bridges.py`, `modules.py`, `engine.py`, and `results.py`.

1. Define a versioned Pint registry with mass, area, volume, count, length, kWh, kg_CO2e, and metric_ton_CO2e. Keep aliases in one explicit mapping and preserve the original unit string and mapping event. Reject incompatible dimensions, affine units, unknown aliases, and implicit assumptions.
2. Implement `resolve_bridge(activity_value: Decimal, source_unit: str, target_unit: str, properties: Sequence[ConversionProperty]) -> ConversionTrace`. Support only cited and product/variant-scoped kg/m2, kg/m3, kg/piece, kg/m, and piece/m or piece/linear_meter bridges. A count-per-length bridge must declare `piece` as numerator and `linear_meter` as denominator. Return a typed missing-bridge/unit exception instead of guessing.
3. Implement `aggregate_a1_a3(values: Sequence[LifecycleModuleValue], precision_policy: PrecisionPolicy) -> ModuleAggregation`. Select either combined A1–A3 or A1/A2/A3; never double count. If both exist, compare using a versioned tolerance derived from displayed precision; return an exception/review state when difference exceeds tolerance. Missing components block unless the explicit combined value is selected. Keep indicator/product/unit/scenario/method alignment checks.
4. Implement the GHG Protocol Category 1/2 methods as separate, line-level formulas. The overall portfolio may mix methods across procurement ledger activities and sum each non-overlapping line result; call this a mixed-method approach, not the defined hybrid method. For each line use supplier-specific product documentation with in-year purchased/acquired quantity where suitable; use average-data with physical quantity when supplier-specific factors are unavailable/unsuitable; use spend-based when physical/product-factor methods are infeasible, with the method choice and rationale evented. Do not assume product-specific data is universally more accurate. Use the defined hybrid method only to combine supplier-specific activity/emissions and secondary factors for uncovered components of one product’s cradle-to-gate emissions. Then implement: supplier-specific physical quantity × supplier product cradle-to-gate EF; average-data physical quantity × average cradle-to-gate EF; hybrid sum of explicitly disjoint allocated supplier Scope 1/2, upstream input materials, inbound material transport to tier-1, production waste, other process components, and secondary factors only for uncovered sources; spend-based market spend by product type × cradle-to-gate EEIO EF. Spend normalization requires explicit cited factor-year deflator and dated FX rate when needed.
5. Implement `calculate_line(input: ActivityInput, registry: UnitRegistry, policy: CalculationPolicy) -> CalculationResult` and `calculate_project(inputs: ValidatedCalculationInput, policy: CalculationPolicy) -> ProjectResult`. Validate before arithmetic, use Decimal with pinned context, preserve unrounded results and presentation metadata. Category 1/2 classification follows a recorded entity accounting-policy decision. Cat2 is recognized in acquisition year without depreciation/amortization/discounting. Exclude tier-1 supplier-to-reporter transport (Cat4), reject Cat1/Cat2 duplication, and block unsuitable/non-cradle-to-gate factors.
6. Return structured formula traces: exact operands, unit conversion path, factor citation, bridges, method, rounding policy, event IDs, calculator and registry versions. Ensure exceptions identify affected row/value and remediation. Provide `scope3-harness calc fixture <fixture-id>` for deterministic offline smoke runs.
7. Add unit, integration, and Hypothesis property tests for dimensionality, round trips, conversion scale, bridge scope, missing data, rounding tolerance, module conflicts, each of the four method formulas, hybrid non-overlap, acquisition-year and no-depreciation rules, category double counting, spend normalization, cross-method line aggregation, disjoint partial coverage, reporting-year quantity alignment, and stable serialization.

## Strict Guardrails & Anti-Patterns
- No LLM imports or calls in `src/calculator/`; all math is deterministic code.
- Never swallow errors or add emission-factor, bridge, unit, scope, boundary, method, accounting, FX, or inflation defaults. Never treat spend-based calculation as a comparator-only feature or silent fallback.
- Never double count combined and disaggregated A1–A3; never round intermediates.
- Never use binary float for stored input/result math. Pint may validate dimensions, but Decimal governs arithmetic.
- Never stub core business logic with `pass`, `TODO`, or placeholder results. No test may encode invented emissions factors as real data; use synthetic labeled values.

## Test-First / Verification Loop
Create tests before implementation. Run `pytest tests/unit/test_units.py tests/unit/test_bridges.py tests/unit/test_modules.py tests/unit/test_engine.py tests/property/test_calculator_properties.py -q --cov=src/calculator --cov-branch --cov-report=term-missing`; require 100% line and branch coverage for `src/calculator/`; execute the same validated fixture 100 times and assert canonical result/hash equality and zero drift; run `ruff check src tests`, `mypy src`, and `scope3-harness calc fixture clean-a1-a3`. Fix failures and rerun every gate.

## Phase Completion Summary
Report module coverage, drift/replay result, tested dimensions/bridge types, exception codes exercised, CLI output, and any unsupported conversion policy. Confirm no live model code was introduced.
```
