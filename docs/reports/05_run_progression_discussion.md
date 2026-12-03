# Iterative Failure Analysis & Run Progression Discussion (Run 1 → Run 2 → Run 3)

*Empirical error analysis grounded strictly in `scope3_v4.db` (9 completed tier runs across 30 locked PCFBench Task 7 EPDs), regenerated run-scoped reports (`report_run1/`, `report_run2/`, `report_run3/`), and repository Git history (`0588047`, `c118a4b`, `9019a06`, `4346226`, `4d1f22f`, `68b706e`).*

---

## 1. Executive Synthesis & Experimental Controls

Across three controlled benchmark iterations on the locked 30-document `capstone_v4` corpus (7 product families, 4 ledger unit-complexity classes, `$721,541.00` synthetic procurement spend across 13 USEEIO v2.0.1-411 sectors), iterative failure-driven engineering transformed both reliability and cost-efficiency under the **Deterministic Divide** architecture:

- **Frontier (`google/gemini-4-argon:floor`)** climbed from **80.0% → 90.0% → 93.3%** Straight-Through Processing (STP, `24/30 → 27/30 → 28/30` provenance-verified calculations) and **83.3% → 96.7% → 96.7%** official PCFBench Full-Corpus `Within 2×` (`100.0%` `Within 5×`, unsnapped `Median |RE| = 0.27%`) at flat inference cost (`$1.43–$1.45`). Its sole two residual HITL blocks (`V4-0012`, `V4-0013`) are **legitimately ambiguous multi-variant food EPDs** where failing closed is the intended governance outcome.
- **Budget (`mistral-small-3.2-24b` → `qwen/qwen3.5-flash-02-23:floor`)** achieved the largest Pareto breakthrough: STP more than doubled from **43.3% → 70.0% → 90.0%** (`13/30 → 21/30 → 27/30`), extraction micro-F1 rose from **0.3696 → 0.7115 → 0.7500**, and official PCFBench Full-Corpus `Within 2×` climbed from **46.7% → 73.3% → 83.3%** (`Median |RE| = 0.17%`) at **$0.1688** total run cost — **8.6× cheaper** than Frontier (`$0.0063` vs. `$0.0516` per verified calculation).
- **Mid (`deepseek/deepseek-v4.1-flash-1017:floor`)** exhibited an instructive **V-shaped regression and partial recovery** (**53.3% → 36.7% → 53.3%** STP; **60.0% → 40.0% → 53.3%** Full-Corpus `Within 2×`). Forensic replay proved that Run 2's regression was an unintended side-effect of applying a uniform `max_tokens=8192` + `reasoning.effort="low"` policy to a verbose reasoning model (`MAX_TOKENS_TRUNCATION` spiked `0 → 10`), while Run 3's persistent `10/30` empty-skeleton ceiling isolated a deeper upstream host/tool-calling reliability limit (`Alibaba` / `Wafer` `:floor` endpoints) beyond pure token-budget tuning.

All nine runs operated under identical Deterministic Divide invariants: zero LLM arithmetic, immutable SQLite audit trails (`scope3_v4.db`), identical deterministic rubric judging (`θ = 0.90`), and retroactive official PCFBench Task 7 scoring (`watershed-climate/pcfbench/scoring/epd.py`, commit `68b706e`) computed over **raw, unsnapped** deterministic `kg_CO2e/kg` outputs.

| Benchmark | Frontier Run ID | Mid Run ID | Budget Run ID | Key Engineering State (Git SHA) |
|---|---|---|---|---|
| **Run 1** | `run-20261129185558-362e4c` | `run-20261129190230-bc7535` | `run-20261129190915-77fb13` | Baseline locked `capstone_v4` (`16a0c44`, `6d3142d`); `max_tokens=8192`, no raster-table VLM, Mistral budget |
| **Run 2** | `run-20261129235256-4be4c5` | `run-20261130000232-066bba` | `run-20261130000534-0b984a` | Raster-table VLM fallback, `Core A2` & subscript alias fixes, OpenRouter reasoning cap (`0588047`, `c118a4b`), Qwen 3.5 Flash budget swap (`9019a06`) |
| **Run 3** | `run-20261130011153-1ca84c` | `run-20261130011924-e167ab` | `run-20261130012451-1c7abf` | `max_tokens=16384`, DeepSeek uncapped default, audited self-healing retry loop, NIST US `short_ton` (`4d1f22f`) |

---

## 2. Cross-Run Quantitative Progression

![Run 1 to Run 3 Progression Across Model Tiers](artifacts/run_progression_trends.png)

### Table 1 — End-to-End Accuracy, Official PCFBench (`epd.py`), Governance, and Cost Trajectory

| Run | Tier | Model | STP Calc | Micro F1 | Exact GWP | All Cov | Median \|RE\| | Mean RE | Within 2× (`epd.py`) | Full-Corpus Within 2× | Within 5× (`epd.py`) | Verified Within 2× | Self-Healed | Cost (USD) | $/Verified |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **R1** | Frontier | `gemini-4-argon` | 24/30 (80.0%) | 0.7500 | 16/30 | 26/30 | 0.14% | +4.99% | 96.2% | 83.3% | 100.0% | 95.8% | 0/0 | $1.4277 | $0.0595 |
| **R2** | Frontier | `gemini-4-argon` | 27/30 (90.0%) | 0.7833 | 17/30 | 30/30 | 0.27% | +2.02% | 96.7% | 96.7% | 100.0% | 96.3% | 0/0 | $1.4457 | $0.0535 |
| **R3** | Frontier | `gemini-4-argon` | **28/30 (93.3%)** | **0.7833** | **17/30** | **30/30** | **0.27%** | **+2.02%** | **96.7%** | **96.7%** | **100.0%** | **96.4%** | 0/0 | $1.4440 | **$0.0516** |
| **R1** | Mid | `deepseek-v4.1-flash` | 16/30 (53.3%) | 0.6327 | 12/30 | 19/30 | 0.15% | +7.29% | 94.7% | 60.0% | 100.0% | 93.8% | 0/0 | $0.2082 | $0.0130 |
| **R2** | Mid | `deepseek-v4.1-flash` | 11/30 (36.7%) | 0.4524 | 7/30 | 12/30 | 0.21% | -9.35% | 100.0%* | 40.0% | 100.0% | 100.0%* | 0/0 | $0.0863 | $0.0078 |
| **R3** | Mid | `deepseek-v4.1-flash` | 16/30 (53.3%) | 0.5532 | 9/30 | 17/30 | 0.38% | +7.74% | 94.1% | 53.3% | 100.0% | 93.8% | 4/18 | $0.2413 | $0.0151 |
| **R1** | Budget | `mistral-small-3.2-24b` | 13/30 (43.3%) | 0.3696 | 2/30 | 15/30 | 5.62% | -4.15% | 93.3% | 46.7% | 93.3% | 92.3% | 0/0 | $0.0618 | $0.0048 |
| **R2** | Budget | `qwen3.5-flash-02-23` | 21/30 (70.0%) | 0.7115 | 15/30 | 22/30 | 0.04% | -1.26% | 100.0% | 73.3% | 100.0% | 100.0% | 0/0 | $0.0872 | $0.0042 |
| **R3** | Budget | `qwen3.5-flash-02-23` | **27/30 (90.0%)** | **0.7500** | **16/30** | **29/30** | **0.17%** | **+2.36%** | **86.2%** | **83.3%** | **96.6%** | **85.2%** | **3/3** | **$0.1688** | **$0.0063** |

*\*Abstention-inflation artifact: Run 2 Mid scored `100.0%` under evaluated-only `epd.py` solely because 18/30 harder EPDs abstained (`None`), while Full-Corpus `Within 2×` plunged to `40.0%`.*

### Table 2 — Cross-Run HITL Escalation Taxonomy Shift (Primary Mutually Exclusive Failure Bucket)

| Failure Bucket | Frontier R1 → R2 → R3 | Mid R1 → R2 → R3 | Budget R1 → R2 → R3 | Primary Resolution Mechanism |
|---|---:|---:|---:|---|
| `OMITTED_OR_RASTER_TABLE` | 4 → **0** → **0** | 3 → **0** → **0** | 0 → 0 → 0 | Selective VLM raster-table transcription (`0588047`) |
| `NO_TOOL_CALLS` | 0 → 0 → 0 | 0 → 0 → 0 | 9 → **0** → **0** | Budget swap: Mistral 3.2 → Qwen 3.5 Flash (`9019a06`) |
| `MAX_TOKENS_TRUNCATION` | 0 → 0 → 0 | 0 → **10** → **0** | 1 → **7** → **0** | `max_tokens=16384` + self-healing `32768` (`4d1f22f`) |
| `MISSING_UNIT_BRIDGE` | 0 → 1 → **0** | 2 → 1 → **0** | 0 → 1 → **0** | CO₂e subscript aliases (`0588047`) + NIST `short_ton` (`4d1f22f`) |
| `CITATION_GROUNDING` | 0 → 0 → 0 | 0 → 1 → **0** | 2 → 1 → **0** | Budget swap + higher output headroom (`4d1f22f`) |
| `EMPTY_OR_REASONING_STARVATION` | 0 → 0 → 0 | 7 → 4 → **10** | 1 → 0 → 0 | **Residual Mid bottleneck** (upstream host tool-calling floor) |
| `AMBIGUOUS_VARIANT` | 2 → 2 → **2** | 0 → 0 → 0 | 2 → 0 → **2** | **Intended governance hold** (multi-variant EPDs) |
| `OTHER` | 0 → 0 → 0 | 2 → 3 → **4** | 2 → 0 → 1 | Residual Mid metadata/schema drops (`V4-0027` title) & Budget `A1-A4` (`V4-0025`) |
| **Total HITL Escalations** | **6 → 3 → 2** | **14 → 19 → 14** | **17 → 9 → 3** | **Total across 90 tier-items: 37 → 31 → 19 (-48.6%)** |

---

## 3. Causal Map of Failure Modes, Engineering Patches, and Empirical Outcomes

```mermaid
flowchart TD
    R1["Run 1 Baseline<br/>Frontier 80% | Mid 53% | Budget 43% STP"]

    F1["4 Raster-Table EPDs<br/>(V4-0001, 0003, 0018, 0023)"]
    F2["Mistral Tool-Call Collapse<br/>(9 NO_TOOL_CALLS, 2213s)"]
    F3["Unit & Module Bugs<br/>('kg CO eq 2', 'Core A2')"]
    F4["DeepSeek Reasoning Burn<br/>(221k reasoning tokens, 7 empty)"]

    P1["Commit 0588047<br/>Selective VLM Table Fallback"]
    P2["Budget Model Swap<br/>Qwen 3.5 Flash (9019a06)"]
    P3["Commit 0588047<br/>Subscript Aliases + Core A2 Priority"]
    P4["Commits 0588047 & c118a4b<br/>reasoning.effort='low' + max_tokens=8192"]

    R2["Run 2 Intermediate<br/>Frontier 90% | Mid 37% ↓ | Budget 70% ↑"]

    F5["17 Truncations at 8192 cap<br/>(Mid: 10, Budget: 7)"]
    F6["Unknown Unit 'short ton'<br/>(V4-0023 blocked across ALL 3 tiers)"]

    P5["Commit 4d1f22f<br/>max_tokens=16384 + Uncap DeepSeek<br/>+ Audited Self-Healing Loop"]
    P6["Commit 4d1f22f<br/>NIST short_ton (907.18474 kg)"]

    R3["Run 3 Final<br/>Frontier 93% | Mid 53% ↑ | Budget 90% ↑"]

    RES1["Frontier Residual (2 HITL):<br/>Intended AMBIGUOUS_VARIANT holds"]
    RES2["Mid Residual (14 HITL):<br/>10 Empty Skeletons on Alibaba/Wafer"]
    RES3["Budget Unlocked Hard EPDs:<br/>3 Resolver Edge Cases (V4-0001, 0010, 0015)"]

    R1 --> F1 & F2 & F3 & F4
    F1 --> P1 --> R2
    F2 --> P2 --> R2
    F3 --> P3 --> R2
    F4 --> P4 --> R2

    R2 --> F5 & F6
    F5 --> P5 --> R3
    F6 --> P6 --> R3

    R3 --> RES1 & RES2 & RES3
```

---

## 4. Phase I Analysis: Run 1 Failures → Run 2 Interventions & Mid-Tier Regression

### 4.1 What Failed in Run 1
Run 1 exposed four orthogonal failure mechanisms across 37 total HITL escalations:

1. **Image-embedded GWP result tables (`OMITTED_OR_RASTER_TABLE` — 4 Frontier, 3 Mid):** Four supplier EPDs (`V4-0001` `epd13453`, `V4-0003` `epd13452`, `V4-0018` `epd18186`, `V4-0023` `epd7644`) rendered their primary environmental impact tables as raster images rather than native PDF text. Because `PyMuPDF` extracted zero numeric GWP cells from those pages, `_select_relevant_pages()` dropped pages 6 and 10 entirely. Notably, Frontier correctly diagnosed the omitted tables via explicit `MISSING_SOURCE_CITATION` uncertainties (refusing to hallucinate numbers), confirming provenance-gated fail-closed integrity.
2. **Budget-tier tool-calling fragility (`NO_TOOL_CALLS` — 9 Budget):** `mistralai/mistral-small-3.2-24b-instruct:floor` failed to emit valid `instructor` tool-call JSON on 9/30 documents, reached `0%` prompt cache reuse, required `2,212.6s` (36.9 minutes) to process 30 PDFs, and achieved only `2/30` exact GWP matches (`F1 = 0.3696`, `Median |RE| = 5.62%`).
3. **Deterministic unit & module tokenization edge cases (`MISSING_UNIT_BRIDGE` — 2 Mid):** On `V4-0012` (`epd5907`) and `V4-0020` (`epd9178`), PDF text extraction split subscript `CO₂` across whitespace, yielding `'kg CO eq 2'` and `'kg CO eq. 2'`. Mid extracted exact ground-truth numbers (`1.441` and `7.17`), yet `units.py` rejected the unrecognized string alias — producing 2 false-alarm HITL blocks. Simultaneously, `_classify_module_text()` matched generic `'core'` before explicit EN 15804 module tokens (`'A2'`), causing combined headers like `'Core A2'` to collide with `A3`.
4. **Mid-tier reasoning token burn (`EMPTY_OR_REASONING_STARVATION` — 7 Mid):** `deepseek-v4.1-flash-1017` consumed `220,751` reasoning tokens (`60.8%` of all completion tokens) in Run 1, emitting empty skeletons (`lifecycle_values=[]`, `citations=[]`) on 7 documents (`V4-0005`, `V4-0009`, `V4-0015`, `V4-0017`, `V4-0022`, `V4-0025`, `V4-0030`).

### 4.2 Run 2 Interventions (`0588047`, `c118a4b`, `9019a06`) and Positive Gains
Commit `0588047` wired selective VLM table transcription (`needs_vision_table_fallback()` + `transcribe_image_tables_with_vlm()`, cached persistently in SQLite `provenance.vision_table_vlm_enriched`) strictly when native text parsing found zero numeric GWP tables, unconditionally retained VLM-transcribed pages during page pruning, prioritized explicit `A1`/`A2`/`A3` tokens ahead of generic `Core`/`Upstream`, and normalized broken `CO₂e` subscript aliases in `src/calculator/units.py`. Concurrently, Budget switched to `qwen/qwen3.5-flash-02-23:floor` (`9019a06`).

The gains on Frontier and Budget were immediate and decisive:
- **100% raster-table recovery:** All 4 raster-table EPDs (`V4-0001` p.10, `V4-0003` p.10, `V4-0018` p.6, `V4-0023` p.6) were transcribed once into cached `derived_tables` and immediately resolved across tiers. Frontier coverage reached **30/30 (100.0%)**, eliminating all `OMITTED_OR_RASTER_TABLE` failures (`4 → 0`), pushing STP to **90.0% (`27/30`)** and Full-Corpus `Within 2×` from **83.3% → 96.7%**.
- **Unit alias repair verified:** `V4-0020` (`epd9178`) transitioned from `BLOCKED (Unknown unit alias: 'kg CO eq. 2')` in Run 1 to `AUTO_PASSED / MATCH (7.17)` on Mid in Run 2 and Run 3.
- **Budget tier transformation:** Replacing Mistral 3.2 with Qwen 3.5 Flash eliminated all 9 `NO_TOOL_CALLS` crashes (`9 → 0`), lifted Budget STP **+26.7 pp (`43.3% → 70.0%`)**, nearly doubled F1 (`0.3696 → 0.7115`), cut `Median |RE|` by **131×** (`5.62% → 0.04%`), increased Full-Corpus `Within 2×` **+26.6 pp (`46.7% → 73.3%`)**, and reduced wall-clock runtime **6.3×** (`2212.6s → 352.5s`) for `$0.0872`.

### 4.3 Diagnosing the Run 2 Mid-Tier Regression (`16/30 → 11/30` STP)
Despite recovering the 4 VLM tables, Mid-tier (`deepseek-v4.1-flash-1017`) suffered a sharp **-16.7 pp STP regression (`53.3% → 36.7%`)** and **-20.0 pp Full-Corpus `Within 2×` drop (`60.0% → 40.0%`)**, while Budget also hit **7** truncations (`V4-0004`, `V4-0010`, `V4-0012`, `V4-0013`, `V4-0015`, `V4-0017`, `V4-0030`).

SQLite audit trails traced this regression to two interacting root causes:
1. **`max_tokens=8192` + `reasoning.effort="low"` token-budget starvation:** Commit `0588047` attempted to curb Run 1's reasoning burn by injecting `reasoning: {effort: "low"}` for DeepSeek/Qwen while retaining a `max_tokens=8192` completion ceiling. On OpenRouter's `Wafer` and `Alibaba` hosts serving DeepSeek V4.1-Flash, total completion tokens (`reasoning + structured tool-call JSON`) share `max_tokens`. Ten previously solvable multi-stage EPDs (`V4-0002`, `V4-0005`, `V4-0006`, `V4-0008`, `V4-0010`, `V4-0012`, `V4-0013`, `V4-0014`, `V4-0015`, `V4-0025`) exceeded `8192` tokens mid-JSON, raising hard `MAX_TOKENS_TRUNCATION` exceptions (`0 → 10` on Mid; `1 → 7` on Budget).
2. **A hidden evaluation hazard — Abstention Inflation:** Paradoxically, Run 2 Mid's *evaluated-only* PCFBench `Within 2× (epd.py)` jumped from `94.7% → 100.0%` precisely *because* its 18 failed/truncated documents became `None` and were excluded from `epd.py`'s denominator. This empirical artifact directly motivated pairing upstream `epd.py` metrics with explicit Coverage (`12/30`) and Full-Corpus `Within 2×` (`40.0%`) in commit `68b706e`.

---

## 5. Phase II Analysis: Run 2 → Run 3 Interventions (`4d1f22f`)

### 5.1 Raising Output Headroom, Audited Self-Healing, and NIST Short Ton
Commit `4d1f22f` addressed both Run 2 bottlenecks without altering prompts or relaxing Deterministic Divide guardrails:
1. **Default `max_tokens` raised `8192 → 16384`** and DeepSeek removed from the default `reasoning.effort="low"` cap.
2. **Audited, bounded self-healing retry loop (`v2_runner.py`):** Triggered strictly on infrastructure/budget failures (`max_tokens_truncation` → escalates `max_tokens` to `32768`; `reasoning_starvation` / `empty_skeleton` → escalates to `24576` and toggles reasoning parameters), capped at 2 retries, persisted verbatim in `extractions.provenance.self_healing_events`, and **hard-blocked from retrying explicit epistemic uncertainties** (e.g., `AMBIGUOUS_VARIANT`, `MISSING_SOURCE_CITATION`) so the loop can never badger a model into hallucinating past a legitimate HITL gate.
3. **NIST US `short_ton` support (`units.py` & `decision_router.py`):** Added exact `short_ton = 907.18474 kg` (`2000 lb`) mapping. In Run 2, once VLM transcription unlocked `V4-0023` (`epd7644`, aluminium billet), all three tiers extracted the identical value (`11.104 kg_CO2e/kg`) and were **simultaneously blocked** by `Unknown unit alias: 'short ton'` on the procurement ledger line (which also escaped the Decision Router because `short ton` was absent from `_KNOWN_UNITS`). Adding `short_ton` immediately resolved `V4-0023` across **Frontier, Mid, and Budget** in Run 3 (`3/3` tiers `AUTO_PASSED`), bringing Frontier to **28/30 (93.3%) STP** and eliminating `MISSING_UNIT_BRIDGE` globally (`3 → 0` across all tiers).

### 5.2 Run 3 Impact Across Tiers
- **Zero terminal truncations corpus-wide:** `MAX_TOKENS_TRUNCATION` fell from **17** in Run 2 (`10` Mid, `7` Budget) to **0** across all 90 tier-documents in Run 3.
- **Budget (`qwen3.5-flash`) achieves near-Frontier throughput at 1/9th the cost:** Raising `max_tokens` to `16384` resolved 4 of Qwen's 7 Run 2 truncations on attempt 1, while the self-healing loop fired on the remaining 3 (`V4-0006`, `V4-0015`, `V4-0029`) and recovered **3/3 (100%)** at `max_tokens=32768`. Budget STP surged from **70.0% → 90.0% (`27/30`)**, coverage hit **29/30 (96.7%)**, Full-Corpus `Within 2×` rose from **73.3% → 83.3% (`25/30`)**, and total cost remained just **$0.1688** (`8.6×` below Frontier).
- **Mid (`deepseek-v4.1-flash`) recovers its Run 1 baseline but hits a structural host ceiling:** Self-healing fired on **18/30** documents (`reasoning_starvation: 18`, `empty_skeleton: 10`, `max_tokens_truncation: 5`) and recovered **4/18** (`V4-0002`, `V4-0004`, `V4-0006`, `V4-0010`), restoring Mid STP from `11/30 → 16/30 (53.3%)` and Full-Corpus `Within 2×` from `40.0% → 53.3%`, while spending `281,347` reasoning tokens (`$0.2413`, now *more expensive* than Qwen Budget at `$0.1688` despite lower STP and lower F1!).

---

## 6. Deep-Dive Forensic Case Studies

### 6.1 Why Qwen Budget's Evaluated-Only `Within 2×` Shifted `100.0% → 86.2%` While Full-Corpus `Within 2×` Improved `73.3% → 83.3%`
At first glance, Budget's `epd.py` `Within 2×` moving from `100.0%` (`22/22`) in Run 2 to `86.2%` (`25/29`) in Run 3 looks like an accuracy regression. Item-level SQLite inspection reveals the opposite: Budget gained **+3 net `Within 2×` items** (`22 → 25`, lifting Full-Corpus `Within 2×` by **+10.0 pp**), while unlocking **7 harder EPDs** that had truncated in Run 2 exposed **4 specific `>2×` items** — three of which are actually **deterministic post-processing edge cases** rather than LLM hallucinations:

| Item ID | EPD & Category | Gold (`kg_CO2e/kg`) | Qwen R2 → R3 (Frontier R3) | Run 3 Rel. Error | Verified Forensic Root Cause from SQLite Payload |
|---|---|---:|---|---:|---|
| **`V4-0004`** | `epd6255` (`chemical`) | `1.30` | `TRUNC (MISS)` → **`3.102`** (Frontier: `3.102`) | `+138.6%` | **Live-EPD / biogenic divergence (not a Qwen error):** Once unlocked from Run 2 truncation, Qwen converged identically with Frontier & Mid on `GWP-fossil = Upstream 2.93 + Core 0.172 = 3.102` (while `GWP-total` is `0.165` due to `-0.00896` biogenic uptake). |
| **`V4-0015`** | `epd17278` (`metal_mineral`) | `1.07` | `TRUNC (MISS)` → **`0.0413`** (Frontier: `1.1188`) | `-96.1%` *(sole `>5×`)* | **Partial-quarantine indicator trap:** Qwen self-healed at `32768` and accurately extracted all 6 `GWP_total` stages summing to **`1.127 kg_CO2e/kg`** (`+5.3%` error!). However, citation quarantine dropped its `GWP-fossil` `A1` claims, leaving a single surviving `GWP-fossil` `A2` claim (`0.0413`). Because `resolve_kgco2e_per_kg()` strictly prioritized `GWP-fossil` over `GWP-total` without checking for partial-stage quarantine, Python selected `0.0413` instead of intact `1.127`. |
| **`V4-0010`** | `epd1040` (`food_beverages`) | `1.40` | `TRUNC (MISS)` → **`3.40`** (Frontier: `2.0745`) | `+142.9%` | **Out-of-gate `TOTALE` leak in food biogenic guard:** On a heavily OCR-garbled Italian yogurt table (`'Componenti per il riusToO (TgA)LE'`), Qwen extracted `GWP-fossil` (`0.71 + 0.23 = 0.94`, within 2×!) plus `GWP-total` (`module_raw='TOTALE'`, `module_canonical='A1-A5'`, `3.4`). Because `_classify_module_text` inspected `module_raw` (`TOTALE` → `TOTAL_ALL_STAGES`) before checking `module_canonical` (`A1-A5` → `OUT_OF_GATE`), `prefer_total_if_high_biogenic` switched from `0.94` to `3.4`. |
| **`V4-0001`** | `epd13453` (`chemical`, VLM) | `0.50` | `0.4485` → **`0.217`** (Frontier: `0.2794`) | `-56.6%` | **`A1-A2` short-circuit in module classifier:** Qwen extracted both `UP.` (`0.217`) and `CORE` (`0.0624`) but tagged `UP.` with `module_canonical='A1-A2'` and generic indicator `'GWP'`. `_classify_module_text()` mapped `'A1-A2'` → `'A1-A3'`, short-circuiting summation before adding `CORE (0.0624)` and nudging `-44.1%` (within 2×) to `-56.6%` (just past the symmetric `-50%` lower 2× bound). |

### 6.2 Residual Failures in Run 3 Across All Tiers
1. **Frontier's 2 Remaining HITL Items (`V4-0012` `epd5907` & `V4-0013` `epd4252`) — Governance Working as Designed:** Both documents are multi-variant Italian food EPDs reporting complete disaggregated A1–A3 tables for multiple retail formats (`330 g` vs. `630 g` biscuit packs on `V4-0012`; multiple poultry packaging formats on `V4-0013`) where the procurement ledger does not specify which SKU variant was purchased. Frontier emitted explicit `AMBIGUOUS_VARIANT` uncertainties across all 3 runs (`R1 = R2 = R3`), and Qwen independently flagged `V4-0012` in Run 3. Treating these 2 escalations as *correct governance holds* rather than errors means Frontier achieved **100% (`28/28`) STP on all unambiguous EPDs** in the corpus.
2. **Frontier's 1 `>2×` Outlier (`V4-0004` `epd6255`) — Convergent Extraction vs. Static Benchmark Drift:** All three tiers extracted the exact same deterministic value (`3.102 kg_CO2e/kg`) on `V4-0004` (`+138.6%` vs. gold `1.3`), and similarly converged identically on `V4-0023` (`11.104` vs. gold `15.0`, `-26.0%`), `V4-0027` (`2.35` vs. `2.89`, `-18.7%`), and `V4-0028` (`2.04` vs. `2.677`, `-23.8%`). Keeping static HuggingFace PCFBench ground truth frozen preserves external comparability while illustrating live third-party EPD revision drift (`:003` registry updates vs. benchmark snapshot).
3. **Mid-Tier's Persistent `14/30` HITL Ceiling (`deepseek-v4.1-flash-1017:floor`) — Upstream Host Tool-Calling Floor:** Even with `max_tokens=24576–32768` and reasoning-effort escalation, DeepSeek returned completely empty payloads (`du=[]`, `lv=[]`, `unc=[]`) on 10 documents in Run 3 — including non-deterministic regressions on `V4-0016`, `V4-0022`, and `V4-0029` that had passed in Run 2 — and omitted `report_title` despite extracting all 3 exact GWP indicators (`2.27`, `2.35`, `2.36`) on `V4-0027`. Because both Run 2 and Run 3 routed through OpenRouter `:floor` hosts (`Alibaba`, `Wafer`), this failure mode reflects **host-level structured tool-calling instability** rather than prompt or token-budget insufficiency.

---

## 7. Implications for the Deterministic Divide & Prioritized Next Steps

### 7.1 Architectural Takeaways
1. **Prompt/Parser Engineering Beats Brute-Force Model Scaling:** Four surgical, fully deterministic fixes (selective VLM table caching, `CO₂e` subscript normalization, NIST `short_ton`, and bounded self-healing) lifted **Budget Qwen 3.5 Flash** (`$0.17`) above **Run 1 Frontier Gemini 4 Argon** (`$1.43`) on STP (`90.0%` vs. `80.0%`), equaled it on F1 (`0.7500`), and matched it on Full-Corpus PCFBench `Within 2×` (`83.3%` vs. `83.3%`) — at **8.5× lower inference cost**.
2. **Matched-Scope Scope 3 GHG Materiality Converges Once Coverage Exceeds 90%:** In Run 1 and Run 2, low-coverage tiers produced erratic matched-scope GHG shifts (`Mid -46.3%` in R1 → `+18.8%` in R2) due to selection bias over whichever subset happened to pass. By Run 3, once Frontier (`28/30`) and Budget (`27/30`) reached ≥90% verified coverage, their matched-scope supplier-vs-USEEIO GHG materiality shifts converged tightly (**Frontier `+5.38%`, Hybrid Portfolio `760.40 tCO2e`** vs. **Budget `+7.36%`, Hybrid Portfolio `772.82 tCO2e`** — a `1.6%` portfolio-level spread despite an `8.6×` cost ratio).
3. **Evaluation Integrity Requires Paired Denominators:** Official `epd.py` metrics are essential for external comparability with Watershed-Climate's PCFBench leaderboard, but Run 2 Mid (`100.0%` evaluated-only vs. `40.0%` full-corpus) and Run 3 Budget (`86.2%` evaluated-only vs. `83.3%` full-corpus) prove that evaluated-only rates must **always** be paired with explicit Coverage, Full-Corpus `Within 2×`, and `Verified (Auto-Passed)` release accuracy.

### 7.2 Three Zero-LLM-Cost Deterministic Hardening Patches for v4.1
Forensic replay of Run 3 immediately surfaces four concrete, high-ROI improvements for a follow-on v4.1 iteration:
1. **Partial-quarantine indicator fallback (`src/evaluation/pcfbench_cv.py`):** When `LIFECYCLE_CLAIM_QUARANTINED` drops `A1` or `A3` from the preferred indicator (`GWP-fossil`), automatically fall back to an intact `A1+A2+A3` indicator (`GWP-total`) or escalate to HITL rather than releasing an `A2`-only fragment (directly fixes Qwen `V4-0015`: `0.0413 → 1.127 kg_CO2e/kg`, lifting Budget `Within 5×` back to `100.0%`).
2. **Strict out-of-gate `module_canonical` check (`src/evaluation/pcfbench_cv.py`):** Reject `OUT_OF_GATE` tokens (`A4`, `A5`, `B1–B7`, `C1–C4`, `D`) in *either* `module_raw` or `module_canonical` before `TOTAL_ALL_STAGES` fallback (directly fixes Qwen `V4-0010`: `3.4 → 0.94 kg_CO2e/kg`, inside `Within 2×`).
3. **Map `'A1-A2'` separately from `'A1-A3'` (`src/evaluation/pcfbench_cv.py`):** Treat `'A1-A2'` as a summable upstream bucket rather than a complete `'A1-A3'` cradle-to-gate total so `CORE` (`A3`) is still summed deterministically (directly fixes Qwen `V4-0001`: `0.217 → 0.2794 kg_CO2e/kg`, inside `Within 2×`). Combined, these three deterministic rules would lift **Run 3 Budget (`qwen3.5-flash`) from `83.3%` to `93.3%` Full-Corpus `Within 2×` (`28/30`) with zero additional LLM spend**.
4. **Mid-tier provider pinning or model substitution:** Replace `:floor` routing on `deepseek-v4.1-flash-1017` (which routes to unstable tool-calling hosts `Alibaba`/`Wafer`) with either a pinned high-reliability provider or a non-starving mid-tier candidate (e.g., Gemini Flash / Claude Haiku / GPT-4.1-mini class) to restore a monotonic Budget < Mid < Frontier Pareto curve.
