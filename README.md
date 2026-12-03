# Scope 3 Deterministic Divide Harness (v3)

> **About:** Evidence-grounded Scope 3 GHG accounting harness enforcing the **Deterministic Divide** — LLMs and selective VLMs locate, structure, and cite supplier EPDs/PCFs (`temperature = 0`), while strictly offline, AST-isolated `Decimal(34)` + `Pint` Python executes all unit conversions, physical bridges, and GHG Protocol calculations.

## What problem this project addresses

Construction and industrial Environmental Product Declarations (EPDs) and IT equipment Product Carbon Footprints / Product Environmental Reports (PCFs / PERs) report emissions across inconsistent formats, units, lifecycle boundaries, product variants, raster tables, and embedded charts, while procurement ledgers describe purchased items in yet another format. Turning these documents into auditable Scope 3 Category 1 and Category 2 estimates normally requires repetitive manual extraction, unit reconciliation, calculation, and documentation.

This repository is a local Python accounting and benchmarking harness (**v3**) implementing the **Deterministic Divide**: AI models locate, interpret, and cite evidence from unstructured supplier reports, while all emissions calculations, stage summations, and unit conversions execute solely in versioned, offline, deterministic Python code following GHG Protocol methods. Items with incomplete provenance, missing unit bridges, or multi-variant ambiguity fail closed to Human-in-the-Loop (HITL) review rather than being silently coerced.

**Key documentation:** [As-Built Architecture & Build Decisions (`docs/09_0.2_As_Built.md`)](docs/09_0.2_As_Built.md) · [KPIs & PCFBench Scoring Method Note (`docs/KPIs.md`)](docs/KPIs.md) · [Capstone Run 1–3 Progression Discussion (`docs/reports/05_run_progression_discussion.md`)](docs/reports/05_run_progression_discussion.md)

---

## How the system works

The harness processes procurement data and supplier declarations through four stages backed by a single versioned SQLite database (`~/.local/share/scope3-harness/scope3_v2.db` by default):

```mermaid
flowchart LR
    L[Procurement Ledger<br/>CSV / JSON / XLSX] --> IL[Flexible Ledger Ingest<br/>+ USEEIO Lookup]
    D[EPDs / PCFs / PERs<br/>PDF / HTML / XLSX] --> ID[Document Ingest<br/>PyMuPDF / Docling + Chart VLM]
    ID --> DB[(Versioned SQLite DB<br/>Cached by SHA-256)]
    IL --> DB
    IL -->|Spend Amount + EEIO| CS[Deterministic Spend-Based<br/>Baseline Calculator]
    DB --> K[Skill-Guided KIE<br/>Schema-Constrained, Zero Math]
    K --> J{Provenance-Completeness<br/>Judging Loop}
    J -->|Complete Provenance| CP[Deterministic Unit Conversion<br/>& Supplier-Specific Calculator]
    J -->|Incomplete / Ambiguous| H[HITL Workbench<br/>& Ground-Truthing]
    H -->|Approved Override| CP
    CS --> R[Results, Comparisons<br/>& Provenance Exports]
    CP --> R
```

### 1. Ingestion & Versioned Storage
- **Procurement ledger (`src/ingestion/flexible_ledger.py`)**: Accepts CSV, JSON, and XLSX ledgers with automatic header-alias detection (`quantity`, physical `unit`, `unit_price`, `total_price`, `currency`, `purchase_date`, `description`, `supplier`, `eeio_sector`, and `linked_document_id` / `candidate_id`). Optional auto-linking resolves `candidate_id` values via a sibling `candidates/candidate_register.csv`.
- **Supplier documents (`src/ingestion/pipeline.py`, `src/ingestion/parsers.py`)**: Parses PDFs with **PyMuPDF** or **Docling** (retaining table row/column structure and page coordinates) plus HTML and XLSX captures. Documents are stored in SQLite keyed by `(sha256, parser_name, parser_version)` so subsequent runs fetch parsed content from the database without re-ingesting.
- **Targeted chart VLM fallback**: During PDF ingestion, pages with visual chart cues (pie/bar charts, lifecycle breakdowns) are detected automatically. When enabled, only those pages are rendered and sent to a multimodal VLM to transcribe chart values with page citations; otherwise they are flagged in provenance for HITL review.

### 2. KIE & Climate Reasoning (`src/extraction/`, `src/verification/`)
- **Schema-constrained extraction**: An LLM (or offline heuristic client for local testing) extracts only the variables required for the calculation—retaining verbatim source spans, page/element citations, epistemic status, and explicit `MND`/`INA` declarations without zero-coercion or in-model arithmetic.
- **Category skill files (`src/skills/`)**: Document-type skills (`construction_epd.v1.json`, `it_equipment_pcf.v1.json`) merge with shared provenance rules (`climate_core.v1.json`), are SHA-256 hashed per run, and can be iterated and ranked independently of calculator code.
- **Provenance-completeness judging loop**: A bounded loop (up to 3 attempts) evaluates source hash integrity, citation linkage, declared unit, indicator, and cradle-to-gate boundary (`A1-A3`). Only items with a complete provenance package advance automatically to the deterministic calculator.

### 3. Deterministic Calculators (`src/calculator/`)
All emissions math executes in offline, model-free Python using `Decimal` arithmetic and `Pint` dimensional validation (enforced statically by `tests/arch/test_deterministic_divide.py`):
- **Spend-based baseline (`src/calculator/eeio.py`)**: Matches each ledger row to curated US EPA USEEIO v2.0.1-411 factors (`data/eeio/useeio_v2_factors.json`) with explicit match rationale and computes baseline emissions via `CalculationMethod.SPEND_BASED`.
- **Supplier-specific calculation (`src/calculator/engine.py`, `units.py`, `bridges.py`)**: Converts compatible SI/imperial units (`kg`, `g`, `lb`, `metric_ton`, `m^2`, `ft^2`, `m^3`, `yd^3`, `board_foot`, `linear_meter`, `linear_foot`, `piece`, etc.), resolves evidenced physical conversion bridges (e.g., density/grammage) when present, and emits formula-level `CalculationTrace` records. Incompatible dimensions or missing bridges route cleanly to HITL instead of guessing.

### 4. HITL Workbench, Ground-Truthing & Provenance
- **HITL queue**: Displays flagged extractions alongside judge reasons, source citations, and extracted payloads. Approving an override logs the reviewer decision and immediately runs the deterministic calculator.
- **Ground-truthing**: Allows human review and gold-label entry per ingested document in SQLite, serving as the reference baseline for both Optimization and Capstone runs.
- **Two-stage provenance**: Ingestion provenance traces every variable back to its document SHA-256, page, and table/block coordinate; KIE provenance logs skill hash, model identity, judge outcome, and parameter selections. Together they link end-to-end into every calculation trace.

---

## Get started

### Requirements & installation

- Python `>=3.11,<3.14`
- [`uv`](https://docs.astral.sh/uv/)

Install core dependencies, ingestion, LLM extraction, Streamlit UI, and dev tools:

```bash
uv sync --extra dev --extra ingestion --extra extraction --extra ui
```

To include local **Docling** PDF layout/OCR parsing as well:

```bash
uv sync --all-extras
```

Verify the installation and inspect available CLI commands:

```bash
uv run scope3-harness --version
uv run scope3-harness --help
```

### Option A: Quickstart via the 6-tab Streamlit wizard

Launch the interactive wizard:

```bash
make ui
# or: uv run scope3-harness ui
```

Walk through the six tabs in order:
1. **1. Project** — Select run mode (`Default`, `Optimization`, or `Capstone`), SQLite DB path, parser (`pymupdf` / `docling`), chart VLM toggle, model settings, and target F1.
2. **2. Ledger** — Upload or point to a CSV/JSON/XLSX procurement ledger, inspect detected column mappings and USEEIO baseline estimates, and save to SQLite.
3. **3. EPDs & PCFs** — Select a local folder or upload supplier documents into the versioned SQLite DB (already-ingested files are skipped via SHA-256 cache) and link ledger rows to documents.
4. **4. KIE & calc** — Zero-input execution view with a live progress bar and streaming decision log covering EEIO baselines, KIE extraction, judging, unit conversion, and deterministic calculations.
5. **5. HITL & ground truth** — Switch between the **HITL review queue** (approve overrides and recalculate) and **Ground-truth annotation** (label documents for Optimization & Capstone evaluation).
6. **6. Results** — Compare Spend-Based Baseline vs. Supplier-Specific tCO2e with KPI cards, bar charts, calculation trace inspection, and CSV/JSON provenance downloads.

### Option B: Quickstart via CLI

1. **Ingest a folder of EPDs / PCFs / PERs into SQLite** (subsequent runs reuse cached parses automatically):
   ```bash
   uv run scope3-harness ingest-docs /path/to/raw_documents --parser pymupdf
   # Optional: --parser docling --chart-vlm --db /custom/path/scope3.db
   ```

2. **Load a procurement ledger** (CSV, JSON, or XLSX; auto-resolves `candidate_id` if a sibling `candidates/candidate_register.csv` exists):
   ```bash
   uv run scope3-harness ingest-ledger /path/to/ledger.csv
   ```

3. **Run the pipeline (`default` mode)**:
   ```bash
   # Offline heuristic smoke test (no API key required)
   uv run scope3-harness run --mode default

   # Live LLM run (example with OpenAI)
   export OPENAI_API_KEY="sk-..."
   uv run scope3-harness run --mode default \
     --provider openai \
     --model gpt-4o \
     --model-version 2024-08-06
   ```

4. **Run Optimization mode (CLI-first AI-agent skill tuning loop)**:
   ```bash
   uv run scope3-harness optimize \
     --skill src/skills/construction_epd.v1.json \
     --provider openai \
     --model gpt-4o \
     --model-version 2024-08-06 \
     --target-f1 0.95
   ```
   Outputs machine-readable JSON with field-level Precision, Recall, F1, provenance pass rate, and per-document diffs; exits `0` when `target_met` is true and `1` otherwise so an automated agent can iterate on skill files until the target is achieved.

5. **Run Capstone mode (multi-tier benchmark & run-scoped report artifacts)**:
   ```bash
   # Offline smoke run
   uv run scope3-harness capstone --output-dir data/capstone_exports --offline

   # Live multi-tier benchmark (frontier / mid / budget)
   uv run scope3-harness capstone --output-dir data/capstone_exports

   # Regenerate reports strictly for specific SQLite run ID(s) (zero LLM calls)
   uv run scope3-harness capstone-report --run-id RUN_1 --run-id RUN_2 --output-dir data/capstone_exports
   ```
   Generates strictly run-scoped `method.md`, `results.md`, `discussion.md`, `capstone_tier_summary.csv`, `capstone_metrics.csv`, `capstone_per_document.csv`, `capstone_summary.json`, and 5 high-DPI PNG charts (including official Watershed-Climate PCFBench `epd.py` scoring and matched-scope GHG materiality).

---

## Project modes & configurations

### Run modes

| Mode | Purpose | Typical workflow |
|---|---|---|
| **`default`** | Fast end-to-end execution with lean provenance logging | First run to verify ledger + document ingestion, spend baselines, KIE extraction, HITL routing, and calculations. |
| **`optimization`** | CLI-first skill evaluation loop against SQLite `ground_truth` | Orchestrated by an AI agent comparing and refining `src/skills/*.json` until hitting the configured `--target-f1`. |
| **`capstone`** | End-to-end evaluation across model tiers & corpus types | Runs the corpus through `frontier`, `mid`, and `budget` models and exports Method, Results, and Discussion artifacts for the capstone report. |

### Model & provider configuration (`.env`)

Model provider credentials, gateway base URL, and purpose/tier model IDs are auto-loaded from your local `.env` file (copied from [`.env.example`](.env.example), standardized in `UPPER_SNAKE_CASE`):

- **Single OpenAI-compatible gateway**: Set `OPENAI_BASE_URL` + `OPENAI_API_KEY` (or `SCOPE3_MODEL_API_KEY`) to route through OpenAI, LiteLLM, OpenRouter, Ollama, or any OpenAI-compatible server. Optional per-tier overrides (`FRONTIER_BASE_URL`, `FRONTIER_API_KEY`, etc.) are also supported.
- **4 Model ID roles**:
  - `SCOPE3_MODEL_ID` → used for **Default**, **Optimization / PCFBench CV**, and **Chart Vision** runs.
  - `FRONTIER_MODEL_ID`, `MIDTIER_MODEL_ID`, `BUDGETTIER_MODEL_ID` → used for the 3 **Capstone** tiers.
- **Pinned version**: `model_version` defaults to `model_id` when `SCOPE3_MODEL_VERSION` is omitted (`"latest"` is still rejected). Temperature is fixed at `0`.
- **Overrides & verification**: CLI flags (`--provider`, `--model`, `--endpoint`) and Tab 1 fields override `.env` for one-off runs. API keys are never persisted to SQLite or exports. Verify your `.env` setup anytime with:

```bash
uv run scope3-harness env-check
uv run scope3-harness env-check --ping
```

### UI configuration (`src/ui/ui_config.yaml`)

Every visible UI label, mode description, tab title/icon, default database path, parser option, target F1, HITL threshold, and Capstone tier list is driven by [`src/ui/ui_config.yaml`](src/ui/ui_config.yaml).

To override UI configuration without editing tracked files, point `SCOPE3_UI_CONFIG` to your own YAML file:

```bash
export SCOPE3_UI_CONFIG="/path/to/my_ui_config.yaml"
uv run scope3-harness ui
```

### Climate skill files (`src/skills/`)

Skill files are versioned JSON documents:
- `src/skills/climate_core.v1.json` — Shared provenance, citation, and no-arithmetic rules merged into every category skill.
- `src/skills/construction_epd.v1.json` — EN 15804 / ISO 14025 terminology, GWP sub-indicators, and abstention rules.
- `src/skills/it_equipment_pcf.v1.json` — Manufacturer PCF/PER boundary, configuration, and scenario rules.

Pass any candidate skill file directly to `run --skill <path>` or `optimize --skill <path>` to test variations without modifying calculator code.

---

## Common development commands

| Task | Command | Notes |
|---|---|---|
| Install standard extras | `make setup` | Installs `dev`, `ingestion`, `extraction`, `ui` |
| Lint & format check | `make lint` | Runs `ruff check` and `ruff format --check` across `src` and `tests` |
| Strict type check (core) | `make typecheck` | Runs `mypy --strict` on `src/calculator` and `src/models` |
| Run full test suite | `make test` | Runs unit, integration, property, UI AppTest, and architecture tests |
| Deterministic-divide guard | `make test-arch` | Verifies `src/calculator/` has zero LLM or network imports/calls |
| Headless UI smoke check | `uv run scope3-harness ui-smoke` | Boots the 6-tab Streamlit wizard via `AppTest` |
| Launch interactive UI | `make ui` | Starts Streamlit wizard locally |

---

## Repository map & data handling

| Path | Responsibility |
|---|---|
| `src/store/` | Versioned SQLite persistence ([`db.py`](src/store/db.py)) for projects, parsed documents, ledger items, runs, extractions, judgements, calculations, HITL reviews, and ground truth. |
| `src/calculator/` | Strictly offline deterministic GHG Protocol calculators: [`engine.py`](src/calculator/engine.py), [`eeio.py`](src/calculator/eeio.py), [`units.py`](src/calculator/units.py), [`bridges.py`](src/calculator/bridges.py), [`modules.py`](src/calculator/modules.py). |
| `src/ingestion/` | Flexible CSV/JSON/XLSX ledger loader ([`flexible_ledger.py`](src/ingestion/flexible_ledger.py)), DB-cached PyMuPDF/Docling + chart VLM ingestion ([`pipeline.py`](src/ingestion/pipeline.py), [`parsers.py`](src/ingestion/parsers.py)), coordinates, tables, and fingerprinting. |
| `src/extraction/` | Instructor/OpenAI structured extraction adapter, grounding validators, profiles, prompts, and skill loader. |
| `src/verification/` & `src/triage/` | Deterministic validators, M/B/F rubric judge, bounded repair retry, and triage routing. |
| `src/routing/` | Cheap audited `DecisionRouter` ([`decision_router.py`](src/routing/decision_router.py)) for prescreening, category routing, unit unpacking, and EEIO fallback (zero LLM arithmetic). |
| `src/pipeline/` | Concurrent end-to-end runner ([`v2_runner.py`](src/pipeline/v2_runner.py)) bridging selective VLM → KIE + audited self-healing → deterministic Judge → Calculator + HITL recalculation. |
| `src/evaluation/` | Metric primitives ([`metrics.py`](src/evaluation/metrics.py)), official PCFBench `epd.py` scoring ([`pcfbench_scoring.py`](src/evaluation/pcfbench_scoring.py)), 5-fold CV ([`pcfbench_cv.py`](src/evaluation/pcfbench_cv.py)), run-scoped Capstone reports ([`modes.py`](src/evaluation/modes.py)), and SVG→PNG charts ([`capstone_charts.py`](src/evaluation/capstone_charts.py)). |
| `src/lineage/` | Canonical JSON hashing, event chains, and manifest verification. |
| `src/skills/` | 9 versioned JSON climate reasoning skills (`climate_core`, `construction_epd`, `it_equipment_pcf`, `chemical`, `food_beverages`, `metal_mineral_plastic_glass`, `paper_plastic`, `textiles`, `general_epd`) + `archive/` rollbacks. |
| `src/ui/` | Config-driven 6-tab Streamlit wizard ([`app.py`](src/ui/app.py), [`ui_config.yaml`](src/ui/ui_config.yaml), `tabs/tab1_project.py`–`tab6_results.py`). |
| `src/cli.py` | Lean Typer CLI entrypoint (`scope3-harness`). |
| `data/eeio/` | 24 curated US EPA USEEIO v2.0.1-411 spend-based emission factors ([`useeio_v2_factors.json`](data/eeio/useeio_v2_factors.json)). |
| `specs/` & `docs/` | Architecture specs (`SPEC_00`–`SPEC_05`), [As-Built Architecture](docs/09_0.2_As_Built.md), [KPIs Method Note](docs/KPIs.md), and empirical benchmark reports (`docs/reports/01`–`05`). |
| `tests/` | Unit, integration (including full v2 SQLite/pipeline/UI tests), property, and architecture-guard tests. |

### Data handling & version archive
- **Local storage outside Git**: By default, the SQLite database lives at `~/.local/share/scope3-harness/scope3_v2.db`. Keep raw supplier PDFs, procurement ledgers, `.env` files, and local `.db` files outside Git.
- **No secrets in artifacts**: Exports (CSV results, provenance JSON, Capstone Markdown snippets) contain only extracted claims, citations, and calculation traces—never API keys or raw source document bytes.
- **Phase 0.2 archive**: The earlier Phase 0.2 governance build is preserved intact at Git tag `v0.2-archive` for reference.
