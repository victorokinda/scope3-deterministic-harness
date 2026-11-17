# Phase 5 Coding Agent Prompt — Pipeline, Lineage, and CLI

```markdown
# Phase 5: End-to-End Orchestration, Audit Lineage & CLI

## @Context / Contract References
Read SPEC_00–SPEC_04 in `specs/`, `specs/RESEARCH_REQUIREMENTS_TRACEABILITY.md`, and inspect Phases 0–4 source, tests, public APIs, CLI, event schemas, and JSON-LD context. Preserve existing behavior and interfaces unless a versioned migration is added.

## Task & Implementation Instructions
Implement `src/pipeline/state.py`, `graph.py`, `runner.py`; `src/lineage/events.py`, `manifest.py`, `canonicalize.py`, `verify.py`; and integrate `src/cli.py`.

1. Define explicit state transitions for ingest → parse → extract → validate/judge → calculation or HITL → recalculation/replay. Block calculation for unresolved/blocked states. State handlers must return typed results and record failures as events.
2. Implement an offline-first runner `run_case(input: RunInput, services: PipelineServices) -> RunResult`; dependency-inject parser, model, judge, calculator, and storage so tests use deterministic fakes.
3. Append events for every material decision: source/hash, parser, skill/profile/model, extracted mapping, selected variant/scenario/indicator/boundary/category/method and rationale, acquisition/reporting-year basis, factor quality, allocation/component boundaries, spend normalization, any method split/extrapolation coverage, category roll-up membership, inclusion, bridge, human override, aggregation, calculation, and export. Event includes actor/type/time, prior/new hashes, rationale/reason, citations, versions, and affected outputs. Never mutate historical extraction or result records.
4. Export JSON-LD 1.1 using a versioned bundled context and canonicalization algorithm. Include source hashes, coordinates, raw outputs, inference settings actually available, retries/judge records, overrides, handover digest, calculator/unit registry versions, Decimal trace, and result. Hash with the manifest hash field omitted; verifier recomputes hash, schema/context, links, and event chain.
5. Implement `scope3-harness run --offline --case <id>`, `verify <manifest>`, `replay <run-id>`, and safe exit codes. Replay deterministic calculations from stored handover even if model/provider is unavailable; report unavailable source/runtime dependencies without substituting current versions.
6. Log operational diagnostics without leaking secrets, full sensitive ledger contents, or credentials. Persist structured exceptions, don't merely write stack traces.

## Strict Guardrails & Anti-Patterns
- Never allow any LLM path to perform calculation or unit conversion.
- Never swallow failures, accept tampered manifests, overwrite history, or invent missing evidence/configuration.
- Never create a manifest that implies model seed/provider determinism not actually available.
- Never let blocked/review states reach calculation without a recorded reviewer resolution and revalidation.
- Never stub lineage, replay, CLI, or workflow with `pass`, `TODO`, or constant success.

## Test-First / Verification Loop
Test full offline flows for clean calculation, missing evidence, ambiguous HITL, review correction/new calculation version, manifest tamper, missing runtime dependency, and deterministic replay. Run `pytest tests/unit/test_events.py tests/unit/test_manifest.py tests/integration/test_pipeline_run.py tests/integration/test_replay.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness run --offline --case clean-a1-a3 --run-id smoke-clean --output tests/fixtures/manifests/clean-a1-a3.json`; `scope3-harness verify tests/fixtures/manifests/clean-a1-a3.json`; `scope3-harness replay smoke-clean`. Assert identical handover replay hash, and nonzero exit for tamper/blocked calculate. Fix and rerun all gates.

## Phase Completion Summary
Report state graph, event types, manifest/context/canonicalization versions, hash/replay evidence, CLI results, and any external dependency that could not be replayed.
```
