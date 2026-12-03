# Scope 3 Deterministic Harness — v2 → v3 Transition Dossier

**Prepared:** 2026-11-27  
**Repository:** `/home/vick/scope3-deterministic-harness`  
**Frozen v2 Baseline:** Branch `v2/lean-poc`, commit `f63a775`, annotated tag `v2.2-pre-v3` (pushed to `origin`)  
**Recommended v3 Branch:** Cut a new branch (e.g., `git checkout -b v3/hitl-optimization-and-routing`) from `v2.2-pre-v3` (or after this dossier commit).

---

## 1. Frozen v2 Baseline State

### 1.1 Codebase Health & Invariants (Must Be Preserved in v3)
- **Test Suite:** `120 passed` (`pytest -q`), `ruff check src tests` clean, `mypy src/calculator src/models` (`--strict`) clean.
- **Deterministic Divide Invariant:** `tests/arch/test_deterministic_divide.py` statically forbids ANY LLM, network, or dynamic import inside `src/calculator/`. All arithmetic, stage summation (`A1+A2+A3`, `Upstream+Core`), unit conversion, density bridging, and IT PCF chart-share multiplication (`total * mfg_pct / 100`) MUST execute deterministically in Python (`Decimal`, precision 34).
- **Secrets Hygiene:** NEVER print, log, or commit `.env` secret values. Use `env_status_summary()` and `ResolvedModelProfile.safe_summary()` for diagnostics.
- **Streamlit UI Skill:** Whenever editing any file under `src/ui/`, MUST read and follow `.agents/skills/developing-with-streamlit/SKILL.md` (no `use_container_width`, use `width="stretch"`/`"content"`, `alt=` on dataframes/charts, verify with `AppTest` and running app check).
- **Frozen PCFBench Skill Hashes:** `src/skills/climate_core.v1.json` (`v1.0.2`), `src/skills/construction_epd.v1.json` (`v1.0.1`), `src/skills/it_equipment_pcf.v1.json` (`v1.0.1`), and family skills are locked for Capstone Report 1 & Report 2 reproducibility. Universal schema/prompt rules live in `src/extraction/prompts.py` (`SYSTEM_PROMPT`, tracked via `prompt_sha256`).

### 1.2 Active Runtime Configuration (Masked)
- **SQLite DB:** `/home/vick/.local/share/scope3-harness/scope3_v2.db` (40 ledger items `SYN-0001`..`SYN-0040`, 47 ingested PDFs, cached VLM chart extractions on IT PCFs).
- **Active Gateway / Model (`.env`):** OpenRouter (`https://openrouter.ai/api/v1`), `deepseek/deepseek-v4.1-flash-1017:floor` for both KIE and Vision VLM, `SCOPE3_REASONING_EFFORT=low` (default).
- **Separate VLM Role Wired:** `VISION_MODEL_ID`, `VISION_BASE_URL`, `VISION_API_KEY`, `VISION_REASONING_EFFORT` are supported in `src/config.py` and editable in Tab 1 (`src/ui/tabs/tab1_project.py`).
- **Python Environment:** `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/mypy`, `.venv/bin/streamlit`.
- **Streamlit Port Note:** Port `8501` is occupied on the WSL host; run Streamlit on `--server.port 8502`.

### 1.3 Verified v2 Benchmarks & Progression

#### A. PCFBench Task 7 Locked Holdout Test (`n = 30`, Commit `a7065f4`)
Full drop-in capstone reports and figures live in `docs/reports/01_cv_optimization_report.md`, `docs/reports/02_locked_test_model_tier_comparison.md`, and `docs/reports/artifacts/`.
- **Mid-Tier (`gemini-3.8-flash`):** `29/30 (96.7%)` grounded, `17/30 (56.7%)` strict `≤0.5%`, `28/30 (93.3%)` within-2×, **`0.00%` Median `|RE|`** (vs. PCFBench paper frontier direct baselines `25.8%–60.8%` Median `|RE|`).
- **Frontier (`gemini-4-carbon`, matched `n=26`):** `15/26 (57.7%)` strict `≤0.5%` — exact tie with `gemini-3.8-flash` at ~3× higher latency.
- **Budget-Tier (`gemini-3.1-flash-lite`):** `3/30 (10.0%)` grounded (broke `citation_ids` cross-references on 19/30), **`3/3 (100%)` exact precision** on accepted claims, `0%` hallucination leakage (fail-closed gate verified).

#### B. 40-Document End-to-End Pipeline Progression (`scope3_v2.db`)

| Run ID | Model | Wall-Clock Time | Construction EPDs Calc | IT PCFs Calc | Total Calc | HITL |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `2ba27f` (v2 baseline) | `gemini-3.8-flash` | 93.8 min | 0 / 20 | 0 / 20 | 0 / 40 | 40 / 40 |
| `ed9433` (v2.1 fixes) | `gemini-3.8-flash` | 11.6 min | 14 / 20 | 0 / 20 *(429 cap)* | 14 / 40 | 26 / 40 |
| `912f8a` (OpenRouter pre-VLM) | `deepseek-v4.1-flash:floor` | 8.8 min | 8 / 20 | 0 / 20 | 8 / 40 | 32 / 40 |
| `21b55b` (+VLM v1) | `deepseek-v4.1-flash:floor` | 6.1 min | 11 / 20 | 4 / 20 | 15 / 40 | 25 / 40 |
| `d0841e` (+5 fixes) | `deepseek-v4.1-flash:floor` | 3.5 min | 10 / 20 | 7 / 20 | 17 / 40 | 23 / 40 |
| **`815b0e` (`f63a775` final v2.2)** | **`deepseek-v4.1-flash:floor`** | **4.6 min** *(38/40; 10.9m w/ 1 straggler)* | **14 / 20 (100% of calculable)** | **10 / 20** | **24 / 40 (807.25 tCO2e)** | **16 / 40** |

**Key v2.2 Capabilities Already Implemented:**
- Thread-safe concurrent KIE/judging (`ThreadPoolExecutor(workers=6)`, SQLite/UI strictly on main thread) in `src/pipeline/v2_runner.py`.
- Packaged purchase-unit unpacking (`50 lb bag`, `55 lb bag`, `5 kg pail/kit`, `100 sq ft roll`, `5 gallon pail`, `4x8 ft sheet`) + forward/inverse cited density bridges (`lb ↔ m^3`, `gallon ↔ kg`) in `src/calculator/units.py`, `src/calculator/bridges.py`, `src/pipeline/v2_runner.py`.
- Cached-document VLM chart enrichment (`db.update_document_vlm`, `enrich_cached_document_with_vlm`, `chart_findings_to_derived_tables`) + deterministic IT PCF manufacturing-share multiplication (`total * mfg_pct / 100`) in `src/ingestion/pipeline.py` and `src/pipeline/v2_runner.py`.
- EU comma decimal fidelity (`validators.py`), deterministic `value=None` backfill (`client.py`), multi-variant safety guard (`SYN-0001` 56 mixes → HITL), `%` claim filter, mega-EPD 60K char cap (`parsers.py`), and prefix-cache-ordered message splitting (`_build_cache_friendly_messages` in `client.py`).

---

## 2. Core v3 Evaluation Insight (Cat. 1 vs. Cat. 2 HITL Framing)

In v2, aggregate HITL rate (`16/40 = 40%`) conflates **two completely opposite outcomes**:
- **Category 1 — Unreconcilable / Malformed / Insufficient-Data Documents (True-Positive HITLs):** Documents where even an experienced human sustainability analyst *cannot* compute a defensible Scope 3 Cat 1/2 emission factor without additional external information (e.g., `SYN-0037`–`0040` ECMA-370 Eco Declarations with zero CO2e data; `SYN-0001` 56-mix concrete catalog without mix class in ledger; `SYN-0013`/`0015`/`0018`/`0019`/`0021` missing sheet/slab thickness, coverage rate, or block mass; `SYN-0030` manufacturing-only pie chart).
  - **Target Metric:** **100% Intercept Rate (True-Positive HITL Recall = 100%, 0% False-Negative leakage)**.
- **Category 2 — Reconcilable / Calculable Documents (Straight-Through Processing Target):** Documents that an experienced human *can* fully read and calculate directly from the PDF + ledger row alone.
  - **Target Metric:** **~100% Straight-Through Processing (STP) / ~0% False-Positive HITL Rate**, evaluated strictly on Cat. 2 documents rather than diluted by Cat. 1 documents!

*In v2.2 (`run-20261126105927-815b0e`), Construction EPDs already achieved **100% Cat. 1 intercept (6/6)** and **100% Cat. 2 STP (14/14)**, whereas IT PCFs still have Cat. 2 false-positive HITLs (`SYN-0026`, `0027`, `0029`, `0033`, `0034`) to diagnose and minimize in v3.*

---

## 3. v3 Roadmap — Five Sequential Workstreams (One Feature = One Commit)

Work strictly **one workstream at a time**, committing each completed & verified feature separately (`ruff`, `mypy --strict`, `pytest` green before each commit):

### Workstream 1 (Major — Design Interview First): Review & Revise `theta` Rubric & Threshold
- **Current Implementation:**
  - `src/verification/rubric.py`: `DEFAULT_RUBRIC` has 10 binary criteria across `M` (0.30, 3 items), `B` (0.35, 3 items), `F` (0.35, 4 items).
  - `src/verification/judge.py`: Maps `ValidationReport` checks onto the 10 criteria; sets `retryable` and `abstention_codes`.
  - `src/pipeline/v2_runner.py` (`_extract_and_judge_item`): Passes `prov_complete` simultaneously into **3 separate rubric criteria** (`B_BOUNDARY_UNIT`, `F_COVERAGE`, `F_DISTINCTION`), so a single minor provenance issue triple-penalizes `theta` from `1.000` → `0.7083` (while failing `B_VARIANT_SCENARIO` alone drops `theta` to `0.8833 < 0.90`). As a result, `theta` behaves almost like an all-or-nothing binary switch (`1.0` vs `≤0.7083`) rather than a graded diagnostic confidence score.
- **Required Approach:** Before changing code, conduct a structured design interview with the user. For each design question, present **multiple numbered choices**, **implications of each choice**, a **clear recommendation**, and **reasons**. Align `theta` with the Cat. 1 (100% fail-closed intercept) vs. Cat. 2 (minimal false-positive HITL) framework.

### Workstream 2 (Minor): Pause / Resume Control in KIE Extraction Pipeline
- **Current Implementation:** `run_v2_pipeline()` in `src/pipeline/v2_runner.py` runs `ThreadPoolExecutor` over `kie_jobs` with no cancellation/pause signal; `src/ui/tabs/tab4_run.py` renders a blocking `st.status(...)` progress loop.
- **Goal:** Add clean pause/resume (and checkpoint resumption of already-persisted `extractions` in SQLite for the active `run_id`) in the pipeline and Streamlit Tab 4 UI (adhering strictly to `.agents/skills/developing-with-streamlit/SKILL.md`).

### Workstream 3 (Architecture & Implementation): Cheap Decision / Routing Model Fallback (Units, Calculators & Other Routing Points)
- **User Proposal:** Use an LLM fallback to interpret novel/messy units and select the correct deterministic calculator/conversion path when deterministic unit routing fails, powered by a cheap, ultra-fast decision/classifier model (e.g., small fast OpenRouter model or dedicated `DECISION_MODEL_ID` role).
- **Required Approach:** First evaluate the proposal critically (preserving the **Deterministic Divide**: the decision model may only *select* among audited deterministic unit/bridge mappings or emit a structured mapping proposal with confidence/provenance—NEVER execute arithmetic!), map **all other places in the harness where a cheap decision model lowers inference cost** (e.g., document category/family routing, page relevance triage on mega-EPDs, chart-presence verification, Cat. 1 pre-screening to skip full KIE on non-PCF Eco checklists like `SYN-0037`–`0040`, and uncertainty severity triage), recommend specific ultra-cheap decision models on OpenRouter/local, then implement after user alignment.

### Workstream 4 (Audit & Verification): Prompt Caching Verification & Optimization
- **Current Implementation:** `_build_cache_friendly_messages()` in `src/extraction/client.py` places static `SYSTEM_PROMPT + model + profile + skill` in the `system` message (~1,264 tokens) and `{"document": ...}` before `INSTRUCTION:` in the `user` message.
- **Goal:** Empirically verify whether OpenRouter / DeepSeek (and Anthropic/OpenAI/Gemini) are actually returning `cached_tokens > 0` in response `usage` metadata! Inspect what exact payload structure, minimum cacheable token thresholds (e.g. 1,024 / 2,048 tokens), and explicit cache-control headers/blocks (e.g. `cache_control: {"type": "ephemeral"}` on OpenRouter/Anthropic, or `extra_body`) are required, log actual cache-hit rate + token cost telemetry per run into SQLite `runs.summary_json`, and optimize payload structuring accordingly.

### Workstream 5 (Corpus & Realistic Ledger v2): Amend `docs/prompts/agent_corpus_acquisition.md` & Acquire Fresh 40-Doc Corpus + Realistic Ledger
- **Controlling Spec:** `docs/prompts/agent_corpus_acquisition.md` (Stages 0–6, provenance/rights register, SHA-256 manifests, no raw PDFs committed to Git, no gold labels created by acquisition agent).
- **Goal:** First review and amend `docs/prompts/agent_corpus_acquisition.md` with lessons learned from the first 40-doc corpus (e.g., explicit **Cat. 1** intentional malformed/unreconcilable stratum vs. **Cat. 2** calculable stratum design; realistic procurement ledger unit/SKU specifications; avoiding accidental Eco-only checklists unless explicitly designated as Cat. 1 negative controls; verifying native/chart readability), then execute a fresh 40-document EPD + IT PCF/PER acquisition & realistic paired ledger build for the Capstone v3 evaluation run.

---

## 4. Key Codebase File Map for v3

| Subsystem | Primary Files |
| :--- | :--- |
| Rubric, `theta`, Judge & Validators | `src/verification/rubric.py`, `src/verification/judge.py`, `src/verification/validators.py` |
| Pipeline Runner & Concurrency | `src/pipeline/v2_runner.py` |
| Extraction Client, Prompts & Compression | `src/extraction/client.py`, `src/extraction/prompts.py`, `src/extraction/parsers.py`, `src/extraction/grounding.py` |
| Deterministic Calculator & Bridges | `src/calculator/engine.py`, `src/calculator/units.py`, `src/calculator/bridges.py`, `src/calculator/eeio.py` |
| Ingestion & Chart VLM | `src/ingestion/pipeline.py`, `src/ingestion/parsers.py`, `src/store/db.py` |
| Model / Role Config (`.env`) | `src/config.py`, `src/models/config.py` |
| Streamlit Wizard UI | `src/ui/app.py`, `src/ui/tabs/tab1_project.py`, `src/ui/tabs/tab4_run.py`, `src/ui/tabs/tab5_hitl.py`, `src/ui/tabs/tab6_results.py` |
| Corpus Acquisition Instructions | `docs/prompts/agent_corpus_acquisition.md` |
| Architecture & Regression Tests | `tests/arch/test_deterministic_divide.py`, `tests/unit/test_rubric.py`, `tests/unit/test_validators.py`, `tests/integration/test_v2_pipeline.py` |
