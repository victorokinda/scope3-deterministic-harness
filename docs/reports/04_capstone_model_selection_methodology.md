# Scope 3 Deterministic Divide Harness — Model Selection & Tiering Methodology

**Document Purpose:** Drop-in Methodology Section for the Final Capstone Report  
**Catalog Verification & Smoke-Test Date (UTC):** `2026-11-29`  
**Inference Gateway:** OpenRouter OpenAI-compatible API (`:floor` lowest-cost provider routing)  
**Active Benchmark Corpora:** `scope3_v4.db` (30 locked PCFBench `task7_epd` holdout EPDs) and `scope3_v3.db` (40 fresh multi-operator construction EPD + IT PCF documents)

> **Experimental Control & Integrity Statement:** Within each Capstone 3-tier benchmark run, all deterministic subsystems (PDF parsing, USEEIO spend-baseline calculation, `Decimal` + `Pint` unit conversion, provenance-completeness judging, and 5-fold CV-optimized family skill prompts) and both auxiliary model roles (**Decision Router** and **Vision/VLM**) are held strictly constant. Only the **Key Information Extraction (KIE)** model varies across the Frontier, Mid, and Budget tiers, isolating extraction capability and cost-efficiency cleanly.

---

## 1. Selection Criteria & Multi-Tier Design Philosophy

Evaluating the **Deterministic Divide** architecture requires testing how well deterministic Python calculators and provenance-gated Human-in-the-Loop (HITL) controls compensate for (or expose) capability differences across model price-performance tiers. Rather than picking arbitrary models, all candidate models were screened against **five quantitative and architectural criteria**:

1. **Benchmarked Capability & Price Separation:** Tiers must span distinct orders of magnitude in token cost (~30x input / ~38x output spread between Budget and Frontier) so the Capstone cost-accuracy Pareto frontier tests whether Mid-tier or Budget-tier models paired with deterministic verification can rival Frontier models at a fraction of the cost.
2. **Cross-Vendor Diversity:** The three KIE tiers are drawn from **three distinct model families/vendors** (**Google**, **DeepSeek**, and **Alibaba/Qwen**) to prevent single-vendor prompt or tokenization bias from confounding tier-scaling conclusions.
3. **Strict Structured-Output (`TOOLS`) Compatibility:** Every KIE candidate must support native OpenAI-compatible tool calling (`tools=True`) and `structured_outputs=True` under `instructor` + Pydantic v2 strict schemas (`extra="forbid"`), and must pass a **live 1-EPD pre-flight smoke test** verifying valid cross-array `citation_id` resolution and zero schema drift.
4. **Long-Context & Multilingual Headroom:** Supplier EPDs frequently span 10–30 pages of dense multi-column LCA tables in English, Italian, German, Scandinavian, and Spanish. All selected KIE models provide a **1,000,000+ token context window** (with explicit prompt-cache breakpoints) and native multimodal (`text` + `image`) capability.
5. **Cost-Controlled Production Routing (`:floor`) + Bounded Reasoning Guardrail:** All models use OpenRouter's `:floor` routing suffix to benchmark realistic lowest-cost production inference while logging exact `upstream_provider`, `prompt_tokens`, `cached_tokens`, `reasoning_tokens`, and `cost_usd` per call in SQLite (`llm_usage`). Reasoning-enabled model families (DeepSeek, Qwen3, GPT-5) are bounded to `reasoning: {"effort": "low"}` with `max_tokens=8192` so extended internal chains of thought cannot starve structured JSON tool-call output.

---

## 2. Five-Role Pipeline Model Architecture

```mermaid
flowchart LR
    PDF["Supplier PDF (EPD / PCF)"] --> Parse["Deterministic PyMuPDF Parser"]
    Parse -->|"Raster table or IT pie chart missing text GWP"| VLM["Vision / VLM Role (Fixed Control)<br/>deepseek/deepseek-v4.1-flash-1017:floor"]
    Parse --> KIE
    VLM --> KIE

    subgraph KIE["Varying Experimental Variable: KIE Extraction Tier"]
        F["Frontier Tier<br/>google/gemini-4-argon:floor<br/>$2.00 / $10.00 per 1M"]
        M["Mid Tier (Daily Driver)<br/>deepseek/deepseek-v4.1-flash-1017:floor<br/>$0.15 / $0.60 per 1M"]
        B["Budget Tier<br/>qwen/qwen3.5-flash-02-23:floor<br/>$0.065 / $0.260 per 1M"]
    end

    KIE --> Judge["Deterministic Provenance Judge<br/>(Rubric v2.0.0, Zero LLM)"]
    Judge -->|"Novel ERP unit / EEIO / Dim. Gap"| DR["Decision Router Role (Fixed Control)<br/>qwen/qwen3.7-flash:floor<br/>$0.030 / $0.130 per 1M"]
    Judge -->|"Passed"| Calc["Deterministic Python Engine<br/>(Decimal + Pint, Zero Drift)"]
    DR --> Calc
    Judge -->|"Blocked / Ambiguous"| HITL["HITL Review Queue"]
```

---

## 3. Selected Model Roster & Live OpenRouter Specifications

All pricing, context lengths, input modalities, and parameter capabilities below were verified directly against the live OpenRouter `/api/v1/models` catalog on `2026-11-29`:

| Pipeline Role | Env Variable | Model ID (`:floor` Routing) | Vendor Family | Input ($/1M) | Output ($/1M) | Relative Input Cost | Context | Input Modalities | Tools / Struct Out | Role Rationale |
|---|---|---|---|---:|---:|---:|---:|---|---|---|
| **Frontier KIE** | `FRONTIER_MODEL_ID` | `google/gemini-4-argon:floor` | Google | $2.000 | $10.000 | 30.8x | 1,048k | text, image, file, audio, video | `True` / `True` | Flagship accuracy ceiling; strong multilingual & multi-column EPD reasoning; passed live Instructor `TOOLS` smoke test in 11.5s (`$0.0077`/doc). |
| **Mid-Tier KIE** | `MIDTIER_MODEL_ID` / `SCOPE3_MODEL_ID` | `deepseek/deepseek-v4.1-flash-1017:floor` | DeepSeek | $0.150 | $0.600 | 2.3x | 1,048k | text, image | `True` / `True` | Primary daily-driver baseline used during 5-fold PCFBench CV skill optimization; 13.3x cheaper than Frontier with high prompt-cache hit rates (~63%). |
| **Budget KIE** | `BUDGETTIER_MODEL_ID` | `qwen/qwen3.5-flash-02-23:floor` | Alibaba / Qwen | $0.065 | $0.260 | **1.0x** | 1,000k | text, image, video | `True` / `True` | Ultra-low-cost tier (30.8x cheaper on input than Frontier, 2.3x cheaper than Mid); passed live smoke test on attempt 1 with exact Gold GWP & 4 resolved citations (`$0.0045`/doc). |
| **Decision Router** *(Fixed Control)* | `DECISION_MODEL_ID` | `qwen/qwen3.7-flash:floor` | Alibaba / Qwen | $0.030 | $0.130 | 0.5x | 1,000k | text, image, video | `True` / `False` (JSON mode) | Ultra-cheap, fast classifier held fixed across all tiers for novel ERP unit aliases (`MT`, `short ton`), USEEIO hints, non-PCF prescreening, and dimensional-gap lookups. |
| **Vision / VLM** *(Fixed Control)* | `VISION_MODEL_ID` | `deepseek/deepseek-v4.1-flash-1017:floor` | DeepSeek | $0.150 | $0.600 | 2.3x | 1,048k | text, image | `True` / `True` | Triggered selectively once per cached PDF only when text-layer GWP tables are absent (rasterized EPD tables or IT PCF pie charts); outputs persisted to SQLite so all 3 KIE tiers read identical transcribed tables. |

---

## 4. Empirical Pre-Flight Disqualification Audit

To prevent API incompatibilities or tool-calling defects from confounding capability comparisons, every candidate model underwent live structured-extraction smoke testing (and/or initial benchmark validation) on real supplier EPDs. Four initially considered candidates were empirically disqualified and replaced:

| Disqualified Candidate | Target Tier | Observed Failure Mode | Quantitative Evidence | Methodological Decision |
|---|---|---|---|---|
| `anthropic/claude-sonnet-5.5:floor` | Frontier | Rejected Instructor's forced `tool_choice` parameter when model reasoning mode was active. | 100% request error on live Instructor `TOOLS` smoke test. | Replaced with `google/gemini-4-argon:floor` (passed live smoke test on attempt 1 in 11.5s, `$0.0077`). |
| `mistralai/mistral-small-3.2-24b-instruct:floor` | Budget | Systemic tool-calling noncompliance on OpenRouter's `:floor` (`DeepInfra`) provider — replied in plain conversational prose across all 3 retries instead of invoking the extraction tool schema. | Initial 30-doc `scope3_v4.db` run (`run-20261129190915-77fb13`, `$0.0618`): **9/30 (30%)** hard `No tool calls` crashes, **17/30** HITL flagged, **2/30** exact Gold matches (F1 = `0.3696`). | Replaced with `qwen/qwen3.5-flash-02-23:floor` so Budget results measure genuine model-capacity scaling rather than `:floor` tool-calling noncompliance. |
| `openai/gpt-5-nano:floor` | Budget | Unbounded default reasoning triggered `max_tokens` truncation (142.2s) and `extra_forbidden` schema drift; with `reasoning.effort="low"` latency dropped to 8.7s (`$0.00024`), but dropped cross-array `citation_id` foreign keys on attempt 1. | Live smoke test on `epd14635`: 0/2 clean attempt-1 passes (`citation_id` resolution failure). | Added `"gpt-5"` to `_is_reasoning_model_id` guardrail in `src/extraction/client.py`, but selected `qwen/qwen3.5-flash-02-23:floor` for reliable single-shot citation grounding. |
| `openai/gpt-4.1-nano:floor` | Budget | Fast tool invocation (4.2s, `$0.00148`), but failed strict cross-array `citation_id` foreign-key validation on attempt 1. | Live smoke test on `epd14635`: `all extraction citation IDs must resolve` validation error. | Eliminated in favor of `qwen/qwen3.5-flash-02-23:floor`, which passed attempt 1 cleanly with 4/4 resolved citations and exact Gold match (`1.2 kg_CO2e`). |

> **Methodological Takeaway for Discussion:** Pre-flight smoke testing revealed that in schema-constrained, provenance-audited KIE pipelines, **tool-calling adherence and cross-array citation foreign-key discipline** are primary failure bottlenecks for ultra-small (`nano` / `24B`) models — often more decisive than raw reading comprehension. Documenting both the disqualified models and the reasoning-token starvation fix (`reasoning: {"effort": "low"}` for DeepSeek/Qwen3/GPT-5) demonstrates rigorous experimental hygiene rather than post-hoc cherry-picking.

---

## 5. Experimental Controls & Reproducibility Safeguards

- **Deterministic Decoding & Seed Control:** All KIE calls execute at `temperature = 0` with identical `SYSTEM_PROMPT`, `ExtractionProfile`, and 5-fold CV-optimized family skill contracts (`src/skills/*.v1.json`, pinned by `skill_sha256` in SQLite).
- **Shared Parsed & VLM Cache:** Every PDF is parsed once into SQLite (`documents.parsed_json`), and selective VLM transcription (for raster-table EPDs and IT pie charts) is persisted once to `derived_tables`, guaranteeing all three KIE tiers receive byte-identical structured inputs.
- **Full Cost & Provider Provenance:** Because OpenRouter `:floor` dynamically selects the lowest-cost upstream host at runtime, every API call records `upstream_provider`, `prompt_tokens`, `cached_tokens`, `reasoning_tokens`, `completion_tokens`, and exact billed `cost_usd` inside `extractions.provenance_json` and `runs.summary_json`.
- **Single-Pass Pipeline & Evaluation Alignment:** `run_capstone_benchmark()` scores each tier's exact stored pipeline extractions against SQLite `ground_truth` (zero duplicate LLM calls), guaranteeing 100% consistency between end-to-end supplier-specific emissions totals, HITL escalation rates, and ground-truth Precision / Recall / F1.
