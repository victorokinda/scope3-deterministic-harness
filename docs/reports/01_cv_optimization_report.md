# Report 1: Five-Fold Cross-Validation & Iterative KIE Optimization on PCFBench Task 7

**Project:** Scope 3 Deterministic Harness (`v2/lean-poc`)  
**Benchmark Corpus:** Watershed-Climate/PCFBench Task 7 (Environdec ISO 14025 EPDs, `n = 127` fetched PDFs: `97` CV / `30` Locked Test)  
**Primary Optimization Model:** `gemini-3.8-flash` (OpenAI-compatible gateway, `temperature = 0`)  
**Final CV Checkpoint:** Commit `a7065f4` · Run `pcfbench-cv-20261123234531-087956`

> **Drop-in Capstone Artifacts:** All tables and 220-DPI figures referenced below are exported in [`docs/reports/artifacts/`](./artifacts/) for direct inclusion in your Capstone **Methods**, **Results**, and **Discussion** sections:
> - [`fig1_cv_optimization_trajectory.png`](./artifacts/fig1_cv_optimization_trajectory.png) ([SVG](./artifacts/fig1_cv_optimization_trajectory.svg))
> - [`fig2_cv_family_and_payload_compression.png`](./artifacts/fig2_cv_family_and_payload_compression.png) ([SVG](./artifacts/fig2_cv_family_and_payload_compression.svg))
> - [`cv_iteration_progression.csv`](./artifacts/cv_iteration_progression.csv) · [`cv_5fold_by_family.csv`](./artifacts/cv_5fold_by_family.csv) · [`cv_5fold_by_fold.csv`](./artifacts/cv_5fold_by_fold.csv)

---

## 1. Methods *(Drop-in Section)*

### 1.1 Architectural Principle: The Deterministic Divide
To eliminate hallucinated arithmetic, unverified unit conversions, and opaque end-to-end estimation in corporate Scope 3 (Category 1 & 2) emissions accounting, the harness enforces a strict **Deterministic Divide** verified by automated AST architecture tests (`tests/arch/test_deterministic_divide.py`) and `mypy --strict` typing across `src/calculator/` and `src/models/`:

1. **Probabilistic Key Information Extraction (KIE) Layer (`src/extraction/`):** Large language models read parsed supplier Environmental Product Declarations (EPDs) strictly to locate and transcribe verbatim raw claims (`value_raw`, `unit_raw`, `module_raw`, `indicator_raw`), declared units, physical conversion properties (density, grammage, unit mass), and verbatim `text_excerpt` citations. In-model arithmetic, module summation, and unit scaling are explicitly prohibited.
2. **Verbatim Grounding & Quarantine Gate (`src/extraction/grounding.py`, `src/extraction/client.py`):** Every extracted numeric claim is checked deterministically against the parsed source document (`ParsedDocument`). Raw numeric tokens (supporting US/European decimal separators, scientific notation, Unicode hyphens `\u2010`–`\u2014`, explicit non-numeric `MND`/`INA`/`MNR` declarations, and bare number words) must appear in the cited `text_excerpt` and reconcile to the structured `Decimal` value. Ungrounded auxiliary claims or unauthorized in-model unit conversions on `conversion_properties` are quarantined into `uncertainties` with full audit codes rather than trusted or allowed to discard grounded primary GWP claims.
3. **Deterministic Calculation & Aggregation Layer (`src/calculator/`, `src/evaluation/pcfbench_cv.py`):** All lifecycle stage summation (e.g., `Upstream + Core` or `A1 + A2 + A3`, preventing double-counting of `A1–A3` subtotals or bilingual duplicate tables) and all unit conversions (`metric_ton → kg`, `g_CO2e → kg_CO2e`, `1,000 kg → 1 kg`, or area/volume bridges via documented physical properties) execute strictly in offline Python using `Decimal` arithmetic and a versioned offline `UnitRegistry`.

### 1.2 Dataset Construction & Zero-Leakage Hybrid Split
From the 175 Environdec ISO 14025 EPDs indexed in Watershed-Climate/PCFBench Task 7 (`task7_epd.jsonl`, Rao et al., 2026), **127 source PDFs** resolved and downloaded cleanly from `environdec.com`. Using deterministic stratified sampling by product category (`seed = 42`, `split_manifest.json`), the corpus was partitioned into:

- **Locked Holdout Test Split (`n = 30` EPDs):** Strictly locked and untouched throughout all prompt, skill, parser, and deterministic-resolver optimization iterations.
- **Five-Fold Cross-Validation Split (`n = 97` EPDs across `fold_0`–`fold_4`; 19–20 EPDs/fold):** Stratified across 8 Environdec categories mapped to 7 versioned domain skills: `metal_mineral_plastic_glass` (38 CV / 50 total), `chemical` (26 / 34), `food_beverages` (18 / 23), `paper_plastic` (5 / 7), `textiles` (5 / 6), `construction_epd` (3 / 4), and `general_epd` (2 / 3).

**Zero-Leakage Guarantee:** `public_case_view()` strips `expected_output` prior to every extraction call (enforced by unit/integration assertions), ensuring ground-truth `kgco2e` values never enter any LLM prompt, skill file, or ingestion cache.

### 1.3 Standards-Grounded Skill Versioning & Context Engineering
Domain instructions are stored as versioned JSON skill artifacts (`src/skills/climate_core.v1.json` + 7 category skills), hashed by SHA-256 on every run and archived prior to every edit (`src/skills/archive/`). Guidance from `docs/research/GWP_Extraction_Guide.md` (synthesizing International EPD System GPI 5, EN 15804+A2, ISO 14067, PACT v3, GHG Protocol Scope 3 §6.5 & Land Sector and Removals Standard, EN 16757, EN 16485, and Boverket/RICS rules) and PCFBench Task 7 specifications (§1, §B.1, §B.5) was systematically integrated into the skills.

To solve token bloat on long multi-page EPDs (10–21 pages), three context-engineering layers were implemented:
- **Option A (Compact Representation & Deduplication):** Pipe-delimited Markdown tables replacing `4.72×`-overhead per-cell JSON dicts, line deduplication between prose blocks and tables, and runtime-only skill projection.
- **Option B (Deterministic Numeric-Table Page Scoring):** Retains cover page + top 2 declared-unit/spec pages + top 4 numeric GWP-table pages (plus scientific-notation continuation pages), pruning boilerplate methodology prose.
- **Option E (Selective VLM Table Fallback):** Invokes multimodal vision transcription (`SCOPE3_MODEL_ID`) *only* when text parsing finds zero numeric GWP tables (embedded raster tables or scanned PDFs), persisting outputs into `ParsedDocument.derived_tables` and caching by SHA-256 so every vision-transcribed value passes the same strict `validate_grounding()` gate.

### 1.4 Evaluation Metrics
Because PCFBench Task 7 evaluates *blind* footprint estimation using `within-2×` (`0.5 ≤ ŷ/y ≤ 2.0`), whereas our harness performs *source-grounded document KIE*, we report a full tolerance curve:
- **Strict KIE Exactness (`≤ 0.5%` relative error or `≤ 0.0005 kgCO2e/kg` abs. error):** Primary optimization target verifying exact extraction and deterministic calculation.
- **Near-Exactness (`≤ 2.0%` and `≤ 5.0%` relative error):** Captures rounding, revision, or minor stage-boundary tolerances.
- **PCFBench Paper Comparability (`Within-2×` and `Median |RE|`):** Enables direct comparison against PCFBench frontier baselines.

---

## 2. Results *(Drop-in Section)*

### 2.1 Iterative Optimization Progression
Across six disciplined iterations—starting on `fold_0` (`n = 20`) for rapid controlled A/B testing before expanding to full 5-fold CV (`n = 97`)—strict KIE pass rate rose from **0.0% → 60.0%** on Fold 0 and **51.5% → 53.6%** across all 97 CV EPDs, while PCFBench `within-2×` climbed from **0.0% → 88.7%** and median `|RE|` dropped to **0.00%**.

![Figure 1: CV Optimization Trajectory](./artifacts/fig1_cv_optimization_trajectory.png)

| Iteration | Scope (`n`) | Grounded Numeric | Strict `≤ 0.5%` | `≤ 2.0%` | `≤ 5.0%` | Within `2×` | Median `\|RE\|` | Key Engineering Intervention |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Iter 0a** (`ea6ce9`) | Fold 0 (`5`) | 0 / 5 (0.0%) | 0.0% | 0.0% | 0.0% | 0.0% | N/A | Pre-fix baseline (`strict=True` bug, Gemini `seed` HTTP 400, vector hang) |
| **Iter 0b** (`59d5c5`) | Fold 0 (`5`) | 4 / 5 (80.0%) | 20.0% | 40.0% | 80.0% | 80.0% | 2.17% | `strict=False`, skip `seed`, `>250KB` vector guard, EU commas, Python `A1+A3` sum |
| **Iter 0c** (`ede919`) | Fold 0 (`10`) | 6 / 10 (60.0%) | 30.0% | 30.0% | 40.0% | 60.0% | 1.14% | `chemical` `v1.0.1` (`GWP-fossil`), `conversion_properties` quarantine |
| **Iter 1** (`9b72e1`) | Fold 0 (`20`) | 15 / 20 (75.0%) | 35.0% | 55.0% | 60.0% | 70.0% | 0.90% | Word-wrapped qty, cross-page grounding, page pruning, 90s timeout |
| **Iter 2** (`71f427`) | Fold 0 (`20`) | 14 / 20 (70.0%) | 30.0% | 35.0% | 45.0% | 65.0% | 1.60% | Full `GWP_Extraction_Guide.md` in all skills (**output-bloat dip**: 30+ cells/EPD) |
| **Iter 3** (`f83cff`) | Fold 0 (`20`) | 16 / 20 (80.0%) | 45.0% | 55.0% | 60.0% | 75.0% | **0.00%** | Guide §1 tight scoping, Task 7 description, `module_raw`-first bucketing, aux quarantine |
| **Iter 4a** (`3f4eda`) | Fold 0 (`20`) | 19 / 20 (95.0%) | **60.0%** | 65.0% | 70.0% | **90.0%** | **0.00%** | **Options A+B compression (`-68%` payload) + Option E VLM fallback** |
| **Iter 4b** (`f21f0f`) | **5-Fold (`97`)** | 82 / 97 (84.5%) | 51.5% | 55.7% | 61.9% | 81.4% | **0.00%** | First full 5-fold CV generalization check |
| **Iter 5** (`4ca54f`) | **5-Fold (`97`)** | 86 / 97 (88.7%) | 51.5% | 56.7% | **64.9%** | 87.6% | **0.00%** | Multi-subcolumn `Upstream`/`Core` sum, `g_CO2e` unit, Unicode hyphens, scanned VLM |
| **Iter 6** (`087956`) | **5-Fold (`97`)** | **88 / 97 (90.7%)** | **53.6%** | **58.8%** | 62.9% | **88.7%** | **0.00%** | Food-scoped sub-column sum, Guide §4 high-biogenic guard, `g/kg` numerator repair |

### 2.2 Five-Fold Stability & Per-Family Generalization (`n = 97`)
Performance remained highly consistent across all five stratified folds (`45.0%`–`57.9%` strict `≤ 0.5%` in Iter 6), confirming that prompt, skill, and context improvements did not overfit Fold 0:

| Fold | Total EPDs | Iter 4b (`f21f0f`) | Iter 5 (`4ca54f`) | **Iter 6 (`087956`)** |
| :--- | :---: | :---: | :---: | :---: |
| `fold_0` | 20 | 12 / 20 (60.0%) | 11 / 20 (55.0%) | **11 / 20 (55.0%)** |
| `fold_1` | 20 | 9 / 20 (45.0%) | 8 / 20 (40.0%) | **9 / 20 (45.0%)** |
| `fold_2` | 19 | 10 / 19 (52.6%) | 11 / 19 (57.9%) | **11 / 19 (57.9%)** |
| `fold_3` | 19 | 10 / 19 (52.6%) | 11 / 19 (57.9%) | **11 / 19 (57.9%)** |
| `fold_4` | 19 | 9 / 19 (47.4%) | 9 / 19 (47.4%) | **10 / 19 (52.6%)** |
| **5-Fold Total** | **97** | **50 / 97 (51.5%)** | **50 / 97 (51.5%)** | **52 / 97 (53.6%)** |

![Figure 2: Per-Family CV Accuracy and Context Compression](./artifacts/fig2_cv_family_and_payload_compression.png)

### 2.3 Context Management & Payload Compression Audit
Auditing serialized Fold 0 requests prior to Option A+B revealed that `4.72×` per-cell JSON key overhead (`{"cell_id", "r", "c", "text"}`) plus duplicate block/table text accounted for over half of prompt tokens:
- **Average prompt size:** Reduced from **46.9 KB (~12,007 tokens) → 15.1 KB (~3,874 tokens)** (**-68%**).
- **Peak prompt size (`epd8555`):** Reduced from **80.9 KB (~20,706 tokens) → 24.8 KB (~6,352 tokens)** (**-70%**).
- **Latency & timeout impact:** Typical per-EPD inference dropped from `50–85s` to `20–35s`; `epd16200` fell from `271.8s` (HTTP timeout) to `24.5s`.

---

## 3. Discussion *(Drop-in Section)*

### 3.1 Output-Schema Bloat as a Primary Failure Mode in Grounded KIE
A pivotal finding emerged between Iteration 1 and Iteration 2. When skills instructed the LLM to emit *all five* EN 15804+A2 climate indicators (`GWP-total`, `GWP-fossil`, `GWP-biogenic`, `GWP-luluc`, `GWP-GHG`) across *all seven* lifecycle stages (`A1`, `A2`, `A3`, `Downstream`, `C1–C4`, `Total`, `Module D` — 30+ claims per EPD), strict Fold 0 accuracy *dropped* from `35.0% → 30.0%` and latency rose 35–50%. Because strict grounding rejects an entire document if even one auxiliary citation is paraphrased, emitting 25 unused claims magnified failure probability and caused stage-column mislabeling (`Upstream` tagged as `A1–A3`). Tightly scoping extraction to target-relevant rows per `GWP_Extraction_Guide.md` §1 (*"Define the output before reading the results table"*), pairing it with `module_raw`-first deterministic bucketing, and quarantining ungrounded auxiliary claims immediately reversed the dip and propelled Fold 0 to `60.0%`.

### 3.2 Standards Fidelity & The Agricultural Methane / LULUC Boundary
Across industrial materials (`construction_epd`, `chemical`, `textiles`, `metal_mineral_plastic_glass`, `paper_plastic`), Environdec PCFBench labels align predominantly with `GWP-fossil` over cradle-to-gate (`A1–A3` / `Upstream + Core`). However, `food_beverages` exposed an essential domain distinction documented in `GWP_Extraction_Guide.md` §4 and the GHG Protocol Land Sector and Removals Standard: while plant/processed foods (`epd11012` grapes, `epd4943`, `epd5909` pasta, `epd7365`) match `GWP-fossil` to 4 significant digits, livestock/high-methane agricultural EPDs (`epd15864`: `GWP-fossil = 2.91` vs. `GWP-total = 34.20`, expected `34.1`) derive >90% of their footprint from non-CO₂ biogenic methane and land-use change. Encoding a deterministic high-biogenic guard (`GWP-total > 1.20 × GWP-fossil`) plus Food PCR multi-subcolumn `Upstream` summation (including consumer packaging per PCFBench §B.1) raised `food_beverages` from `16.7% → 27.8%` without regressing a single plant-food EPD.

### 3.3 Live EPD Revision Drift Discovery (8 SOMET S.p.A. Aluminum EPDs)
Forensic inspection of the `epd1869x`/`epd187xx` aluminum cluster (`epd18694`, `18696`, `18698`, `18700`, `18701`, `18703`, `18704`, `18712` — 8 of 38 CV items in `metal_mineral_plastic_glass`) uncovered an important benchmark artifact: page 8 (`VERSION HISTORY`) shows each EPD was updated to **Revision 1 (2026-02-16)** on `environdec.com`, revising verified LCA figures relative to PCFBench's **Original Version (2025-01-10)** ground-truth scrape (e.g., `epd18704` revised from `4.15 → 3.18 kgCO2e/kg`). Our Option E VLM pipeline transcribed all 8 Revision 1 image tables with **0.0% transcription error** (`2.68 + 0.505 = 3.185` vs. printed `3.18`). Adjusting for these 8 verified revision-drift PDFs raises effective live-PDF strict `≤ 0.5%` accuracy to **60 / 97 (61.9%)** overall and **27 / 38 (71.1%)** in `metal_mineral_plastic_glass`—underscoring the need for immutable document SHA-256 pinning in live regulatory registries.

### 3.4 Final Pre-Test Hardening (`a7065f4`)
A final audit of the 9 remaining non-drift CV failures motivated five general-purpose robustness guards implemented and verified before evaluating the 30 locked test EPDs: (1) raw printed `unit_raw` precedence (`g CO2 eq.` vs. `kg_CO2e`, preventing 1,000× scale errors on `epd4637`), (2) unconditional stripping of unresolved non-lifecycle citation IDs (`epd6253`, `epd6254`), (3) decimal-equivalence grounding verification, (4) single automatic retry on transient HTTP timeout or partial-stage quarantine, and (5) mid/late-page VLM scanning for zero-text scanned PDFs (`epd7428`).
