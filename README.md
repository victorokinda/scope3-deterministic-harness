# Scope 3 Deterministic Divide Harness

A specification-driven Python workbench for calculating and evidencing purchased-product Scope 3 emissions for datacenter construction and IT equipment. It starts from procurement ledger activity and supporting product documentation, extracts claims with evidence and climate-reasoning skills, routes unresolved issues to human review, and calculates approved line emissions in a deterministic calculator.

This is a **pre-build scaffold**. The contracts and prompts are ready; runtime modules are built in the seven phases documented below. Synthetic fixtures are clearly identified. No real EPD/PCF benchmark corpus is included.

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
- specs/prompts/ — standalone, ordered build prompts for Phases 0–6.
- docs/ — literature catalog, phased roadmap, stakeholder report-back dossier, proposal, GHG Protocol guidance, and archived task prompts.
- docs/05_Architect_Orchestration_Playbook.md — Architect's phase-by-phase SDD build desk manual.
- src/ — Python package skeleton; implementation follows the phase prompts.
- tests/ — architectural guard, synthetic fixture policy, and unit/integration test locations.
- data/ — documented locations for source files, ledgers, cache, ground truth, and manifests. Operational or personal data is not checked in by default.

Task 5's orchestration playbook is available at docs/05_Architect_Orchestration_Playbook.md. Task 7's evaluation playbook remains a follow-on deliverable; its authoring prompt is preserved under docs/prompts/.

## Quickstart

Requirements: Python 3.11+ and uv.

    cp .env.example .env   # optional; fill only the provider/model settings you use
    uv sync --extra dev --extra ingestion
    make test-arch
    make lint
    make typecheck

make setup installs all optional runtime extras as well as development tools. The complete phase implementation and phase-specific gates are in docs/03_Phased_Build_Roadmap.md. The scaffold does not make UI or ablation commands available until their phase is implemented.

## Development commands

- make setup — install all extras from uv.lock
- make lint — Ruff checks and format validation
- make typecheck — strict mypy
- make test — pytest suite
- make test-arch — deterministic-divide AST guard
- make ui — launch the Phase 6 Streamlit workbench
- make ablation — run offline Config A–D evaluation (Phase 6)

See CLAUDE.md, .cursorrules, and specs/README.md before changing architecture or calculation behavior.
