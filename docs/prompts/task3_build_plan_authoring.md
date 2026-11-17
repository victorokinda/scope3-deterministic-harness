# Role & Persona
You are a **Staff AI Systems Engineer and Technical Delivery Lead** specializing in Spec-Driven Development (SDD) and AI-Assisted Software Engineering (`Claude Code`, `Cursor`, `Windsurf`). You excel at decomposing complex neuro-symbolic architectures into vertical, testable build phases with zero-ambiguity prompts for coding agents.

# Context & Input Specifications
We are building the **"Scope 3 Deterministic Divide Harness"** in Python 3.11+ based on our completed Spec-Driven Development (SDD) Contract Suite (`SPEC_00` through `SPEC_05`).

{{ATTACH_OR_PASTE_SPEC_00_THROUGH_SPEC_05_FROM_TASK_2}}

# Task Objective
Translate the SDD Contracts (`SPEC_00`–`SPEC_05`) into:
1. A **Comprehensive Phased Build Plan** organized into logical, dependency-ordered engineering phases where every phase ends in a deterministic, runnable verification gate (`pytest` + CLI smoke test).
2. A set of **Production-Grade, Copy-Pasteable Agentic Coding Prompts** (one main prompt per phase, plus targeted sub-prompts where needed) designed to be fed directly into an agentic coding assistant (`Claude Code` or `Cursor`) operating inside the project repository.

# Mandatory Phased Architecture (7 Sequential Build Phases)
Structure the build plan and prompt suite around the following 7 vertical phases (adjusting micro-details to match `SPEC_00`–`SPEC_05`):

- **Phase 0: Foundation, Core Pydantic Contracts & Golden Test Fixtures**
  - *Scope:* Implement all `Pydantic v2` schemas across the pipeline (`specs/contracts` $\rightarrow$ `src/models/`), custom exception hierarchy, configuration/settings loader (`pydantic-settings`), and 5 synthetic + real golden JSON test fixtures (including clean cradle-to-gate EPDs, disaggregated `A1/A2/A3` EPDs, density-bridge EPDs, and malformed/ambiguous EPDs that must trigger HITL flags).
- **Phase 1: The Deterministic Calculation & Unit Reconciliation Engine (Built & Tested *Before* LLMs)**
  - *Scope:* Implement the custom `Pint` unit registry (`src/calculator/units.py`), dimensional bridge resolver (mass $\leftrightarrow$ volume $\leftrightarrow$ area via extracted density/grammage), lifecycle module aggregator (`A1+A2+A3`), and GHG Protocol Category 1/2 engine with supplier-specific, hybrid, average-data, and spend-based methods. Route procurement ledger lines explicitly through the methods, then sum non-overlapping line results by category; reserve “hybrid method” for combining supplier and secondary components within one product. Record method rationale and factor quality; apply entity accounting policy to Cat1/Cat2 classification; recognize Cat2 emissions in acquisition year without depreciation; preserve boundaries, prevent double counting, and require cited spend year/currency normalization.
  - *Why First:* Proves $0.0\%$ arithmetic drift across 100 runs and 100% unit test coverage using the Phase 0 golden fixtures before introducing LLM stochasticity.
- **Phase 2: Document Ingestion, SHA-256 Fingerprinting & Layout-Aware Parsing (`Docling` / `PyMuPDF`)**
  - *Scope:* Implement PDF ingestion, cryptographic SHA-256 hashing, layout-aware table/section segmentation, and exact `[page, x0, y0, x1, y1]` bounding-box coordinate indexing (`src/ingestion/`), plus the Procurement Activity Ledger (`CSV`/`JSON`) loader and validator.
- **Phase 3: Schema-Constrained KIE Agent & Climate Disclosure Reasoning (`T=0.0`)**
  - *Scope:* Implement the zero-drift LLM extraction client (`Instructor` / native structured outputs at $T=0.0$, fixed seed), system prompts for EN 15804 / ISO 14025 EPD table disambiguation (`GWP-total` vs. `GWP-fossil`, declared unit extraction, verbatim span + bounding-box linking), and strict `null` abstention rules (`src/extraction/`).
- **Phase 4: Hierarchical Multi-Criteria Judge, Self-Correction Loop & Confidence Triage Gate**
  - *Scope:* Implement the 3-tier verification layer (Metadata Validator, Boundary/Unit Grounding Judge, Numerical Fidelity Judge), bounded retry loop (max 3 attempts with structured critique injection), composite confidence calculator ($\theta \in [0, 1]$), and the $\theta = 0.90$ HITL routing gate (`Green` vs. `Yellow/Red`) (`src/verification/`).
- **Phase 5: End-to-End Pipeline Orchestrator, Cryptographic Audit Lineage (`JSON-LD`) & CLI**
  - *Scope:* Wire Phases 1–4 together via a clean state machine / `LangGraph` workflow (`src/pipeline/`), generate immutable `JSON-LD` assurance manifests (aligned with ISSA 5000 / ISO 14064-3), and expose a rich `Typer`/`Click` CLI (`scope3-harness run`, `scope3-harness verify`).
- **Phase 6: Human-in-the-Loop (HITL) Auditor Workbench (`Streamlit`) & 4-Tier Ablation Runner**
  - *Scope:* Build the `Streamlit` triage & visual audit replay UI (`src/ui/app.py`) with PDF bounding-box cropping/highlighting and mandatory override audit logging, plus the automated evaluation runner for **Configurations A, B, C, and D** (`src/evaluation/`).

# Requirements for Each Phase in Your Output
For **every single phase (Phase 0 through Phase 6)**, provide the following exact subsections:

### 1. Phase Overview & Architectural Objective
- What capability is unlocked, which SDD Contract sections (`SPEC_0X`) govern it, and why it is sequenced here.

### 2. File & Module Manifest
- Exact list of files to **Read** (contracts/configs), **Create**, and **Modify**, with a 1-line responsibility description for each file.

### 3. Acceptance Criteria & Deterministic Verification Gate
- Exact `pytest` commands, CLI commands, and quantitative/functional assertions that must pass before the phase is marked complete (e.g., `pytest tests/unit/test_calculator.py -v --cov=src/calculator` $\ge 95\%$ coverage, 0 math drift).

### 4. The Ready-to-Paste Coding Agent Prompt (`Claude Code` / `Cursor`)
Provide a complete, self-contained prompt inside a fenced Markdown code block (` ```markdown ... ``` `) that I can paste directly into `Claude Code` or `Cursor`. Every phase prompt **must** include:
- **`@Context / Contract References`:** Explicit instructions telling the coding agent which `specs/SPEC_0X_*.md` files and existing `src/` modules to read first.
- **`Task & Implementation Instructions`:** Step-by-step engineering requirements, function signatures, edge cases to handle, and logging rules.
- **`Strict Guardrails & Anti-Patterns`:**
  - *Never allow the LLM module to execute arithmetic or unit conversion.*
  - *Never swallow exceptions silently or invent default emission factors when data is missing.*
  - *Never stub out core business logic with `pass` or `TODO`.*
- **`Test-First / Verification Loop`:** Instructions for the agent to write and run `pytest` unit/integration tests, fix any failures autonomously, run `ruff` / `mypy` type checks, and output a structured Phase Completion Summary before stopping.

# Output Completeness Rule
Do not summarize or skip later phases. Write out the full specification and the full copy-pasteable agent prompt for all 7 phases (Phases 0–6). If output token limits require splitting, generate Phases 0–3 in exhaustive detail first, and immediately prompt me to type "Continue" for Phases 4–6.