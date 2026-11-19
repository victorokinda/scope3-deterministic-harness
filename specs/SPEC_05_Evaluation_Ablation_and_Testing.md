# SPEC_05 — Evaluation, Ablation, and Testing

**Version:** 1.3
**Status:** Contract baseline

**Version 1.3 amendment (2026-11-19):** Adds the project-approved last-resort public-source pathway when the target 40-document study would otherwise fall short, and permits a synthetic representative ledger for the primary KIE study when authorized real ledger rows are unavailable. These are study-specific exceptions; neither establishes document reuse rights nor supports ledger-workflow claims from synthetic rows. See [`PHASE_7_EVALUATION_DECISIONS.md`](PHASE_7_EVALUATION_DECISIONS.md).

**Tier 3B master mapping:** Cross-Cutting evaluation module; T3B-07 master specification; see [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

**Supporting Tier 3A requirements:** Cross-Cutting Prototype Evaluation & Benchmarking Harness; requirements `Q03_HYBRID`, `Q07_PUBLIC_DATA`, `Q11_DISCLOSURE_RULES`, `Q11_SUPPLIER_VALUE`, `Q11_WORKFLOW_FIT`, `Q11_PRODUCT_READINESS`, `Q06_BUSINESS_VALUE`, `Q08_MODEL_LIMITS`, `Q08_ANOMALY_SCENARIOS`, `Q12_INDUSTRY_PROFILE`, `Q12_COST_ALLOCATION`; also `Q10_BENCHMARKS`.

## 1. Evaluation objective and evidence boundary

Measure extraction and matching quality, deterministic calculation behavior, triage quality, end-to-end latency, manual-effort change, and lineage completeness for construction and IT equipment. The Step 4 dossier contains no EPD gold benchmark or prototype run; it does not substantiate numeric performance targets. All targets below are preregistered hypotheses until measured on the benchmark.

The evaluation harness is the dossier's cross-cutting seventh module, not a runtime data-processing stage. Besides technical accuracy, the harness must describe the user/decision, industry and jurisdiction represented, available/public/private data route, integration/workflow fit, supplier/preparer effort, unresolved data gaps, and method mix. Treat business case, risk control, total ownership cost, supplier value proposition, cost allocation, product readiness, and adoption pressure as research questions or project context—not as outputs the model can claim from a footprint calculation.

## 2. Ground-truth dataset

Target 30–50 verified industrial/construction EPDs and IT equipment PCFs/PERs; the Phase 7 study target is 40. Seek both construction EPDs and IT equipment PCFs/PERs, including both PCFs and PERs when suitable sources are available. The class/subtype and complexity allocation is approved after candidate discovery and frozen before final sample selection. Report actual counts by category, format, language, standard/method, scanned/native, complexity, and split; do not claim representativeness from this purposive sample.

Prioritize documents with clear open-use terms. If the eligible open-rights candidate pool is insufficient to reach the approved target of 40, the project authorizes a last-resort study exception for genuine documents that are publicly accessible but whose reuse or retention terms remain unresolved. Do not bypass authentication, paywalls, access controls, or technical restrictions; exclude sources with known explicit prohibitions. Preserve the status `rights_unresolved_public_fallback`, source/terms URLs, access date, artifact hash, selection rationale, storage restrictions, and the fact that terms remain unresolved. This project decision is not a legal conclusion, does not convert public access into a license, and does not authorize redistribution. Report open-rights and unresolved-fallback cases separately. The readiness gate requires documented provenance and the approved fallback process; it must never relabel unresolved terms as rights-cleared.

Pair each document with an authorized real ledger row when available. If no authorized real row is available, a representative synthetic ledger row may be paired for the primary KIE evaluation. Mark the row and case `synthetic_ledger`; do not use those cases to claim procurement matching, ledger quality, or observed end-to-end workflow performance. Keep real-ledger and synthetic-ledger results separately identifiable.

Each case contains:

- stable case/document/ledger IDs, raw hashes, source artifact and capture metadata;
- product/manufacturer/site/variant and matching ground truth;
- declared/functional unit, conversion properties, reported indicator, value, unit, boundary/modules, scenario, geography, dates, and citations;
- expected canonical mapping where supported, `unmapped`/abstention labels where unsupported, uncertainty reason and severity;
- expected calculator handover, exact Decimal result or typed exception, rounding expectations, and event/lineage requirements;
- two independent annotators for critical fields where feasible, adjudicator and resolution record; annotation guidelines and version. For the Phase 7 study, a single project-owner annotator will label all cases and complete a delayed second pass without access to model predictions. Record this single-annotator deviation; it is not independent annotation or adjudication;
- corpus split (`development`, `validation`, `held_out_test`) assigned by document/product family to prevent leakage.

No held-out test examples, error rationales, or labels may be used to tune skills, prompts, thresholds, or model choice.

For this study, field-level KIE quality is the primary outcome. Routing, calculation/replay, lineage, and timed manual document-interpretation effort are supporting outcomes and safety checks. The manual baseline covers product/variant identification, field extraction/classification, unit/boundary/citation decisions, and abstention; it excludes ledger matching and downstream workflow time.

## 3. Ablation configurations

All configurations use the same benchmark cases and capture provider, exact model ID/digest, prompt/inference settings, parser artifacts, input hashes, and runtime metadata. Pin versions for the entire comparative run. If commercial providers update a non-pinnable backend, record request date/region and available version metadata; mark the limitation. Keep Config A isolated because it intentionally violates production architecture for comparative research.

- **A — Unconstrained end-to-end LLM:** document/ledger context to final emissions answer; no deterministic calculator enforcement. Research baseline only, never production.
- **B — Single-pass KIE + deterministic math:** one extraction pass, schema validation, deterministic calculator; no judge/retry beyond schema parse failure handling specified for the experiment.
- **C — KIE + multi-criteria judge/retry + deterministic math:** Config B plus 3A/3B/3C checks and at most three total attempts.
- **D — Full pipeline with HITL gate:** Config C plus confidence threshold theta=0.90 and human review of low-confidence or hard-flag cases; preserve review effort and decision lineage.

Use the same selected metric/boundary/category/method gold labels across configs. Report automatic-only and human-corrected results separately. Config D referral rate does not count a reviewer-approved abstention as an automatic success.

## 4. Metrics and definitions

### 4.1 Field-level precision, recall, F1

For each field type (identity, variant, declared unit, value, indicator, boundary, conversion property, citation, scenario): exact/normalized match under a published comparator. `P=TP/(TP+FP)`, `R=TP/(TP+FN)`, `F1=2PR/(P+R)`; zero-denominator handling reported explicitly. Report micro and macro averages overall and by category/format/field. Numeric comparator requires exact Decimal equality after documented canonical parsing; tolerance is allowed only for source display rounding and is field-specific, preregistered, and traceable. Citation correctness requires the cited location to support the field, not just a valid page.

### 4.2 Category 1/2 method conformance

Benchmark each method formula and its boundary: supplier-specific quantity × product factor; hybrid non-overlapping supplier/process components; average-data physical activity × average cradle-to-gate factor; and spend × year/currency-normalized EEIO factor. Include Cat2 acquisition-year recognition with no depreciation/amortization, Cat1/Cat2 non-duplication, and exclusions for supplier-to-reporter transport. Track factor-quality fields, method-choice event completeness, hybrid overlap, and spend normalization as hard-gate outcomes.

### 4.3 Arithmetic drift and determinism

For N repeated executions with identical validated handover/configuration, `drift_rate = count(calculated outputs != reference Decimal outputs) / N`. Also report byte-level replay equality and absolute/relative numerical error. Production target is 0% drift. KIE extraction variability is measured separately from calculator drift; do not conflate them.

### 4.4 Exception/HITL triage confusion matrix

Gold labels specify whether review is required and the reason class. Report TP/FP/FN/TN for referral, per-class precision/recall, false-auto-pass rate, over-referral rate, and confusion matrix. A false auto-pass on incompatible units, wrong boundary, unsupported product variant, or missing evidence is a critical error and reported separately.

### 4.5 Latency and manual baseline

Measure wall-clock elapsed time from accepted input to result/queue state, with parse, model, judge, calculation, and human wait times separated. Report median, p90, failures, and cold/warm cache. Manual baseline is a timed matched task on the same source/ledger cases with trained reviewers; capture active labor separately from queue wait, reviewer experience, task protocol, and quality. Time reduction `= (manual_active_time - system_human_active_time) / manual_active_time`. Avoid retrospective recall as the only baseline.

### 4.6 Lineage completeness

Checklist fields per result: input hashes, parser run, source citations for every accepted value, model/prompt/skill/schema versions, judge/validation records, all selection and override events, handover hash, unit registry/calculator version, formula/conversion trace, output result, and replay status. `LCS = present_required_lineage_items / required_lineage_items`. Report per record, mean, and missing-item distribution. Target is 100% for released calculated records.

### 4.7 Workflow fit, method mix, and adoption context

For each pilot, record supported document/ledger types, public versus directly supplied source mix, optional ERP/other connector configuration and upkeep, user role, workflow touchpoints, supplier/preparer effort, unresolved data gaps, selected method types, and context dimensions (industry, region, business-group flexibility, procurement ownership, and cost allocation when known). Evaluate workflow fit using predeclared task completion, error, time, and reviewer feedback measures. Do not infer adoption, supplier value, lower risk, or total-cost savings from extraction metrics. Report broad-screening/hybrid workflows separately from targeted product-specific workflows.

### 4.8 Anomaly scenarios

Maintain expert-curated scenarios for anomalies such as unusual supplier values, inconsistent product baselines, or unsupported scenario changes. Measure flag precision/recall and reviewer usefulness on labeled cases. A flagged anomaly is a prompt for expert investigation, not evidence of misconduct or an automated intervention trigger.

## 5. Candidate study targets (unverified)

Candidate goals from the project baseline: field F1 >=95%; calculation drift 0%; HITL referral <=20%; document latency <=30 seconds; manual effort reduction >=40%; lineage completeness 100%. The 95% F1 and operational thresholds are not established by the qualitative dossier. Report confidence intervals and sample sizes; do not call a threshold achieved without held-out results. Safety/assurance gates (schema validity, citations, dimensional validity, no hidden decisions, deterministic replay) remain hard gates regardless of average metrics.

## 6. Test suite requirements

- **Unit:** schema validation; hash/idempotency; coordinate transforms; locale/scientific-number parser; skill selection; rubric scoring; unit registry; all four Cat1/2 method formulas; hybrid non-overlap; spend year/currency normalization; acquisition-year/no-depreciation; category non-duplication; Decimal formulas; rounding; module conflict tolerance; event append/hash; JSON-LD canonicalization.
- **Golden integration fixtures:** native/scanned PDFs; split/rotated tables; multi-product rows; A1–A3 combined and disaggregated; separate GWP indicators; multi-scenario equipment PCF; HTML/XLSX citations; missing bridges; reviewer override and replay.
- **Property-based (Hypothesis):** unit conversion round trips; positive scale invariance; aggregation permutation invariance; monotonicity under nonnegative activity/factor; no double-counting combined plus components; invalid dimension always fails; coordinate boxes remain in page bounds; event chains detect mutation; identical input digest/config yields identical calculator hash.
- **Ablation/evaluation:** split isolation; model/skill pin checks; metrics reproduce from saved predictions/labels; threshold sweeps performed on validation only; held-out scoring is one-way and versioned.
- **Failure injection:** malformed PDF, duplicate ledger ID, parser timeout, missing model response, invalid schema, missing citation, ambiguous match, OCR mismatch, corrupted event, and unavailable source during replay.

## 7. Release report

Each evaluation report records date, code/schema/skill/parser/model digests, benchmark version and split, case counts, exclusions with reasons, metrics with uncertainty, failure examples with citations, manual baseline method, runtime environment, reviewer protocol, and deviations. Report negative and ambiguous cases; do not present unverified targets or the small qualitative interview corpus as performance evidence.

The source dossier identifies a source-hierarchy discrepancy and a deliberately unmapped low-confidence AI-footprint group. Benchmark manifests must identify the reviewed source hierarchy/version used and preserve the AI-footprint exclusion unless newly reviewed evidence explicitly changes it. Report limitations around absent external-assurance/supplier-side perspectives and purposive small-sample qualitative findings; the dossier's zero DCR and provenance graph reachability are properties of that coding/compilation run, not evidence of prototype accuracy or stakeholder population consensus.
