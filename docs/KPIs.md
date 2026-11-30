# KPI & Evaluation Metrics Method Note

**Document ID:** `docs/KPIs.md`  
**Status:** Authoritative Reference — Current `v3` Baseline (aligned with [`docs/09_0.2_As_Built.md`](09_0.2_As_Built.md))  
**Date:** 2026-11-30  
**Purpose:** Formal specification of every Key Performance Indicator (KPI), accuracy score, provenance rubric metric, governance indicator, GHG materiality calculation, and operational efficiency metric used across the Scope 3 Deterministic Divide Harness — including exact mathematical definitions, denominator rules, code locations, edge-case semantics, and hand-verifiable worked examples from `scope3_v4.db` Run 3 (`report_run3`).

---

## Quick-Reference Master KPI Catalog

| Group | Metric / Indicator | Symbol / CSV Column | Scope / Denominator | Primary Implementation |
|---|---|---|---|---|
| **Extraction Accuracy** | Micro Precision, Recall, F1 | $P, R, F_1$ / `overall_f1` | Ground-truth field slots (`values_match` 0.5% tol.) | [`src/evaluation/metrics.py`](../src/evaluation/metrics.py) (`field_metrics`) |
| **Extraction Accuracy** | Exact GWP / Diff / Miss | `exact_gwp_matches`, `gwp_diffs`, `gwp_misses` | Documents with numeric ground truth ($N_{\text{gt}}$) | [`src/evaluation/modes.py`](../src/evaluation/modes.py) |
| **Extraction Accuracy** | Provenance Pass Rate | `provenance_pass_rate` | Ground-truth evaluated documents ($N_{\text{gt}}$) | [`src/pipeline/v2_runner.py`](../src/pipeline/v2_runner.py) (`_check_provenance_completeness`) |
| **PCFBench (`epd.py`)** | Signed Relative Error | $\text{RE}_i$ / `{tier}_rel_err` | Per-item raw **unsnapped** `kg_CO2e/kg` vs. gold | [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) (`score_relative_error`) |
| **PCFBench (`epd.py`)** | Median Absolute Relative Error | $\text{Median } \|\text{RE}\|$ / `pcfbench_*_median_abs_re` | Non-null scored predictions ($N_{\text{scored}}$) | [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) (`run_median_abs_relative_error`) |
| **PCFBench (`epd.py`)** | Signed Mean Relative Error | $\text{Mean RE}$ / `pcfbench_*_mean_re` | Non-null scored predictions ($N_{\text{scored}}$) | [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) (`run_mean_relative_error`) |
| **PCFBench (`epd.py`)** | Symmetric Within 2× / Within 5× | `pcfbench_*_within_2x`, `within_5x` | Non-null scored predictions ($N_{\text{scored}}$) | [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) (`run_within_factor_2`, `_5`) |
| **PCFBench (Extended)** | Coverage & Full-Corpus Within 2× | `pcfbench_*_cov`, `within_2x_full` | Full ground-truth corpus ($N_{\text{total}}$) | [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) (`summarize_pcfbench_scores`) |
| **Provenance Rubric** | Engineering Rubric Score | $\theta$ (`M`, `B`, `F` components) | Weighted 10-criterion `RUBRIC_V2` (`v2.0.0`) | [`src/verification/rubric.py`](../src/verification/rubric.py) (`score_rubric`) |
| **Governance & HITL** | Straight-Through Processing Rate | `stp_rate_pct` | All ledger items in run ($N_{\text{items}}$) | [`src/evaluation/modes.py`](../src/evaluation/modes.py) |
| **Governance & HITL** | HITL Escalation Rate & Safety Precision | `hitl_rate_pct`, `hitl_safety_precision_pct` | All items ($N_{\text{items}}$) / Flagged GT items | [`src/evaluation/modes.py`](../src/evaluation/modes.py) |
| **Governance & HITL** | Self-Healing Recovery | `self_healed_recovered` / `triggered` | Triggered retryable infrastructure failures | [`src/pipeline/v2_runner.py`](../src/pipeline/v2_runner.py), [`modes.py`](../src/evaluation/modes.py) |
| **GHG Materiality** | Matched-Scope Spend vs. Supplier Delta | `matched_delta_t_co2e`, `matched_delta_pct` | Intersection of spend & verified supplier items ($M$) | [`src/evaluation/modes.py`](../src/evaluation/modes.py), [`src/calculator/engine.py`](../src/calculator/engine.py) |
| **GHG Materiality** | Hybrid Portfolio Total & Delta | `hybrid_portfolio_t_co2e`, `hybrid_delta_pct` | Full procurement portfolio (verified + spend fallback) | [`src/evaluation/modes.py`](../src/evaluation/modes.py) |
| **Cost & Efficiency** | Cost/Doc, Cost/Verified, Cache Hit, Latency | `cost_per_doc_usd`, `cost_per_verified_calc_usd`, `cache_hit_rate`, `median_latency_s`, `p90_latency_s` | Billed OpenRouter usage & per-item timings | [`src/pipeline/v2_runner.py`](../src/pipeline/v2_runner.py), [`modes.py`](../src/evaluation/modes.py) |
| **Auxiliary Primitives** | Arithmetic Drift, False Auto-Pass, Effort Reduction, Lineage Completeness | Function-level primitives | Unit/ablation/governance tests | [`src/evaluation/metrics.py`](../src/evaluation/metrics.py) |

---

## 1. Extraction Accuracy KPIs

### 1.1 Field-Level Micro Precision, Recall, and F1 (`field_metrics`)
Implemented in [`src/evaluation/metrics.py`](../src/evaluation/metrics.py) (`field_metrics`) and aggregated across categories in [`src/evaluation/modes.py`](../src/evaluation/modes.py) (`evaluate_skill_against_ground_truth` and `generate_capstone_report_from_runs`).

For every ground-truth document $d$ and every annotated field $k \in \{\text{gwp\_value}, \text{gwp\_unit}, \text{module}, \text{indicator}, \text{declared\_unit}\}$ present in `ground_truth.expected_json`, let $a_j$ be the expected value and $b_j$ be the predicted value across $N_{\text{slots}}$ evaluated field pairs:

$$\text{TP} = \sum_{j=1}^{N_{\text{slots}}} \mathbf{1}[a_j = b_j], \qquad \text{FP} = \sum_{j=1}^{N_{\text{slots}}} \mathbf{1}[a_j \neq b_j \land b_j \neq \text{None}], \qquad \text{FN} = \sum_{j=1}^{N_{\text{slots}}} \mathbf{1}[a_j \neq b_j \land a_j \neq \text{None}]$$

$$P = \frac{\text{TP}}{\text{TP} + \text{FP}}, \qquad R = \frac{\text{TP}}{\text{TP} + \text{FN}}, \qquad F_1 = \frac{2 P R}{P + R}$$

- **Exact `Decimal` arithmetic:** Computed in Python `Decimal` and formatted to 4 decimal places (`"NA"` if denominator is zero or $P + R = 0$).
- **Micro-averaging (`all_categories` / `overall_f1`):** True positives, false positives, and false negatives are summed across all non-empty product categories before computing overall $P, R, F_1$ (micro-averaged, not unweighted macro-averaged, so larger categories weight proportionally to document count).
- **Tolerance snapping for `gwp_value` (`values_match`):** When ground truth specifies `gwp_unit = "kg_CO2e/kg"`, `_extract_normalized_comparable_fields()` runs deterministic `resolve_kgco2e_per_kg()` and checks [`values_match()`](../src/evaluation/pcfbench_cv.py) (`rel_tol = 0.005`, `abs_tol = 0.0005`):

$$\text{values\_match}(\hat{y}, y) \iff \left(\hat{y} = y\right) \;\lor\; \left(|\hat{y} - y| \le 0.0005\right) \;\lor\; \left(y \neq 0 \;\land\; \frac{|\hat{y} - y|}{|y|} \le 0.005\right)$$

  If `values_match` is `True`, the comparable string is snapped to `str(y)` so sub-0.5% rounding differences (e.g., `3.266` vs. `3.27`) count as `TP` in discrete string-equality `F1`. **Important:** This snapping is strictly confined to discrete `F1` and `Exact GWP` counting and is **never** applied to official PCFBench `epd.py` relative-error scoring (Section 2).
- **Why $P = R = F_1$ when `gwp_misses == 0`:** Whenever every ground-truth slot receives a non-`None` prediction, each mismatch increments both `FP` (wrong non-null prediction) and `FN` (missed non-null target), making $\text{FP} = \text{FN}$ and therefore $P = R = F_1$.
- **Worked Example (Run 3 Frontier, `scope3_v4.db`):** Each of the 30 PCFBench ground-truth records annotates 2 fields (`gwp_value`, `gwp_unit`), giving $N_{\text{slots}} = 60$. Frontier predicted all 30 units accurately (`30 TP`) and matched `17/30` GWP values within 0.5% tolerance (`17 TP`, `13 DIFF`, `0 MISS`), yielding $\text{TP} = 47$, $\text{FP} = 13$, $\text{FN} = 13$:
  $$P = R = F_1 = \frac{47}{47 + 13} = \frac{47}{60} = 0.7833$$

### 1.2 Exact GWP / Diff / Miss Audit & Provenance Pass Rate
- **GWP Match Partition:** Over all $N_{\text{gt}}$ ground-truth documents:
  - `MATCH` (`exact_gwp_matches`): predicted normalized value satisfies `values_match(pred, gold)`.
  - `DIFF` (`gwp_diffs`): non-null numeric prediction produced, but outside 0.5% / 0.0005 tolerance.
  - `MISS` (`gwp_misses`): no numeric GWP prediction extracted (`None`).
- **Provenance Pass Rate (`provenance_pass_rate`):** Fraction `prov_passes / N_gt` of extractions passing `_check_provenance_completeness()` (all citations resolve, required metadata present, valid grounded cradle-to-gate claim).

---

## 2. Official Watershed-Climate PCFBench Task 7 Metrics (`epd.py`)

Implemented verbatim in [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) (`mypy --strict`) following the upstream reference:  
`https://github.com/watershed-climate/pcfbench/blob/main/pcfbench/scoring/epd.py`

### 2.1 Critical Invariant: Raw Unsnapped Predictions
Inside [`src/evaluation/modes.py`](../src/evaluation/modes.py), `_extract_raw_normalized_kgco2e()` extracts the raw `float(norm_val)` directly from `resolve_kgco2e_per_kg()` **without** `values_match()` snapping. Thus a `0.3%` extraction delta (`10.03` vs. `10.0`) yields $\text{RE} = +0.003000$, never `0.000000`.

### 2.2 Verbatim Upstream Formulas (`epd.py`)
For each ground-truth document $i \in \{1, \dots, N\}$ with unsnapped predicted $\hat{y}_i$ and ground-truth $y_i$ (in `kg_CO2e/kg`):

1. **Signed Relative Error (`score_relative_error`):**
   $$\text{RE}_i = \begin{cases} \text{None} & \text{if } \hat{y}_i \text{ is None} \;\lor\; y_i \text{ is None} \;\lor\; y_i = 0 \\ \dfrac{\hat{y}_i - y_i}{y_i} & \text{otherwise} \end{cases}$$

Let $\mathcal{S} = \{i : \text{RE}_i \neq \text{None}\}$ be the set of scored (non-missing) predictions, with $|\mathcal{S}| = N_{\text{scored}}$.

2. **Median Absolute Relative Error (`run_median_abs_relative_error`):**
   $$\text{Median } |\text{RE}| = \operatorname{median}_{i \in \mathcal{S}}\left(|\text{RE}_i|\right)$$
   Measures typical magnitude error robustly against extreme outliers.

3. **Signed Mean Relative Error (`run_mean_relative_error`):**
   $$\text{Mean RE} = \frac{1}{|\mathcal{S}|} \sum_{i \in \mathcal{S}} \text{RE}_i$$
   Measures directional systematic bias (positive = average overestimation; negative = average underestimation).

4. **Symmetric Within Factor $F$ (`run_within_factor_2` for $F=2$, `run_within_factor_5` for $F=5$):**
   Let the prediction-to-truth ratio be $r_i = \text{RE}_i + 1 = \hat{y}_i / y_i$. Item $i$ is within factor $F$ iff:
   $$\text{Within}_F(i) \iff \left(r_i > 0\right) \;\land\; \left(\left|\log_2(r_i)\right| < \log_2(F)\right)$$
   $$\text{Within } F\times\ (\text{epd.py}) = \frac{1}{|\mathcal{S}|} \sum_{i \in \mathcal{S}} \mathbf{1}[\text{Within}_F(i)]$$
   - **Strict symmetric bounds:** For $F=2$, $\frac{1}{2} < \hat{y}_i/y_i < 2$ (equivalently $-0.5 < \text{RE}_i < +1.0$); for $F=5$, $\frac{1}{5} < \hat{y}_i/y_i < 5$ ($-0.8 < \text{RE}_i < +4.0$). Exact boundaries ($\text{RE}_i = -0.5$ or $+1.0$) and non-positive ratios ($r_i \le 0$) evaluate to `False`.
   - **Why $\log_2$ symmetry matters:** A naive asymmetric check $|\text{RE}| < 1$ would falsely pass $\hat{y} = 0.1 y$ ($\text{RE} = -0.9$, a 10× error!). Under $\log_2$, $|\log_2(0.1)| = 3.322 \not< \log_2(2) = 1.0$, so it is properly rejected.

### 2.3 Harness Extensions Preventing Abstention Inflation (`summarize_pcfbench_scores`)
Because upstream `epd.py` drops `None` predictions from $|\mathcal{S}|$, a model that abstains on hard documents can appear artificially accurate (e.g., Run 2 Mid scored `100.0%` `Within 2×` on only `12/30` items). To eliminate this blind spot, every Capstone report pairs upstream `epd.py` metrics with:

- **Coverage (%):** $\text{Cov} = \dfrac{N_{\text{scored}}}{N_{\text{total}}} \times 100\%$
- **Full-Corpus Penalized Within $F\times$:** $\text{Within } F\times_{\text{full}} = \dfrac{\sum_{i \in \mathcal{S}} \mathbf{1}[\text{Within}_F(i)]}{N_{\text{total}}}$ (missing predictions count as `0` in numerator while remaining in $N_{\text{total}}$).
- **Dual Reporting Scopes:**
  1. **`All Extracted` scope:** All documents where KIE produced a numeric `kg_CO2e/kg`, regardless of HITL pass/fail — directly apples-to-apples comparable with published Watershed-Climate PCFBench leaderboard numbers.
  2. **`Verified (Auto-Passed)` scope:** Restricted strictly to items with `passed == True` (`AUTO_PASSED`) — measures the true release accuracy of values allowed past the Deterministic Divide into GHG calculators.

- **Worked Example (Run 3 Mid vs. Frontier, `scope3_v4.db`):**
  - *Mid (`deepseek-v4.1-flash`):* Scored `17/30` items (`Cov = 56.7%`), of which `16` were within 2× and `17` within 5×. Upstream `Within 2× (epd.py)` $= 16/17 = \mathbf{94.1\%}$, whereas `Full-Corpus Within 2×` $= 16/30 = \mathbf{53.3\%}$. Restricted to `Verified Only` (`16/30`), `Within 2×` $= 15/16 = \mathbf{93.8\%}$ (`Median |RE| = 0.28%`).
  - *Frontier (`gemini-4-argon`):* Scored `30/30` (`Cov = 100.0%`), `29/30` within 2×, `30/30` within 5× $\implies$ both `epd.py` and `Full-Corpus Within 2×` equal $\mathbf{96.7\%}$, `Within 5×` $= \mathbf{100.0\%}$, unsnapped `Median |RE|` $= \mathbf{0.27\%}$, `Mean RE` $= \mathbf{+2.02\%}$.

---

## 3. Provenance-Completeness Rubric ($\theta$) & Fail-Closed Triage

Implemented in [`src/verification/rubric.py`](../src/verification/rubric.py) (`score_rubric`), [`src/verification/judge.py`](../src/verification/judge.py) (`judge_extraction`), and [`src/triage/router.py`](../src/triage/router.py) (`route_case`).

### 3.1 `RUBRIC_V2` (`v2.0.0`) Component & Composite $\theta$ Formula
Each extraction is evaluated against 10 deterministic criteria grouped into three weighted components (`M`, `B`, `F`), where every criterion outcome maps to graded credit $c_j \in \{1.0\ (\text{pass}),\; 0.5\ (\text{partial}),\; 0.0\ (\text{fail}),\; 0.0\ (\text{uncertain})\}$:

| Component | Weight ($w_g$) | Criteria ($|g|$) | Mapped Deterministic Check (`judge.py`) |
|---|---:|---|---|
| **M** — Metadata & Integrity | `0.30` | 3 | `M_SOURCE_IDENTITY` (`source_integrity`), `M_REQUIRED_METADATA` (`required_fields`), `M_CITATION_RESOLUTION` (`citations`) |
| **B** — Boundary & Support | `0.35` | 3 | `B_CLAIM_SUPPORT` (`claim_support`), `B_BOUNDARY_UNIT` (`method_indicator_boundary`), `B_VARIANT_SCENARIO` (`product_variant`) |
| **F** — Fidelity & Coverage | `0.35` | 4 | `F_NUMERIC` (`numeric_fidelity`), `F_COVERAGE` (`lifecycle_completeness`), `F_VARIATION` (`table_cell_linkage`), `F_DISTINCTION` (`distinction`) |

Component scores and composite $\theta$ are computed in `Decimal` and quantized to 6 decimal places (`0.000001`):

$$S_g = \frac{1}{|g|} \sum_{j \in g} c_j \quad \text{for } g \in \{M, B, F\}, \qquad \theta = 0.30\,S_M + 0.35\,S_B + 0.35\,S_F \in [0, 1]$$

> **Methodological Distinction:** $\theta$ is a deterministic **engineering evidence-completeness score**, **not** a calibrated statistical probability of correctness.

### 3.2 Fail-Closed Triage Gating (`route_case`)
With default engineering threshold $\tau = 0.90$ (`hitl_threshold`):
1. If any deterministic check with `hard_gate=True` fails $\implies$ `BLOCKED` (`HARD_VALIDATION_FAILURE`, `calculation_allowed = False`), **even if $\theta \ge 0.90$**.
2. Else if `validation.ambiguities` is non-empty (e.g., `AMBIGUOUS_VARIANT`) $\implies$ `NEEDS_REVIEW` (`UNRESOLVED_AMBIGUITY`, `calculation_allowed = False`).
3. Else if $\theta < \tau$ $\implies$ `NEEDS_REVIEW` (`BELOW_ENGINEERING_THRESHOLD`, `calculation_allowed = False`).
4. Else ($\theta \ge \tau$ and `validation.calculation_allowed == True`) $\implies$ `AUTO_PASSED` (`GATES_PASSED`, `calculation_allowed = True`).

- **Worked Example:**
  - *Partial-credit pass:* All `M` and `B` checks pass ($S_M = 1.0, S_B = 1.0$), 3 of 4 `F` checks pass and 1 receives soft `partial` credit ($S_F = 3.5/4 = 0.875$): $\theta = 0.30(1) + 0.35(1) + 0.35(0.875) = 0.956250 \ge 0.90 \implies$ `AUTO_PASSED`.
  - *Hard-gate override (Run 3 Mid `V4-0027`):* Extraction recovered exact GWP numbers (`2.35`) but omitted `report_title`, failing `M_REQUIRED_METADATA` (hard gate): $S_M = 2/3 = 0.666667$, $\theta = 0.900000$, yet hard-gate failure forces `BLOCKED`.

---

## 4. Operational Reliability, HITL Governance & Self-Healing KPIs

Computed per run inside [`src/evaluation/modes.py`](../src/evaluation/modes.py):

- **Straight-Through Processing Rate (`stp_rate_pct`):**
  $$\text{STP \%} = \frac{N_{\text{supplier\_calculated}}}{N_{\text{items}}} \times 100$$
  Fraction of ledger items that cleared extraction, provenance gating, unit conversion, and deterministic supplier-specific calculation without human intervention.
- **HITL Escalation Rate (`hitl_rate_pct`):**
  $$\text{HITL \%} = \frac{N_{\text{hitl\_flagged}}}{N_{\text{items}}} \times 100$$
- **HITL Safety Precision (`hitl_safety_precision_pct`):** Among HITL-flagged documents with ground truth ($N_{\text{hitl,gt}} = N_{\text{caught}} + N_{\text{false\_alarm}}$):
  $$\text{HITL Safety Precision \%} = \frac{N_{\text{caught}}}{N_{\text{caught}} + N_{\text{false\_alarm}}} \times 100$$
  where $N_{\text{caught}}$ counts flagged items whose predicted GWP was `DIFF` or `MISS`, and $N_{\text{false\_alarm}}$ counts flagged items whose raw predicted GWP happened to `MATCH` gold.
  - *Interpretation caveat (Run 3 Frontier):* Frontier flagged only 2 items (`V4-0012` and `V4-0013`), both genuinely ambiguous multi-variant food EPDs. Because `V4-0012`'s first extracted variant happened to match gold (`1.441`), arithmetic Safety Precision reads `1/2 = 50.0%` even though holding `V4-0012` for variant confirmation is the **correct** governance decision.
- **Auto-Pass Exact / Diff (`autopass_exact_match` / `autopass_diff`):** Counts how many `AUTO_PASSED` items matched vs. differed from gold (`16 / 12` for Frontier Run 3, where 11 of 12 `DIFF`s were within 2× and mostly small rounding/revision deltas).
- **Mutually Exclusive HITL Failure Taxonomy (`_classify_hitl_reason`):** Every non-passed extraction is assigned its first matching root-cause bucket in strict precedence order:
  1. `NO_TOOL_CALLS` → 2. `MAX_TOKENS_TRUNCATION` → 3. `OMITTED_OR_RASTER_TABLE` → 4. `AMBIGUOUS_VARIANT` → 5. `MISSING_UNIT_BRIDGE` → 6. `CITATION_GROUNDING` → 7. `EMPTY_OR_REASONING_STARVATION` → 8. `OTHER`.
- **Self-Healing Recovery (`self_healing`):** Tracks `triggered_items` (documents invoking ≥1 audited parameter retry) and `recovered_items` (subset whose final attempt passed provenance verification and entered calculation), disaggregated by trigger (`max_tokens_truncation`, `empty_skeleton`, `reasoning_starvation`).
  - *Worked Example (Run 3):* Budget triggered on `3` truncations and recovered `3/3 (100%)`; Mid triggered on `18` items and recovered `4/18 (22.2%)`; Frontier triggered `0/0`.

---

## 5. Scope 3 GHG Materiality & Hybrid Portfolio Indicators

All emissions calculations execute in `Decimal(34)` inside [`src/calculator/engine.py`](../src/calculator/engine.py), aggregated in [`src/evaluation/modes.py`](../src/evaluation/modes.py):

### 5.1 Line-Item Emissions Calculations
- **Spend-Based USEEIO Baseline (all items):**
  $$E_{\text{spend},i}\ (\text{tCO}_2\text{e}) = \frac{\text{TotalPrice}_{\text{USD},i} \times \text{EF}_{\text{USEEIO},i}\ (\text{kg CO}_2\text{e/USD})}{1000}$$
- **Supplier-Specific Footprint (verified items only):**
  $$E_{\text{supp},i}\ (\text{tCO}_2\text{e}) = \frac{\text{Qty}_{\text{converted},i} \times \text{GWP}_{\text{A1-A3},i}}{1000}$$
  where $\text{Qty}_{\text{converted},i}$ converts the purchase quantity into the EPD's declared unit denominator via `Pint` + explicit physical bridges (e.g., `short_ton` $\to$ `907.18474 kg`, density, thickness, packaged bags/pails). For IT PCFs with pie-chart manufacturing shares (`mfg_pct`), $\text{GWP}_{\text{A1-A3},i} = \text{TotalPCF}_i \times \frac{\text{mfg\_pct}}{100}$.

### 5.2 Portfolio-Level Materiality Indicators
Let $\mathcal{L}$ be the full procurement ledger, $\mathcal{V} \subseteq \mathcal{L}$ the subset of items with verified supplier-specific calculations, and $\mathcal{M} = \mathcal{L}_{\text{spend}} \cap \mathcal{V}$ the **matched subset**:

- **Full Spend Baseline:** $E_{\text{spend,full}} = \sum_{i \in \mathcal{L}} E_{\text{spend},i}$
- **Matched-Scope Delta (apples-to-apples over $\mathcal{M}$ only, eliminating HITL omission bias):**
  $$E_{\text{spend},\mathcal{M}} = \sum_{i \in \mathcal{M}} E_{\text{spend},i}, \qquad E_{\text{supp},\mathcal{M}} = \sum_{i \in \mathcal{M}} E_{\text{supp},i}$$
  $$\Delta_{\text{matched}} = E_{\text{supp},\mathcal{M}} - E_{\text{spend},\mathcal{M}}, \qquad \Delta_{\text{matched}}\% = \frac{\Delta_{\text{matched}}}{E_{\text{spend},\mathcal{M}}} \times 100$$
- **GHG Protocol Hybrid Portfolio Total & Delta (supplier-specific where verified, spend-based fallback for HITL items):**
  $$E_{\text{hybrid}} = \sum_{i \in \mathcal{M}} E_{\text{supp},i} + \sum_{i \in \mathcal{L} \setminus \mathcal{M}} E_{\text{spend},i}$$
  $$\Delta_{\text{hybrid}} = E_{\text{hybrid}} - E_{\text{spend,full}} = \Delta_{\text{matched}}, \qquad \Delta_{\text{hybrid}}\% = \frac{\Delta_{\text{hybrid}}}{E_{\text{spend,full}}} \times 100$$

- **Worked Example (Run 3 Frontier, `scope3_v4.db`):** Over $|\mathcal{M}| = 28/30$ matched items, $E_{\text{spend},\mathcal{M}} = 693.3138\ \text{tCO}_2\text{e}$ and $E_{\text{supp},\mathcal{M}} = 730.6330\ \text{tCO}_2\text{e}$, yielding $\Delta_{\text{matched}} = +37.3192\ \text{tCO}_2\text{e}$ ($\mathbf{+5.38\%}$). Adding the 2 HITL items at spend fallback ($723.0835 - 693.3138 = 29.7697\ \text{tCO}_2\text{e}$) gives $E_{\text{hybrid}} = 760.4027\ \text{tCO}_2\text{e}$, a $\mathbf{+5.16\%}$ shift vs. the pure spend baseline ($723.0835\ \text{tCO}_2\text{e}$).

---

## 6. Inference Cost, Token, Prompt-Caching & Latency Economics

Collected per LLM call in [`src/extraction/client.py`](../src/extraction/client.py) (`extract_usage_from_completion`), aggregated in [`src/pipeline/v2_runner.py`](../src/pipeline/v2_runner.py), and summarized in [`src/evaluation/modes.py`](../src/evaluation/modes.py):

- **Total Run Cost (`total_cost_usd`):** Sum of OpenRouter `usage.cost` (USD) across all KIE, self-healing retry, and DecisionRouter calls in the run (`Decimal`, 6 decimal places).
- **Cost per Document (`cost_per_doc_usd`):** $\dfrac{\text{TotalCost}_{\text{USD}}}{N_{\text{items}}}$.
- **Cost per Verified Calculation (`cost_per_verified_calc_usd`):** $\dfrac{\text{TotalCost}_{\text{USD}}}{N_{\text{supplier\_calculated}}}$ (`"NA"` if $N_{\text{supplier\_calculated}} = 0$). Penalizes wasted spend on retries/failures that never produce a verified calculation.
  - *Worked Example (Run 3):* Frontier `$1.444016 / 28 = $0.0516/verified` vs. Budget Qwen `$0.168775 / 27 = $0.0063/verified` (**8.2× lower cost per verified calculation**).
- **Prompt Cache Hit Rate (`cache_hit_rate`):**
  $$\text{Cache Hit Rate} = \frac{\sum \text{cached\_tokens}}{\sum \text{prompt\_tokens}} \quad (\text{0.0 if prompt\_tokens} = 0)$$
  *Worked Example (Run 3 Frontier):* $251,410 / 393,659 = \mathbf{63.86\%}$.
- **Reasoning Token Share:** $\dfrac{\text{reasoning\_tokens}}{\text{completion\_tokens}}$ (diagnostic indicator of chain-of-thought overhead; e.g., Run 3 Mid: $281,347 / 417,166 = 67.4\%$).
- **Median Latency (`median_latency_s`) & p90 Latency (`p90_latency_s`):** Computed over positive per-document KIE wall-clock timings sorted ascending $t_0 \le t_1 \le \dots \le t_{n-1}$:
  - $\text{Median} = t_{\lfloor n/2 \rfloor}$ (in `modes.py`) / `statistics.median(t)` (in `metrics.py`).
  - $\text{p90} = t_{\max(0,\; \lfloor (9n + 9) / 10 \rfloor - 1)}$ (discrete ceiling-rank 90th percentile).
- **Run Wall-Clock Duration (`duration_s`):** `finished_at - started_at` in seconds (reflects 6-worker concurrency, so total duration is substantially less than $\sum t_i$).

---

## 7. Auxiliary Codebase Primitives & Conceptual Frameworks

These metrics are formally implemented in [`src/evaluation/metrics.py`](../src/evaluation/metrics.py), [`src/evaluation/pcfbench_cv.py`](../src/evaluation/pcfbench_cv.py), and [`docs/v3_transition_dossier.md`](v3_transition_dossier.md) for unit verification, cross-validation, and governance analysis (not all are printed in default Capstone tables):

1. **Arithmetic Drift (`metrics.py::arithmetic_drift`):**
   $$\text{Drift} = \frac{1}{m} \sum_{k=1}^{m} \mathbf{1}[o_k \neq o_{\text{ref}}]$$
   Fraction of repeated calculator runs differing from a reference `Decimal` output. Strictly `0.0` under the AST-enforced Deterministic Divide.
2. **Triage Confusion & False Auto-Pass Rate (`metrics.py::triage_confusion`):**
   Given binary gold labels (`should_refer`) vs. system decisions (`referred`):
   $$\text{False Auto-Pass Rate} = \frac{\text{FN}}{\text{TP} + \text{FN}}$$
   Measures the critical safety risk of allowing an error-prone extraction to auto-pass without human review (`None` when $\text{TP} + \text{FN} = 0$).
3. **Manual Effort Reduction (`metrics.py::manual_effort_reduction`):**
   $$\text{Effort Reduction} = \frac{T_{\text{manual}} - T_{\text{system}}}{T_{\text{manual}}}$$
   Fractional active analyst time saved relative to manual EPD extraction & calculation (requires timed human baseline study; reported as `NA` unless measured).
4. **Lineage Completeness (`metrics.py::lineage_completeness`):**
   $$\text{Lineage Completeness} = \frac{N_{\text{present}}}{N_{\text{required}}}$$
   Fraction of required provenance/manifest fields populated for audit replay.
5. **PCFBench 5-Fold CV Average Fold Pass Rate (`pcfbench_cv.py::evaluate_pcfbench_split`):**
   $$\overline{\text{PassRate}}_{\text{CV}} = \frac{1}{K} \sum_{k=1}^{K} \frac{\text{passed}_k}{\text{total}_k}$$
   Unweighted mean across non-empty stratified folds ($K = 5$), paired with `pcfbench_scoring` (`summarize_pcfbench_scores`) on every CV or locked-test run.
6. **Category 1 vs. Category 2 HITL Conceptual Framing (`docs/v3_transition_dossier.md`):**
   Distinguishes **Category 1 (Unreconcilable / Ambiguous Documents)** — where the target KPI is **100% True-Positive HITL Intercept Recall (0% leakage)** — from **Category 2 (Reconcilable / Calculable Documents)** — where the target KPI is **~100% STP / ~0% False-Positive HITL**. On `capstone_v4`, `V4-0012` and `V4-0013` are Category 1 multi-variant holds; excluding them yields **28/28 (100.0%) Category 2 STP** on Run 3 Frontier.

---

## 8. Undefined-Denominator & Reporting Integrity Policy

To prevent silent division-by-zero distortion or misleading zeros across reports:
- **Explicit `None` / `"NA"`:** `field_metrics` (`P`, `R`, `F1`), `triage_confusion` (`false_auto_pass_rate`), `cost_per_verified_calc_usd`, `hitl_safety_precision_pct`, `matched_delta_pct`, `hybrid_delta_pct`, and `summarize_pcfbench_scores()` evaluated-only fields (`median_abs_re`, `mean_re`, `within_2x`, `within_5x`) return `None` in JSON and `"NA"` in CSV/Markdown whenever their denominator is zero.
- **Upstream `epd.py` Compatibility Exception:** The low-level functions `run_median_abs_relative_error`, `run_mean_relative_error`, `run_within_factor_2`, and `run_within_factor_5` in [`src/evaluation/pcfbench_scoring.py`](../src/evaluation/pcfbench_scoring.py) return `0.0` on an empty input list strictly to remain 100% behaviorally identical to upstream `watershed-climate/pcfbench/scoring/epd.py`; higher-level reporting always calls `summarize_pcfbench_scores()`, which emits `None`/`"NA"` plus `scored_items = 0` and `coverage_pct = 0.0`.
