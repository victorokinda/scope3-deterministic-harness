# Scope 3 Deterministic Divide Harness

A specification-driven Python workbench for calculating and evidencing purchased-product Scope 3 emissions for datacenter construction and IT equipment. It starts from procurement ledger activity and supporting product documentation, extracts claims with evidence and climate-reasoning skills, routes unresolved issues to human review, and calculates approved line emissions in a deterministic calculator.

Phases 1–6 are merged to `main` and implemented in the checkout. The Phase 0 commit/tag exists, but is not an ancestor of current history; its contracts must be reconciled with the later implementation. Some phase gate outputs/sign-offs remain undocumented. The repository includes ingestion, extraction, verification and triage, deterministic calculation, pipeline lineage, a local HITL workbench, and an offline synthetic evaluation runner. The synthetic runner reports fixture inventory and `metrics: null`; it is not a benchmark. There is no reviewed real EPD/PCF gold corpus and the model matrix is empty. See [BUILD_PROGRESS.md](BUILD_PROGRESS.md) for evidence and open items.

## Why this is a separate repository

This repository lives at scope3-deterministic-harness/ within the capstone workspace and has its own Git history. The parent workspace's analysis/ directory contains the separate KII analysis and is not part of this repository. The workspace backup directory bkp/ is also excluded. This keeps the MVP and KII work separate in scope, dependencies, data controls, and release history.

## Architecture

```mermaid
flowchart LR
    L[Procurement ledger] --> I[Ingestion and evidence]
    D[EPD / PCF / product documents] --> I
    I --> K[KIE and climate skills]
    K --> V[Verification and HITL triage]
    V -->|approved typed handover| C[Deterministic calculator]
    C --> R[Line and category results]
    I --> A[Append-only lineage]
    K --> A
    V --> A
    C --> A
    R --> U[Auditor workbench and evaluation]
```

All stages append to audit lineage. Evaluation and the auditor workbench operate across the runtime stages. Model/KIE code extracts and maps evidence but never performs arithmetic or unit conversion. src/calculator/ accepts validated, explicitly selected data and uses Decimal arithmetic with dimensional validation. An AST test in tests/arch/ guards the calculator against direct LLM imports and network calls.

**Calculation policy:** procurement lines can use supplier-specific product factors, average-data factors, or spend-based factors as appropriate. Different methods across distinct ledger activities form a mixed-method portfolio; GHG Protocol's “hybrid method” is reserved for combining supplier-specific and secondary components within one product calculation. Results are summed only for non-overlapping activity quantities with compatible category boundaries and GWP basis. See specs/SPEC_03_Deterministic_Calculator_and_Scripts.md.

## Repository map

- specs/ — SPEC_00 through SPEC_05, research traceability, methodology, and contract-change protocol.
- specs/prompts/ — standalone build prompts for Phases 0–6 and the Phase 7 evaluation-readiness/evaluation prompt.
- docs/ — literature catalog, phased roadmap, stakeholder report-back dossier, proposal, GHG Protocol guidance, Task 7 guide, evaluation playbook, and corpus acquisition-agent instructions.
- docs/05_Architect_Orchestration_Playbook.md — Architect's phase-by-phase SDD build desk manual.
- src/ — implemented Python packages for calculation, ingestion, extraction, verification, pipeline, lineage, UI, and synthetic evaluation.
- tests/ — architecture guard, synthetic fixtures, and unit/integration tests.
- data/ — documented locations for source files, ledgers, cache, ground truth, and manifests. Operational or personal data is not checked in by default.

For evaluation planning, follow the [evaluation playbook](docs/07_Evaluation_and_Ablation_Playbook.md), [Phase 7 study decisions](specs/PHASE_7_EVALUATION_DECISIONS.md), [corpus acquisition instructions](docs/prompts/agent_corpus_acquisition.md), and [Phase 7 readiness prompt](specs/prompts/phase_7_evaluation_readiness_and_execution.md). Task 7's source request and its as-built constraints are preserved at [docs/prompts/task7.md](docs/prompts/task7.md). Normative contracts and traceability are indexed in [specs/README.md](specs/README.md).

## Getting started

Requirements: Python 3.11–3.13 and [uv](https://docs.astral.sh/uv/). Install `uv`, then run from the repository root:

```sh
uv sync --extra dev --extra ingestion --extra extraction --extra ui
uv run scope3-harness --help
uv run scope3-harness contracts validate
uv run scope3-harness evaluate --config D --offline --split synthetic
```

The synthetic evaluation command reports fixture inventory and `metrics: null`; it is not real-corpus evidence. Offline commands need no credentials. `evaluate` currently refuses non-synthetic splits and has no corpus-scoring command. For optional provider-backed extraction, copy `.env.example` to `.env` and configure supported provider settings. Never commit `.env`, secrets, raw restricted documents, or credentials. The model matrix at `src/evaluation/model_matrix.yaml` is intentionally empty; model-backed evaluation fails closed until immutable IDs are configured. The `extraction` extra enables the OpenAI/Instructor adapter; `ui` enables Streamlit; `ingestion` provides native PDF and XLSX adapters; `docling` enables the optional local OCR/layout adapter. `make setup` installs all extras, including Docling.

## Development commands

- `make setup` — `uv sync --all-extras`
- `make lint` — Ruff checks and format validation
- `make typecheck` — strict mypy
- `make test` — pytest suite
- `make test-arch` — deterministic-divide AST guard
- `make ui` — launch the Streamlit workbench (requires the `ui` extra)
- `make ablation` — run offline Config A–D synthetic fixture inventory; no benchmark metrics are emitted

Other useful commands:

```sh
make test-arch
make lint
make typecheck
make test
uv run scope3-harness ui-smoke
uv run scope3-harness extract fixture clean-a1-a3 --offline
uv run scope3-harness run --help
uv run scope3-harness replay --help
```

The Docling adapter has not been runtime-exercised according to the progress record. No reviewed real benchmark corpus, real procurement ledger, frozen split manifest, or empirical manual baseline is present. Phase 7 documentation does not authorize real scoring; see [BUILD_PROGRESS.md](BUILD_PROGRESS.md), [specs/README.md](specs/README.md), and the [SPEC contracts](specs/).

See CLAUDE.md, .cursorrules, and specs/README.md before changing architecture or calculation behavior.
