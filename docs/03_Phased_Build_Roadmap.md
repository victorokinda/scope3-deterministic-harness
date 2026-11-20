# Scope 3 Deterministic Divide — Phased Build Plan

**Plan version:** 1.0  
**Basis:** `specs/SPEC_00_Vision_Goals_and_Architecture.md` through `SPEC_05_Evaluation_Ablation_and_Testing.md`, plus `RESEARCH_REQUIREMENTS_TRACEABILITY.md`.  
**Implementation root:** repository root; Python 3.11+; package root `src/`; tests under `tests/`.

> **Build overlay:** Phases 0–6 describe the v0.1 baseline. The evaluation expansion is planned as the four ordered 0.2 phases in [`08_0.2_Evaluation_Build_Playbook.md`](08_0.2_Evaluation_Build_Playbook.md); do not reinterpret the original Phase 6 scope as satisfying the 0.2 UI, model-tier, CLI iteration, or capstone artifact requirements.

## Delivery rules

1. Complete phases in order. A later phase cannot weaken an earlier contract or replace an exception with a silent fallback.
2. Every phase ends with the named `pytest`, lint/type, and CLI smoke gates. Fix failures before marking that phase complete.
3. Test offline by default. Live model calls, external services, or network-dependent tests are opt-in and cannot be required for deterministic CI.
4. Use synthetic, explicitly labeled fixtures until a reviewer-approved real corpus is available. The Step 4 dossier explicitly reports that no EPD gold dataset or extraction benchmark was used; do not create fictitious “real golden” data, claims, or scores.
5. Store source precision and raw text. Do not round calculation intermediates. Implement all four GHG Protocol Cat1/2 methods per procurement line. Different lines may use different methods and their non-overlapping results may be summed within a category; call this mixed-method accounting, not the specific hybrid method. Keep method strata and construction/IT subtotals; require compatible category boundaries/GWP basis and documented line coverage.
6. An agent must inspect existing repository files before editing. If a listed file already exists, modify it without deleting unrelated work. If the repository lacks `src/`, establish the package structure in Phase 0.
7. Do not introduce `TODO`, `pass`, placeholder results, invented emission factors, or swallowed exceptions in production code. Explicit unsupported states and typed errors are required.

## Phase 0 — Foundation, core contracts, and golden fixtures

### 1. Phase Overview & Architectural Objective

Create the Python package, strict Pydantic v2 contracts, configuration, exception hierarchy, JSON Schemas, fixture conventions, and offline contract CLI. This phase establishes stable boundaries before arithmetic or parsing is implemented. Governed by SPEC_00, SPEC_01, SPEC_02, SPEC_03, SPEC_04, SPEC_05, and the SDD methodology.

### 2. File & Module Manifest

**Read:** all six `specs/SPEC_*.md`; `specs/SDD_METHODOLOGY.md`; `specs/RESEARCH_REQUIREMENTS_TRACEABILITY.md`; `pyproject.toml`, `src/`, `tests/`, and existing config if present.

**Create/modify:**

| Path | Responsibility |
|---|---|
| `pyproject.toml` | Python package, dependencies, CLI entry point, pytest/ruff/mypy settings. |
| `src/__init__.py` | Source package marker if needed. |
| `src/models/__init__.py` | Public model exports. |
| `src/models/common.py` | Strict base models, IDs/hashes, citation/evidence, uncertainty and event references. |
| `src/models/ingestion.py` | Document registry, parse, coordinate, ledger row contracts. |
| `src/models/extraction.py` | EPD/PCF, declared unit, conversion property, lifecycle values, product match and confidence models. |
| `src/models/calculation.py` | Validated handover, supplier-specific/hybrid/average-data/spend inputs, category/year and factor-quality metadata, result/trace/exception contracts. |
| `src/models/lineage.py` | Append-only event and manifest models. |
| `src/config.py` | `pydantic-settings` settings with explicit env names and no secret serialization. |
| `src/exceptions.py` | Typed domain, validation, ingestion, calculation, and review exceptions. |
| `src/cli.py` | `scope3-harness --version` and `contracts validate` smoke commands. |
| `specs/contracts/document_registry.schema.json` | Generated document registry JSON Schema. |
| `specs/contracts/parse_artifact.schema.json` | Generated parse artifact/evidence JSON Schema. |
| `specs/contracts/procurement_ledger_row.schema.json` | Generated ledger row JSON Schema. |
| `specs/contracts/epd_extraction_result.schema.json` | Generated extraction result JSON Schema. |
| `specs/contracts/validated_calculation_input.schema.json` | Generated deterministic handover JSON Schema. |
| `specs/contracts/calculation_result.schema.json` | Generated result/trace JSON Schema. |
| `specs/contracts/decision_event.schema.json` | Generated immutable event JSON Schema. |
| `specs/contracts/jsonld_manifest.schema.json` | Generated manifest JSON Schema. |
| `tests/fixtures/synthetic/clean_a1_a3.json` | Synthetic combined cradle-to-gate case. |
| `tests/fixtures/synthetic/disaggregated_a1_a3.json` | Synthetic A1/A2/A3 component case. |
| `tests/fixtures/synthetic/density_bridge.json` | Synthetic source-backed mass/area or mass/volume bridge. |
| `tests/fixtures/synthetic/ambiguous_malformed.json` | Synthetic invalid/uncertain source requiring HITL. |
| `tests/fixtures/synthetic/multi_product_scenario_ambiguity.json` | Synthetic variant/scenario abstention case. |
| `tests/unit/test_models.py` | Required/forbidden field, cross-reference, Decimal, enum and coordinate validation. |
| `tests/unit/test_config.py` | Settings parsing and secret redaction behavior. |
| `tests/unit/test_cli.py` | Offline CLI smoke tests. |
| `tests/fixtures/README.md` | Distinguish synthetic fixtures from future reviewed real fixtures and define provenance requirements. |

These five cases are explicitly synthetic. Add real fixtures only after project review and authorization, with provenance, access/rights status, and retention recorded; keep real source bytes out of Git unless separately approved. No real EPD/PCF gold set is present in the dossier.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_models.py tests/unit/test_config.py tests/unit/test_cli.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness --version`; `scope3-harness contracts validate`.

Gate: all commands pass; every normative model uses `extra="forbid"`; invalid hashes, non-finite values, invalid boxes, unresolved citations, and ambiguous enum mappings fail explicitly; generated schemas are deterministic and checked into `specs/contracts/`; exactly five synthetic fixture manifests exist and are labeled synthetic; absence of real fixtures is recorded as a benchmark limitation, never filled with fabricated “real” examples.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 0 prompt](../specs/prompts/phase_0_contracts_and_fixtures.md).

## Phase 1 — Deterministic calculation and unit reconciliation

### 1. Phase Overview & Architectural Objective

Implement and prove all calculation logic before connecting any model. This creates the hard deterministic divide: typed validated inputs only enter Decimal/Pint calculations. Governed primarily by SPEC_03, with handover/evidence rules from SPEC_01, SPEC_02, and SPEC_04.

### 2. File & Module Manifest

**Read:** SPEC_00, SPEC_02, SPEC_03, SPEC_04; Phase 0 models, exceptions, schemas, and synthetic fixtures.

**Create/modify:** `src/calculator/__init__.py` (public API); `src/calculator/units.py` (versioned Pint registry); `src/calculator/bridges.py` (physical bridges); `src/calculator/modules.py` (lifecycle aggregation); `src/calculator/engine.py` (Cat 1/2 supplier-specific, hybrid, average-data, and spend-based methods); `src/calculator/results.py` (Decimal trace/results); `tests/unit/test_units.py`; `tests/unit/test_bridges.py`; `tests/unit/test_modules.py`; `tests/unit/test_engine.py`; `tests/property/test_calculator_properties.py`; and `src/cli.py` calc fixture command.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_units.py tests/unit/test_bridges.py tests/unit/test_modules.py tests/unit/test_engine.py tests/property/test_calculator_properties.py -q --cov=src/calculator --cov-branch --cov-report=term-missing`; `ruff check src tests`; `mypy src`; `scope3-harness calc fixture clean-a1-a3`.

Gate: 100% line and branch coverage for `src/calculator/` (the module is small and safety critical); 100 repeated executions of identical validated input have identical canonical result/hash and 0 drift; dimensionally invalid inputs and missing bridges fail; combined plus component values are never double-counted; A1–A3 conflicts outside displayed-precision tolerance route to review; all four method formulas are distinct and traceable; mixed-method category roll-up is correct for disjoint lines; same-quantity double counting, hybrid component overlap, incompatible GWP/boundary, Cat1/Cat2 double counting, wrong Cat2 year treatment, and missing spend normalization block; CLI trace exposes formula and event references. No live LLM client is imported by calculator modules.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 1 prompt](../specs/prompts/phase_1_deterministic_calculator.md).

## Phase 2 — Document ingestion, fingerprinting, parsing, and ledger

### 1. Phase Overview & Architectural Objective

Implement idempotent source registration, SHA-256 fingerprints, structured layout/table extraction, coordinate provenance, safe OCR/layout fallback, and row-addressable ledger validation. Governed by SPEC_01 and cross-referenced to SPEC_02/SPEC_04.

### 2. File & Module Manifest

**Read:** SPEC_00, SPEC_01, SPEC_02, SPEC_04; Phase 0 source/evidence models and Phase 1 exceptions.

**Create/modify:** `src/ingestion/__init__.py`; `src/ingestion/fingerprint.py`; `src/ingestion/registry.py`; `src/ingestion/parsers.py`; `src/ingestion/coordinates.py`; `src/ingestion/tables.py`; `src/ingestion/sections.py`; `src/ingestion/ledger.py`; `src/ingestion/cache.py`; `src/cli.py` ingest/inspect commands; `tests/unit/test_fingerprint.py`; `tests/unit/test_coordinates.py`; `tests/unit/test_ledger.py`; `tests/integration/test_ingestion.py`; `tests/fixtures/synthetic/clean_epd.pdf`; `tests/fixtures/synthetic/scanned_epd.pdf`; `tests/fixtures/synthetic/ledger.csv`; `tests/fixtures/synthetic/report.html`; `tests/fixtures/synthetic/report.xlsx`.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_fingerprint.py tests/unit/test_coordinates.py tests/unit/test_ledger.py tests/integration/test_ingestion.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness ingest document tests/fixtures/synthetic/clean_epd.pdf`; `scope3-harness ingest ledger tests/fixtures/synthetic/ledger.csv`.

Gate: stable hashes/idempotency; parser version/config change creates a new parse artifact; PDF boxes validate in unrotated point coordinates and retain transformations; multi-page tables stitch only on explicit structural checks; low-quality OCR creates warnings and blocks unsupported values; ledger parse errors identify file/row; no macros/scripts run; offline tests use checked-in fixtures and do not depend on external URLs.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 2 prompt](../specs/prompts/phase_2_document_ingestion.md).

## Phase 3 — Schema-constrained KIE and climate reasoning

### 1. Phase Overview & Architectural Objective

Add extraction over parsed evidence, with shared climate core and versioned construction/IT equipment skills. Preserve reported PCF semantics, citations, epistemic status, and uncertainty. Governed by SPEC_02 and evidence contracts in SPEC_01; model metadata and audit requirements in SPEC_04.

### 2. File & Module Manifest

**Read:** SPEC_00, SPEC_01, SPEC_02, SPEC_04; requirement traceability; Phase 0 extraction models and Phase 2 parsed document structures.

**Create/modify:** `src/extraction/__init__.py`; `src/extraction/client.py`; `src/extraction/prompts.py`; `src/extraction/profiles.py`; `src/extraction/skills.py`; `src/extraction/parsers.py`; `src/extraction/grounding.py`; `src/skills/climate_core.yaml`; `src/skills/construction_epd.yaml`; `src/skills/it_equipment_pcf.yaml`; `src/cli.py` offline extract command; `tests/unit/test_skill_selection.py`; `tests/unit/test_grounding.py`; `tests/integration/test_extraction_contract.py`; reviewed fixtures only if labels/citations are adjudicated.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_skill_selection.py tests/unit/test_grounding.py tests/integration/test_extraction_contract.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness extract fixture clean-a1-a3 --offline`.

Gate: raw strings coexist with canonical values; all accepted fields resolve to source citations; no LLM arithmetic/unit conversion; T=0 and fixed seed are requested only when the provider supports them and actual settings are recorded (unavailable seed remains null); no live API needed in CI; ambiguous product/indicator/boundary/scenario abstains; category skill and prompt hashes appear in result; no real-world accuracy is claimed from synthetic fixtures.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 3 prompt](../specs/prompts/phase_3_kie_extraction.md).

## Phase 4 — Hierarchical judge, bounded repair, and triage

### 1. Phase Overview & Architectural Objective

Implement deterministic prechecks, structured multi-criteria judge outcomes, bounded repair, reproducible rubric scoring, and 0.90 routing. Governed by SPEC_02 and SPEC_04; measured by SPEC_05.

### 2. File & Module Manifest

**Read:** SPEC_00, SPEC_02, SPEC_04, SPEC_05; Phase 0 exception/models; Phase 3 output.

**Create/modify:** `src/verification/__init__.py`; `src/verification/validators.py`; `src/verification/rubric.py`; `src/verification/judge.py`; `src/verification/retry.py`; `src/triage/router.py`; `src/cli.py` validate-case command; `tests/unit/test_validators.py`; `tests/unit/test_rubric.py`; `tests/unit/test_retry.py`; `tests/unit/test_triage.py`; `tests/integration/test_verification_flow.py`.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_validators.py tests/unit/test_rubric.py tests/unit/test_retry.py tests/unit/test_triage.py tests/integration/test_verification_flow.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness validate-case tests/fixtures/synthetic/ambiguous_epd.json`.

Gate: criteria include source integrity, schema/metadata, claim support, boundary/unit grounding, numeric fidelity, coverage, variation, and distinction; score calculation is deterministic with versioned rubric; >=0.90 passes only if hard gates pass and no ambiguity remains; <0.90 or any hard flag routes; at most three total attempts; irreducible ambiguity is not retried to force a choice; all critiques/attempts/events persist.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 4 prompt](../specs/prompts/phase_4_hierarchical_judge.md).

## Phase 5 — Orchestration, JSON-LD lineage, and CLI

### 1. Phase Overview & Architectural Objective

Connect the validated runtime stages in a replayable state machine, append-only event trail, manifest verifier, and usable CLI. Governed by SPEC_00, SPEC_04, and phase contracts SPEC_01–SPEC_03.

### 2. File & Module Manifest

**Read:** SPEC_00–SPEC_04; all preceding modules and CLI commands.

**Create/modify:** `src/pipeline/__init__.py`; `src/pipeline/state.py`; `src/pipeline/graph.py`; `src/pipeline/runner.py`; `src/lineage/__init__.py`; `src/lineage/events.py`; `src/lineage/manifest.py`; `src/lineage/canonicalize.py`; `src/lineage/verify.py`; `src/cli.py` run/verify/replay commands; `tests/unit/test_events.py`; `tests/unit/test_manifest.py`; `tests/integration/test_pipeline_run.py`; `tests/integration/test_replay.py`; `tests/fixtures/manifests/clean-a1-a3.json`.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_events.py tests/unit/test_manifest.py tests/integration/test_pipeline_run.py tests/integration/test_replay.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness run --offline --case clean-a1-a3 --run-id smoke-clean --output tests/fixtures/manifests/clean-a1-a3.json`; `scope3-harness verify tests/fixtures/manifests/clean-a1-a3.json`; `scope3-harness replay smoke-clean`.

Gate: synthetic offline run from input through result; JSON-LD manifest schema/context and hash validate; mutation is detected; historical AI extraction and prior calculations remain unchanged after review; identical handover replay matches result bytes/hash; review/blocked cases cannot calculate; every selected field, quantity, scenario, method, bridge, inclusion, and override has a linked event. CLI returns nonzero status on invalid manifests or blocked commands.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 5 prompt](../specs/prompts/phase_5_pipeline_and_lineage.md).

## Phase 6 — HITL workbench and four-tier ablation runner

### 1. Phase Overview & Architectural Objective

Deliver the reviewer/auditor workbench and benchmark harness as the dossier's cross-cutting seventh module. Implement Configs A–D, matched manual timing, category-separated metrics, and reproducible evaluation artifacts. Governed by SPEC_04/SPEC_05 and all runtime specs.

### 2. File & Module Manifest

**Read:** SPEC_00–SPEC_05; all phase outputs, especially event, citation, triage, and replay interfaces.

**Create/modify:** `src/ui/__init__.py`; `src/ui/app.py`; `src/ui/components.py`; `src/ui/viewer.py`; `src/ui/queue.py`; `src/evaluation/__init__.py`; `src/evaluation/dataset.py`; `src/evaluation/configs.py`; `src/evaluation/model_matrix.yaml` (required pinned model/runtime matrix; live runs fail closed if unconfigured); `src/evaluation/metrics.py`; `src/evaluation/runner.py`; `src/evaluation/report.py`; `src/cli.py` evaluate/ui-smoke commands; `tests/unit/test_metrics.py`; `tests/unit/test_ablation_configs.py`; `tests/integration/test_ui_workflow.py`; `tests/integration/test_evaluation_run.py`; `tests/fixtures/evaluation/` only adjudicated fixtures.

### 3. Acceptance Criteria & Deterministic Verification Gate

Commands: `pytest tests/unit/test_metrics.py tests/unit/test_ablation_configs.py tests/integration/test_ui_workflow.py tests/integration/test_evaluation_run.py -q`; `ruff check src tests`; `mypy src`; run `scope3-harness evaluate --config A --offline --split synthetic`, then the same command with `B`, `C`, and `D`; `scope3-harness ui-smoke` using Streamlit AppTest or equivalent in-process headless smoke. Manual launch command: `streamlit run src/ui/app.py --server.headless true`.

Gate: each ablation uses same cases and pinned/request-recorded runtime metadata; Config A is explicitly research-only; D referral and review labor are separate; metrics produce category/field breakdowns and no benchmark claims beyond data; absent 30–50 reviewed corpus is reported as a release limitation; UI shows citation crop, raw/proposed values, uncertainty, calculation impact, immutable history; overrides require reason/rationale/evidence and create a new calculation version.

### 4. Ready-to-Paste Coding Agent Prompt

Use [Phase 6 prompt](../specs/prompts/phase_6_hitl_ui_and_ablation.md).

## Cross-phase Definition of Done

- Each of the 37 dossier requirement IDs has an implementation location, tests/fixture evidence, or an explicit out-of-scope/configuration rationale recorded against `RESEARCH_REQUIREMENTS_TRACEABILITY.md`.
- The 7 canonical modules map to runtime stages 1–6 plus cross-cutting evaluation.
- Synthetic fixtures are labeled; real benchmark data has source rights, source hashes, adjudicated labels, field citations, and split isolation.
- Deterministic outputs replay; every human/system decision is evented; no silent selection or calculation fallback exists.
- CI gates run offline and include pytest, ruff, mypy, and CLI smoke for each merged phase.
- Reports distinguish project engineering controls from stakeholder testimony and external standards, and describe the dossier's small purposive sample, absent assurance/supplier cohorts, hierarchy discrepancy, and unmapped low-confidence AI-footprint finding.

## 0.2 Evaluation build overlay

The 0.2 work extends the accepted v0.1 baseline and is governed by [`PHASE_8_0_2_BUILD_DECISIONS.md`](../specs/PHASE_8_0_2_BUILD_DECISIONS.md), SPEC_00/01/04/05 as amended, and the [0.2 Evaluation Build Playbook](08_0.2_Evaluation_Build_Playbook.md). Execute phases in order:

1. **0.2-A — Contracts and migration:** run [contract prompt](prompts/phase_0_2_contracts.md); define rights/access and retention metadata, annotations, model tiers, run/comparison artifact contracts, and held-out protection.
2. **0.2-B — Evaluation engine and CLI:** run [evaluation CLI prompt](prompts/phase_0_2_evaluation_cli.md); implement paired full-pipeline tier runs, secondary A–D comparison, iterative skill snapshots, metrics, and immutable run storage.
3. **0.2-C — End-to-end local UI:** run [pipeline UI prompt](prompts/phase_0_2_pipeline_ui.md); support folder/ledger intake through annotation, execution, review/calculation, metric views, and artifact access.
4. **0.2-D — Reporting and as-built closeout:** run [reporting prompt](prompts/phase_0_2_reporting_as_built.md); generate run-specific Method/Results/Discussion drafts, verify exports, update progress/navigation, and write `docs/09_0.2_As_Built.md` from actual evidence.

The overlay's acceptance commands remain to be confirmed by implementation and actual CLI help. Synthetic tests are allowed in build phases; real held-out scoring is a separate gated activity. User-approved data choices are recorded in the 0.2 decision log, not inferred from the v0.1 roadmap.
