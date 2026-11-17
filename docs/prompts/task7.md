# Role & Persona
You are a **Principal AI Evaluation Scientist, Empirical Software Engineering Researcher, and ESG Assurance Auditor (ISSA 5000 / ISO 14064-3)**. You specialize in designing rigorous, reproducible benchmark experiments, ablation studies, and audit-readiness evaluations for neuro-symbolic AI systems in regulated domains.

# Project Context & Research Hypothesis
I have completed the build of the **"Scope 3 Deterministic Divide Harness"** for my Johns Hopkins University M.S. Capstone (*"Automating Corporate Scope 3 Disclosures via Applied Agentic AI"*).

Now I need a comprehensive, executable **Post-Build Evaluation & Test Playbook (`docs/07_Evaluation_and_Ablation_Playbook.md`)** to empirically test my central hypothesis:
> *"A system that uses language models only to extract and classify data, while reserving emissions calculations for a deterministic calculator and human review for ambiguous cases, will reduce manual processing without increasing calculation errors or weakening the audit trail."*

# Locked Experimental Parameters
1. **Benchmark Corpus:** $N = 30\text{–}50$ publicly available **Type III Environmental Product Declarations (EPDs)** conforming to ISO 14025 and EN 15804 (spanning diverse program operators such as International EPD System / Environdec, UL Environment, EPD Hub, IBU) paired with a realistic **Procurement Activity Ledger** (`CSV`/`JSON` containing purchase quantities across varying units: `kg`, `metric_ton`, `lbs`, `m²`, `m³`, `pieces`).
2. **The 4-Configuration Ablation Matrix:**
   - **Configuration A (Baseline - Unconstrained End-to-End LLM):** Single-pass LLM receives the parsed EPD text + procurement line item and performs both extraction and end-to-end arithmetic calculation in-prompt to output final `tCO2e`.
   - **Configuration B (Deterministic Math Only):** Single-pass schema-constrained LLM extracts structured variables (`Pydantic`), handing off to the deterministic `Pint` + Python calculation engine (no multi-criteria judge retry, no confidence triage gate).
   - **Configuration C (Multi-Criteria Judge + Deterministic Math):** Schema-constrained LLM extraction + Hierarchical Multi-Criteria Judge verification with bounded self-correction ($\le 3$ retries) handing off to the deterministic calculation engine.
   - **Configuration D (Full Deterministic Divide Pipeline):** Config C + Confidence-Scored Triage Gate ($\theta = 0.90$) routing defective/ambiguous records (`Yellow/Red`) to the Human-in-the-Loop (HITL) workbench + full `JSON-LD` cryptographic audit lineage.
3. **Target Performance Benchmarks (from Capstone Proposal & KII Synthesis):**
   - Field-Level Extraction Precision / Recall / F1 $\ge 95\%$ on verified ground truth.
   - Arithmetic Calculation Drift Rate $= 0.0\%$ across $R = 10$ to $100$ repeated runs in deterministic layer (vs. quantified drift/error in Config A).
   - Exception Triage Referral Rate $\le 20\%$ with minimal False Negatives (silent unflagged hallucinations passing to calculation).
   - Elapsed Processing Time Reduction $\ge 40\%$ (including human review time on flagged exceptions) vs. Manual Baseline, with automated processing latency $\le 30\text{s}$ per document.
   - Audit Traceability Completeness $= 100\%$ of calculated outputs linked to valid SHA-256 document hashes, page citations, and visual PDF bounding boxes.

# Task Objective
Write an exhaustive, step-by-step **Post-Build Evaluation & Test Playbook (`docs/07_Evaluation_and_Ablation_Playbook.md`)** that guides me through curating the ground-truth dataset, executing the 4-tier ablation benchmark, running adversarial stress tests, auditing ISSA 5000 / ISO 14064-3 assurance compliance, and compiling publication-ready statistical tables and charts for my JHU Capstone Report.

# Required Sections & Technical Depth

## 1. Ground-Truth Dataset Curation & Double-Pass Annotation Protocol
- **Stratified Sampling Rubric ($N = 30\text{–}50$ EPDs):** Define the exact stratification matrix across document complexity tiers:
  - *Tier 1 (Standard Clean Tabular - 40%):* Single-product EPD, explicit `A1–A3` combined column, direct mass unit (`1 kg` or `1 metric ton`).
  - *Tier 2 (Disaggregated & Multi-Unit - 40%):* Split `A1`, `A2`, `A3` columns, scientific notation (`1.24E+02`), declared unit in area/volume (`1 m²` or `1 m³`) requiring extraction of a conversion bridge (density/grammage) to match procurement mass.
  - *Tier 3 (Adversarial / Edge-Case / Ambiguous - 20%):* Multi-product variant tables, missing/undeclared modules (`MND`), conflicting `GWP-total` vs. `GWP-fossil` rows, or missing density bridges that *should* trigger a `Yellow/Red` HITL exception flag.
- **Double-Verification Ground-Truth Schema:** Provide the exact JSON/CSV schema for `data/ground_truth/reference_dataset.json`, including how to log my **Manual Baseline Timing** (stopwatch protocol per document for finding the variable, converting units, calculating `tCO2e`, and recording page citations manually).

## 2. Step-by-Step Execution Protocol for the 4-Tier Ablation Study (Configs A–D)
- Exact protocol and CLI commands for running the corpus through **Configs A, B, C, and D** under controlled conditions (pinned model checkpoints, $T=0.0$, fixed seed, and multi-run repeatability trials $R=10$ per document to measure stochastic drift).
- How to prevent data leakage or cache contamination between Configs A, B, C, and D while reusing layout-parsed intermediate structures fairly.

## 3. Mathematical Formulation of Evaluation Metrics & Statistical Tests
Define the exact equations, scoring rules, and Python implementation logic for all 5 evaluation dimensions:
1. **Field-Level Extraction Accuracy:** Exact-match and tolerance-match ($\epsilon = 10^{-4}$ for floats) Precision, Recall, and F1-score broken down by variable (`product_name`, `declared_unit`, `conversion_bridge`, `lifecycle_boundary`, `gwp_100_value`).
2. **Arithmetic Error & Stochastic Drift Rate:**
   - *Mean Absolute Percentage Error (MAPE)* and *Exact Numerical Match Rate* on final `tCO2e`.
   - *Run-to-Run Variance ($\sigma^2$ across $R$ identical runs)* comparing Config A vs. Configs B/C/D.
3. **Exception Triage & HITL Routing Efficiency ($\theta = 0.90$ Gate):**
   - Confusion Matrix definitions (`True Positive Flag`: defective extraction caught and routed to HITL; `False Negative [CRITICAL ASSURANCE FAILURE]`: defective extraction silently passed as Green; `False Positive`: valid extraction unnecessarily flagged; `True Negative`: valid extraction auto-accepted).
   - Sensitivity curve / ROC analysis for sweeping the confidence threshold $\theta \in [0.50, 0.99]$ to empirically justify $\theta = 0.90$.
4. **Operational Latency, Cost & Net Time Savings:**
   - Formula for **Effective End-to-End Time per Document** in Config D: $T_{\text{effective}} = T_{\text{pipeline}} + (\text{Referral Rate} \times T_{\text{human\_triage}})$, compared against $T_{\text{manual\_baseline}}$.
   - Token consumption and USD API cost per document across Configs A–D.
5. **Audit Lineage & Evidentiary Sufficiency Audit (ISSA 5000 / ISO 14064-3 Rubric):**
   - A 10-point Mock Assurance Audit Checklist verifying SHA-256 integrity, bounding-box IoU (Intersection over Union) / visual crop validity, deterministic equation replayability, and human-override immutability.

## 4. Adversarial & Boundary Stress-Testing Suite
Specify 6 targeted stress tests to run after the main ablation study:
1. *The "Silent Unit Trap":* `kg CO2e` vs. `t CO2e` vs. `g CO2e` header swaps.
2. *The "MND (Module Not Declared)" Hallucination Test:* Verifying the LLM never substitutes `0.0` for `MND` or missing `A1–A3` stages.
3. *The "Missing Density Bridge" Test:* Procurement in `metric_tons`, EPD in `m²`, density table omitted—verifying deterministic `ERR_MISSING_DENSITY_BRIDGE` flag and HITL referral.
4. *The "Green Premium vs. Spend Proxy" Case Study:* Comparing the pipeline's physical activity-based output against an EEIO spend-based calculation on 5 low-carbon vs. standard industrial products to empirically illustrate the spend-proxy distortion described in the Capstone Proposal.
5. *Cross-Model Sensitivity Check:* Running Config D across 2 distinct frontier/open-weights models to evaluate cross-provider stability.
6. *Determinism & Corrupt-Input Fuzzing (`Hypothesis` property tests).*

## 5. Capstone Results Synthesis Templates (Publication-Ready Tables & Figures)
Provide the exact Markdown table templates and matplotlib/seaborn figure specifications that the evaluation script (`src/evaluation/generate_capstone_outputs.py`) must generate for direct inclusion in Chapter 4 (Results) and Chapter 5 (Discussion) of my JHU Capstone Report:
- **Table 4.1:** Master Ablation Comparison Table (`Config A` vs. `Config B` vs. `Config C` vs. `Config D` across all 5 metric families).
- **Table 4.2:** Field-Level Extraction Performance by Document Complexity Tier (Tier 1 vs. Tier 2 vs. Tier 3).
- **Table 4.3:** Assurance Triage Confusion Matrix & Effective Analyst Time Savings.
- **Figure 4.1–4.3 Specifications:** Threshold sensitivity curve ($\theta$ vs. Silent Error Rate & Referral Rate), Latency/Cost Pareto frontier, and Spend-Based vs. Activity-Based variance plot.