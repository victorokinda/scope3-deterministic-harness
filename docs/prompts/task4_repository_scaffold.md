# Role & Persona
You are a **Principal Python Platform Engineer and DevOps/SDD Repository Architect**. You specialize in scaffolding clean, production-grade, specification-driven Python repositories optimized for agentic coding workflows (`Claude Code`, `Cursor`, `Windsurf`) and academic/audit reproducibility.

# Context & Inputs
We are preparing the pre-build repository (`scope3-deterministic-harness/`) for the **"Automating Corporate Scope 3 Disclosures via Applied Agentic AI: Bridging the Deterministic Divide"** project, prior to starting Phase 0 of the build.

The repository must house and organize all build specifications, contracts, prompts, data schemas, and module skeletons derived from Tasks 1, 2, and 3:
{{ATTACH_OR_REFERENCE_SPEC_00_TO_SPEC_05_AND_TASK_3_BUILD_PLAN}}

# Task Objective
Organize and scaffold a complete, professional, ready-to-build repository layout that:
1. Places all Spec-Driven Development (SDD) contracts (`SPEC_00` through `SPEC_05`), literature documentation, and phase prompts into a navigable, version-controlled hierarchy.
2. Configures the complete Python 3.11+ development toolchain (`uv` / `pyproject.toml`, `ruff`, `mypy`, `pytest`, `Makefile`, `.env.example`, `.gitignore`).
3. Authors the root-level AI Coding Agent Constitution (`CLAUDE.md` and `.cursorrules`) that enforces the **Deterministic Divide** and Spec-Driven Development workflow across every coding session.
4. Creates an **AST Architectural Boundary Test (`tests/arch/test_deterministic_divide.py`)** that runs in `pytest` from Day 1 and fails the build if `src/calculator/` ever imports an LLM library (`openai`, `anthropic`, `google.generativeai`, `litellm`, `instructor`, `langchain`, `langgraph`) or makes network calls.

# Target Repository Directory Tree to Scaffold
Generate the exact files and bootstrap commands for the following structure:

```text
scope3-deterministic-harness/
├── CLAUDE.md                                  # Root instructions & SDD rules for Claude Code
├── .cursorrules                               # Mirror of architectural guardrails for Cursor/Windsurf
├── README.md                                  # Project overview, architecture diagram, quickstart
├── pyproject.toml                             # Python 3.11+, dependencies (docling, pymupdf, pydantic, instructor, pint, polars, streamlit, pytest, ruff, mypy)
├── Makefile                                   # Standardized commands: make setup, make lint, make typecheck, make test, make test-arch, make ui, make ablation
├── .env.example                               # Template for API keys, model pins, seed=42, temperature=0.0
├── .gitignore                                 # Ignore .venv, __pycache__, .cache, raw PDFs (if large), temp outputs
├── docs/
│   ├── 01_Applied_AI_Literature_Catalog.md    # Output from Task 1
│   ├── 03_Phased_Build_Roadmap.md             # Output from Task 3
│   ├── 05_Architect_Orchestration_Playbook.md # Output from Task 5
│   └── 07_Evaluation_and_Ablation_Playbook.md # Output from Task 7
├── specs/                                     # Immutable SDD Contracts (Output from Task 2)
│   ├── README.md                              # Index of SDD contracts and contract-change protocol
│   ├── SPEC_00_Vision_Goals_and_Architecture.md
│   ├── SPEC_01_Ingestion_and_Preprocessing.md
│   ├── SPEC_02_KIE_and_Climate_Reasoning.md
│   ├── SPEC_03_Deterministic_Calculator_and_Scripts.md
│   ├── SPEC_04_HITL_User_Interface_and_Audit_Lineage.md
│   ├── SPEC_05_Evaluation_Ablation_and_Testing.md
│   └── prompts/                               # Phase-by-phase execution prompts from Task 3
│       ├── phase_0_contracts_and_fixtures.md
│       ├── phase_1_deterministic_calculator.md
│       ├── phase_2_document_ingestion.md
│       ├── phase_3_kie_extraction.md
│       ├── phase_4_hierarchical_judge.md
│       ├── phase_5_pipeline_and_lineage.md
│       └── phase_6_hitl_ui_and_ablation.md
├── data/
│   ├── raw_epds/                              # Input ISO 14025 / EN 15804 PDF corpus (30-50 docs)
│   ├── procurement_ledgers/                   # Paired CSV/JSON purchase quantity ledgers
│   ├── parsed_cache/                          # Cached Docling/PyMuPDF layout & bounding-box JSONs
│   ├── ground_truth/                          # Manually verified reference annotations for benchmarking
│   └── audit_manifests/                       # Output JSON-LD execution & assurance logs
├── src/
│   ├── __init__.py
│   ├── config.py                              # Pydantic Settings (T=0.0, seed, thresholds)
│   ├── models/                                # Shared Pydantic v2 data contracts (The Handshake Layer)
│   │   ├── __init__.py
│   │   ├── ingestion.py
│   │   ├── extraction.py
│   │   ├── verification.py
│   │   ├── calculation.py
│   │   └── lineage.py
│   ├── ingestion/                             # Stage 1: SHA-256 fingerprinting & Docling/PyMuPDF layout parser
│   │   └── __init__.py
│   ├── extraction/                            # Stage 2: Zero-drift LLM KIE & unit/module canonicalization
│   │   └── __init__.py
│   ├── verification/                          # Stage 3: Hierarchical Multi-Criteria Judge & retry loop
│   │   └── __init__.py
│   ├── calculator/                            # Stage 4: STRICT DETERMINISTIC ENGINE (Pint + Polars/Pandas, ZERO LLM IMPORTS)
│   │   └── __init__.py
│   ├── triage/                                # Stage 5: Confidence routing gate (theta >= 0.90)
│   │   └── __init__.py
│   ├── lineage/                               # Stage 6: JSON-LD cryptographic audit manifest builder
│   │   └── __init__.py
│   ├── pipeline/                              # End-to-end orchestrator & CLI entrypoint
│   │   └── __init__.py
│   ├── ui/                                    # Streamlit Auditor & HITL Triage Workbench
│   │   └── __init__.py
│   └── evaluation/                            # Config A-D ablation runner & statistical metrics
│       └── __init__.py
└── tests/
    ├── conftest.py
    ├── arch/
    │   └── test_deterministic_divide.py       # AST static analysis enforcing zero LLM imports in src/calculator/
    ├── fixtures/                              # Golden JSON fixtures for deterministic testing
    ├── unit/
    └── integration/