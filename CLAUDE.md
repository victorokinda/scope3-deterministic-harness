# Coding Agent Constitution — Scope 3 Deterministic Divide

## Required workflow

1. Read specs/README.md, applicable SPEC files, the phase prompt, and relevant code/tests before editing.
2. Implement only the current phase. Preserve unrelated work. If a contract change is needed, follow specs/README.md's change protocol and update traceability, schemas, prompts, tests, and migration notes as applicable.
3. Write focused tests before implementation. Run the phase's exact gates and report actual command output. Do not claim tests, coverage, determinism, or performance that were not measured.
4. Keep all synthetic data labeled synthetic. Never create or describe fabricated EPD/PCF records as real benchmark evidence.

## Non-negotiable architecture

- src/calculator/ is a deterministic, offline boundary. It must not import LLM/provider libraries or perform network access. tests/arch/test_deterministic_divide.py enforces direct-source boundaries.
- LLM/KIE/climate skills extract, normalize, classify, and abstain. They never add lifecycle modules, convert units, scale activity, multiply activity by factors, or calculate/round emissions.
- Only validated, explicitly selected handovers enter calculator functions. Use Decimal for stored and calculated numeric values; dimensional libraries may validate units but never replace the documented arithmetic trace.
- Missing/ambiguous evidence is explicit and routes to review or a typed failure. Never default a factor, unit, boundary, bridge, scenario, product, method, category, allocation, or GWP basis.
- Every material selection, category/method decision, mapping, allocation, line split, calculation inclusion, override, and aggregation is documented and event-linked. No hidden choices or silent fallback.
- Preserve original source evidence and immutable prior results. Corrections create new versions and append-only events.
- Distinguish external standards/guidance from stakeholder findings. Do not overstate the seven-informant qualitative dossier as population consensus, performance evidence, or supplier/assurance validation.

## Calculation policy

Treat supplier-specific, average-data, and spend-based as line-level methods, selected under an explicit documented policy. Distinct non-overlapping line results can be summed within a compatible Category 1 or Category 2 total. “Hybrid method” means supplier-specific and secondary components combined within a single product calculation; do not use it as a synonym for a portfolio that mixes methods across lines. Preserve method-stratified subtotals. Category 1 uses reporting-year purchased/acquired activity; Category 2 follows the entity's accounting policy and recognizes full cradle-to-gate emissions in acquisition year without depreciation.

## Security and data handling

Never commit .env, credentials, private procurement ledgers, unapproved raw EPD/PCF corpora, parsed sensitive documents, or reviewer-identifiable data. Keep only reviewed, rights-cleared and appropriately minimized fixtures. Do not access external services in tests unless a task explicitly requires an opt-in integration test.

## Completion report

Summarize changed files, rationale, tests/lint/type checks actually run, known limitations, and lineage or contract updates. Call out incomplete phase dependencies rather than adding placeholder pass, TODO, or always-success code.
