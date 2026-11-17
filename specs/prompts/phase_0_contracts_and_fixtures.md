# Phase 0 Coding Agent Prompt — Foundation and Contracts

Copy the prompt inside the fence into the coding agent while it is opened at the repository root.

```markdown
# Phase 0: Foundation, Core Pydantic Contracts & Golden Fixtures

## @Context / Contract References
Before editing, inspect the repository tree and read `specs/SPEC_00_Vision_Goals_and_Architecture.md` through `SPEC_05_Evaluation_Ablation_and_Testing.md`, `specs/SDD_METHODOLOGY.md`, and `specs/RESEARCH_REQUIREMENTS_TRACEABILITY.md`. Inspect existing `pyproject.toml`, `src/`, `tests/`, and configurations. Preserve unrelated work. Create the package structure if absent. This phase implements schemas/settings/exceptions only; do not implement parsing, calculation algorithms, or LLM calls yet.

## Task & Implementation Instructions
1. Set up Python 3.11+, Pydantic v2, pydantic-settings, pytest, pytest-cov, Hypothesis, Ruff, mypy, Typer, and JSON Schema generation. Pin compatible version ranges in project metadata and configure deterministic test discovery and strict typing.
2. Implement strict frozen Pydantic v2 contracts under `src/models/` for: common IDs/hash/citations/uncertainty; document registry, parse artifact, PageSpanBox, procurement row; EPD/PCF, declared units, conversion properties, lifecycle values, product variants/matches and extraction profile; calculation handover, four method types and hybrid components, category/reporting/acquisition year, factor-quality and spend-normalization inputs, result/trace/error; immutable decision event and manifest. Use Decimal fields for source quantities and CO2e. Keep raw and normalized values distinct. All model configs forbid extra fields. Add cross-field validators for hash form, numeric finiteness, source citation references, coordinate bounds, selected-variant resolution, method/event IDs, and valid status transitions.
3. Define enums from the contracts, including document category, canonical units, GWP indicators, lifecycle modules, epistemic status, scope category, triage state, and typed exception codes. Unknown values must use explicit `unknown`/`unmapped` states and cannot pass a calculation gate.
4. Implement `src/config.py` with explicit environment variable names, validated settings, and secret redaction. Implement `src/exceptions.py` with stable code, message, affected IDs, retryability, and remediation metadata; never discard an underlying cause.
5. Generate deterministic JSON Schemas in `specs/contracts/` from Pydantic models, embed schema version/identifier, and add a command that regenerates and checks for drift. Implement `scope3-harness --version` and `scope3-harness contracts validate` with Typer and useful nonzero exit codes.
6. Create five synthetic JSON fixture manifests: clean combined cradle-to-gate; disaggregated A1/A2/A3; density/grammage bridge; malformed/ambiguous source requiring HITL; and multi-product or PCF scenario ambiguity. Label each `synthetic=true`, include explicit expected output/exception, source citation stubs clearly identified as synthetic, and never represent them as real EPD evidence. The dossier contains no verified real EPD/PCF gold set. Do not download, invent, or label synthetic values as real. Document the exact provenance/adjudication requirements before real fixtures can be added.
7. Add tests for valid/invalid model construction, forbidden fields, schema determinism, settings redaction, exception serialization, and CLI behavior. Use only offline fixtures.

Required public signatures include `build_json_schemas(output_dir: Path) -> list[Path]`, `validate_contract_bundle(schema_dir: Path) -> ContractValidationReport`, and `load_settings() -> Settings`. Adapt names only to match existing code and update tests.

## Strict Guardrails & Anti-Patterns
- Never allow any LLM module to execute arithmetic or unit conversion.
- Never swallow exceptions silently or invent default emission factors, units, boundaries, bridge values, or product selections.
- Never stub core behavior with `pass`, `TODO`, placeholder outputs, or broad `except Exception` that continues processing.
- Do not call external models or networks. Do not claim synthetic fixtures are “real golden” examples.
- Preserve raw source values and evidence independently of normalized values. Do not serialize API secrets into settings dumps, fixtures, logs, or manifests.
- The dossier's 37 requirements and seven modules are the stakeholder baseline; keep source lineage/status in the documentation rather than converting qualitative themes into fabricated data fields.

## Test-First / Verification Loop
Write tests first for the contract edge cases, implement, then run: `pytest tests/unit/test_models.py tests/unit/test_config.py tests/unit/test_cli.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness --version`; `scope3-harness contracts validate`. Fix failures autonomously and rerun all gates. Do not mark completion if a command is unavailable; configure it or report the concrete blocker. Do not weaken specs to pass tests.

## Phase Completion Summary
Before stopping, report files created/changed, schema versions/digests, fixture IDs and synthetic status, exact gate command results, unresolved real-corpus limitation, and any deviation from the contract. State explicitly that calculation, ingestion, and LLM execution are not yet implemented in this phase.
```
