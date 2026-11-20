# SPEC_05 — Evaluation, Ablation, and Testing

**Version:** 1.7 (0.2 build)
**Status:** Contract baseline

**Version 1.4 amendment (2026-11-20):** Replaces open-rights-first sourcing with an evaluation-eligibility rule that does not require free-use rights; defines primary three-tier full-pipeline comparison, an end-to-end local workbench, an agent-led skill iteration CLI, run-versioned reporting artifacts, and 0.2 build outputs. See [`PHASE_8_0_2_BUILD_DECISIONS.md`](PHASE_8_0_2_BUILD_DECISIONS.md) and the [0.2 build playbook](../docs/08_0.2_Evaluation_Build_Playbook.md). The 2026-11-19 Phase 7 decisions remain historical and are superseded where they conflict.

**Version 1.5 amendment (2026-11-20):** Adds typed evaluation project, rights/access, retention/export, tier, annotation, prediction, HITL, run/comparison, stage/error, metric, and capstone-reference contracts. Migration behavior is documented in [`EVALUATION_CONTRACT_MIGRATION.md`](EVALUATION_CONTRACT_MIGRATION.md). No historical artifact is rewritten.

**Version 1.6 amendment (2026-11-20):** Adds immutable project purpose (`capstone` or `optimization`), purpose-specific artifact profiles, and a declared result breakdown taxonomy. Optimization projects retain compact machine-readable case evidence and skill-version comparisons without capstone prose; only capstone projects generate capstone report-back artifacts. EPD, IT PCF, and IT PER remain separate result types. See B02-12/B02-13 in [`PHASE_8_0_2_BUILD_DECISIONS.md`](PHASE_8_0_2_BUILD_DECISIONS.md).

**Version 1.6.1 implementation amendment (2026-11-20):** Adds required purpose and typed `AnalysisDimensions` to the evaluation contracts; regenerates the shared JSON Schema bundle as 1.3.0. Existing bundle 1.2.0 and historical artifacts are retained as history.

**Version 1.7 amendment (2026-11-20):** Adds `default` as the normal daily project purpose. Default runs persist core evidence and aggregate metrics only, without verbose per-case score files or purpose-specific report artifacts. Artifact/report generation is deterministic local code and does not consume LLM tokens.

**Version 1.7.1 implementation amendment (2026-11-20):** Adds `default` to the typed project-purpose enum and advances the shared JSON Schema bundle to 1.4.0. Run and comparison manifests record the immutable purpose.

**Tier 3B master mapping:** Cross-Cutting evaluation module; T3B-07 master specification; see [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

**Supporting Tier 3A requirements:** Cross-Cutting Prototype Evaluation & Benchmarking Harness; requirements `Q03_HYBRID`, `Q07_PUBLIC_DATA`, `Q11_DISCLOSURE_RULES`, `Q11_SUPPLIER_VALUE`, `Q11_WORKFLOW_FIT`, `Q11_PRODUCT_READINESS`, `Q06_BUSINESS_VALUE`, `Q08_MODEL_LIMITS`, `Q08_ANOMALY_SCENARIOS`, `Q12_INDUSTRY_PROFILE`, `Q12_COST_ALLOCATION`; also `Q10_BENCHMARKS`.

## 1. Evaluation objective and evidence boundary

Measure extraction and matching quality, deterministic calculation behavior, triage quality, end-to-end latency, manual-effort change, and lineage completeness for construction and IT equipment. The Step 4 dossier contains no EPD gold benchmark or prototype run; it does not substantiate numeric performance targets. All targets below are preregistered hypotheses until measured on the benchmark.

The evaluation harness is the dossier's cross-cutting seventh module, not a runtime data-processing stage. Besides technical accuracy, the harness must describe the user/decision, industry and jurisdiction represented, available/public/private data route, integration/workflow fit, supplier/preparer effort, unresolved data gaps, and method mix. Treat business case, risk control, total ownership cost, supplier value proposition, cost allocation, product readiness, and adoption pressure as research questions or project context—not as outputs the model can claim from a footprint calculation.

## 2. Ground-truth dataset

Target 30–50 verified industrial/construction EPDs and IT equipment PCFs/PERs; the Phase 7 study target is 40. Seek both construction EPDs and IT equipment PCFs/PERs, including both PCFs and PERs when suitable sources are available. The class/subtype and complexity allocation is approved after candidate discovery and frozen before final sample selection. Report actual counts by category, format, language, standard/method, scanned/native, complexity, and split; do not claim representativeness from this purposive sample.

Free-use or redistribution rights are not prerequisites for evaluating a document. A project may evaluate documents supplied by the project owner or acquired through permitted access, regardless of whether the document carries an open-use license. Record the source, access route/date, artifact hash, rights/terms status (`open_use`, `permission_required`, `prohibited`, `unresolved`, `owner_supplied`, or `unknown`), and project authorization basis. Evaluation eligibility is independent of the recorded rights status; the status is metadata, not a harness inclusion gate. The project owner may designate supplied or publicly accessible documents for evaluation regardless of that status. Never bypass authentication, paywalls, access controls, or technical restrictions. This policy governs research handling in this project and makes no statement about rights beyond that scope. Keep raw documents in the project's access-controlled local workspace, outside Git. The project must set a retention rule and export policy; evaluation/report bundles contain hashes and references by default, not raw source documents. Report rights status and restrictions as study metadata, not as an inclusion gate.

Pair each document with an authorized real ledger row when available. If no authorized real row is available, a representative synthetic ledger row may be paired for the primary KIE evaluation. Mark the row and case `synthetic_ledger`; do not use those cases to claim procurement matching, ledger quality, or observed end-to-end workflow performance. Keep real-ledger and synthetic-ledger results separately identifiable.

Each case contains:

- stable case/document/ledger IDs, raw hashes, source artifact and capture metadata;
- product/manufacturer/site/variant and matching ground truth;
- declared/functional unit, conversion properties, reported indicator, value, unit, boundary/modules, scenario, geography, dates, and citations;
- expected canonical mapping where supported, `unmapped`/abstention labels where unsupported, uncertainty reason and severity;
- expected calculator handover, exact Decimal result or typed exception, rounding expectations, and event/lineage requirements;
- annotation identity, guideline/version, pass history, and adjudication metadata. The current study default is project-owner annotation with a delayed second pass without model predictions; additional annotators are supported and their count/agreement/adjudication must be recorded. A self-review is not independent annotation or adjudication;
- corpus split (`development`, `validation`, `held_out_test`) assigned by document/product family to prevent leakage.

No held-out test examples, error rationales, or labels may be used to tune skills, prompts, thresholds, or model choice.

The primary comparison runs the full production workflow (KIE, judge/retry, review routing, deterministic calculation, and results) on the same cases using frontier/high, mid, and low model tiers. Field-level KIE quality is the primary outcome; tier-level cost, latency, safety, referral, calculation/replay, and lineage measures are reported with it. Existing A–D architecture ablations remain a separate secondary analysis. The manual baseline covers product/variant identification, field extraction/classification, unit/boundary/citation decisions, and abstention; it excludes ledger matching and downstream workflow time.

## 3. Ablation configurations

All configurations use the same benchmark cases and capture provider, exact model ID/digest, prompt/inference settings, parser artifacts, input hashes, and runtime metadata. Pin versions for the entire comparative run. If commercial providers update a non-pinnable backend, record request date/region and available version metadata; mark the limitation. Keep Config A isolated because it intentionally violates production architecture for comparative research.

- **A — Unconstrained end-to-end LLM:** document/ledger context to final emissions answer; no deterministic calculator enforcement. Research baseline only, never production.
- **B — Single-pass KIE + deterministic math:** one extraction pass, schema validation, deterministic calculator; no judge/retry beyond schema parse failure handling specified for the experiment.
- **C — KIE + multi-criteria judge/retry + deterministic math:** Config B plus 3A/3B/3C checks and at most three total attempts.
- **D — Full pipeline with HITL gate:** Config C plus confidence threshold theta=0.90 and human review of low-confidence or hard-flag cases; preserve review effort and decision lineage.

Use the same selected metric/boundary/category/method gold labels across configs. Report automatic-only and human-corrected results separately. Config D referral rate does not count a reviewer-approved abstention as an automatic success.

## 3.1 Primary model-tier comparison

Register exactly one configured model profile for each project tier: `frontier_high`, `mid`, and `low`. Tier is an explicit project classification, never inferred from provider name, model size, price, or a changing catalog. For a primary comparison, run all three tiers through the same full production workflow (Config D semantics), using identical cases, parser artifacts, skill/prompt/rubric versions, calculator, review policy, and metric definitions. Store each tier result as an immutable run and create a comparison record that names the exact run IDs. Report per-tier metrics and paired differences, document/product-family denominators, cost and latency, and model/provider limitations.

The registry is configurable rather than hard-coded. Each profile records provider, exact model ID and version/digest when available, endpoint/region where relevant, observed structured-output and inference controls, token usage, price schedule/source/date/currency when available, and a project tier rationale. A project must explicitly enable external model processing before document content is sent to an external provider; show the selected routing before launch and record the authorization/configuration in the run manifest. Missing cost metadata yields `NA`, never an estimate presented as observed cost. Do not use mutable `latest` aliases or claim remote determinism from temperature/seed settings.

The primary comparison uses the same full workflow for all tiers; the secondary A–D study uses one preregistered reference tier, defaulting to `frontier_high`, to isolate architecture effects. Config A remains research-only and its calculated answer is never an approved result.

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

### 4.7 Model cost and tier comparison

Report model API cost per document and per run only when token counts and an attributable price schedule are available: `cost = input_tokens × input_price + output_tokens × output_price`, with cached/tool/image charges itemized where supplied. Record price schedule version/date/currency and whether amounts are measured or unavailable. Compare tier-level quality, critical-error/referral outcomes, cost, and stage/end-to-end latency on paired cases. Treat quality-cost tradeoffs as descriptive unless a decision rule was preregistered.

### 4.8 Workflow fit, method mix, and adoption context

For each pilot, record supported document/ledger types, public versus directly supplied source mix, optional ERP/other connector configuration and upkeep, user role, workflow touchpoints, supplier/preparer effort, unresolved data gaps, selected method types, and context dimensions (industry, region, business-group flexibility, procurement ownership, and cost allocation when known). Evaluate workflow fit using predeclared task completion, error, time, and reviewer feedback measures. Do not infer adoption, supplier value, lower risk, or total-cost savings from extraction metrics. Report broad-screening/hybrid workflows separately from targeted product-specific workflows.

### 4.9 Anomaly scenarios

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

## 8. End-to-end evaluation workbench

The local Streamlit workbench covers project setup and the complete workflow: select a local folder of supported EPD/PCF/PER documents; select and validate a supported ledger file; inspect source registration, parsing, and document-to-row pairing; create/review gold annotations separately from operational HITL decisions; configure model tiers and external-processing authorization; launch/monitor evaluations; inspect extraction, validation, routing, deterministic calculations, and final results; and browse run history/artifacts. Each stage has a visible state and blocking reason. Synthetic-ledger cases remain clearly marked and cannot support observed procurement-matching or workflow claims. The app never performs hidden model calls or mutation on page rerun; external/paid processing requires an explicit launch action.

Results must expose overall and tier-by-tier metrics, with breakdowns by field, document class/type, format/complexity, split, and run when denominators permit. Include quality (precision/recall/F1 and numeric/citation correctness), safety (critical false-auto-pass, referrals/abstentions), calculation (drift/replay/error), operational (stage and end-to-end latency, active review labor), model cost, and lineage completeness. Show numerator/denominator, sample counts, evidence class, and `NA`/`NOT RUN` states; do not imply unavailable metrics are zero.

## 9. Agent iteration CLI

The CLI must support non-interactive, machine-readable evaluation runs, run comparison, and artifact/report regeneration. An agent may edit versioned KIE skill files between development/validation runs and invoke the CLI again. Every invocation snapshots source hashes, input manifest/split, skill and prompt contents/hashes, model-tier mapping, parser/config, code/schema/rubric/calculator versions, settings actually supported, and outputs under a new immutable run ID. No prior run is overwritten. A multi-tier invocation creates a separate run for each tier plus a comparison record referencing those run IDs. Skill edits are agent/user controlled; the CLI does not silently rewrite skills or labels.

Held-out labels are inaccessible to iteration commands. Use development for regression and validation for skill/model decisions; allow one final held-out scoring action after the run plan is frozen, with subsequent scoring requiring a new held-out dataset/version and explicit study amendment. Failed, blocked, or partial runs must have explicit status and must not emit success-shaped metrics. Required command families and flags are specified in the 0.2 build playbook; until implemented, they are proposed interfaces rather than current runnable commands.

## 10. Run-versioned capstone artifacts

Each completed run writes an immutable, versioned artifact directory keyed by run ID. It includes the run manifest, input and annotation/split references, predictions, stage events/timings, calculation/replay outputs, and metric records. The immutable project purpose selects its output profile; directory names and per-run flags do not. Optimization projects produce a compact machine-readable tuning bundle with per-case predictions/scores, aggregate metric numerators/denominators, paired development/validation deltas across skill hashes, configuration identities, and failure records. They do not produce capstone prose or capstone export bundles. Capstone projects may generate report material and separate draft Markdown snippets for Method, Results, and Discussion, with assertion/source references to artifact paths and run IDs. Method states actual sample, annotation, splits, model/skill/parser versions, pipeline, and analysis. Results include estimates, denominators, intervals, exclusions, and failures. Discussion identifies supported interpretations and limitations without unsupported causal/population claims. Missing data produce explicit `NOT RUN`/`NA`, never fabricated values.

A separate comparison bundle is versioned against the exact run IDs it combines. Reports contain source hashes/references and rights-status metadata but do not embed raw source documents by default. Source copies stay in the access-controlled local workspace under the project's configured retention rule and remain addressable by content hash for replay while retained.

## 11. Evaluation project and artifact contracts (v1.6)

The Pydantic v2 contracts in `src/models/evaluation.py` and generated schemas named `EvaluationProject.schema.json`, `AnalysisDimensions.schema.json`, `RetentionPolicy.schema.json`, `SourceRightsRecord.schema.json`, `ExternalProcessingAuthorization.schema.json`, `CostSchedule.schema.json`, `TierProfile.schema.json`, `TierRegistry.schema.json`, `SplitPermission.schema.json`, `AnnotationPass.schema.json`, `AnnotationRecord.schema.json`, `ModelPredictionRecord.schema.json`, `OperationalHITLDecision.schema.json`, `StageOutput.schema.json`, `EvaluationError.schema.json`, `MetricValue.schema.json`, `DeterministicResultReference.schema.json`, `EvaluationRunManifest.schema.json`, `HeldOutScoringState.schema.json`, `ComparisonManifest.schema.json`, and `CapstoneArtifactReference.schema.json` are normative. Their current bundle version is 1.4.0; evaluation objects carry contract version 0.2.0. Strict models forbid unknown fields and are immutable. `EvaluationRunManifest` is deliberately distinct from the pre-existing calculation `RunManifest` schema.

An `EvaluationProject` records `RetentionPolicy`, project-level `ExternalProcessingAuthorization`, source rights records, the explicit `frontier_high`/`mid`/`low` tier set, and the one preregistered A–D reference tier. A `SourceRightsRecord` requires source ID/hash, rights/terms status, access basis, source reference, optional terms reference/hash, restrictions, and project authorization ID. `evaluation_eligible` is an independent decision: unresolved or restricted reuse rights do not by themselves decide eligibility, and eligibility grants no license or redistribution right. Source bytes are in an access-controlled workspace outside Git; exports exclude source bytes by default. Configure a retention period or require owner disposition before purge.

Each `TierProfile` must have an explicit tier classification and pinned provider, model, model version, runtime name/version, and endpoint class. `TierRegistry` requires exactly one profile for each named tier. Only configured controls listed as supported may be claimed. A dated, hashed cost source is required before cost rates can be attached. The registry does not infer tier from model naming or price. `SplitPermission` allows iteration and label retrieval only on development/validation, and shields held-out labels while reserving that split for final scoring.

Gold `AnnotationRecord` and its hashed `AnnotationPass` history are distinct from `ModelPredictionRecord`, operational `OperationalHITLDecision`, and `DeterministicResultReference`. Predictions refer to source ID/hash and optional annotation ID; operational decisions refer to prediction IDs; deterministic results refer to prediction, optional HITL decision, validated handover reference/hash, and result reference/hash. These IDs and content hashes are the join keys; records are not merged or overwritten. `StageOutput` and `EvaluationError` capture per-stage status, artifacts, hashes, and failures.

`EvaluationRunManifest` is immutable and hashed, names project/split/tier plus source-rights and ledger references, input/annotation/skill/prompt/rubric/calculator/parser/analysis-plan/profile digests, code revision, runtime and lockfile, and includes authorization, stages, errors, predictions, deterministic result references, metrics, and capstone references. Allowed run states are queued, running, complete, partial, failed, and blocked. Only complete runs may contain scored metrics; errors are explicit. Undefined metrics use `na` or `not_run` with null value, not zero. `ComparisonManifest` pins unique run IDs and corresponding manifest hashes. Cost stays absent until sourced. `HeldOutScoringState` consumes one frozen split-manifest/analysis-plan pair and links the final run; iteration interfaces must not load held-out labels. Storage must enforce the one-time transition atomically; a record alone is not an authorization to rescore.

### Project purpose and saved result dimensions

Every project declares one immutable `purpose`: `default`, `capstone`, or `optimization`. Purpose is project configuration, not a folder-name convention or run-level override. Separate project manifests may reference the same corpus but keep artifact roots and reporting policies distinct. Default is the normal daily mode and writes core evidence and aggregate metrics, without verbose per-case score files or purpose-specific reports. Optimization retains per-case tuning scores and skill-version comparisons in a machine-readable report. Capstone alone generates capstone report-back artifacts. Artifact/report generation is local deterministic code and does not make LLM calls or consume inference tokens. Saved metrics carry a declared analysis taxonomy: document type (`construction_epd`, `it_equipment_pcf`, `it_equipment_per`, `unknown`), field, tier, split, source format/media type, native-versus-scanned status, and versioned/preregistered complexity class. PCF and PER remain distinct. Every slice includes its sample count and metric denominators; empty or undefined slices are `NA`/`NOT RUN`, and low denominators remain visible rather than being silently suppressed.

### Migration and compatibility

See [`EVALUATION_CONTRACT_MIGRATION.md`](EVALUATION_CONTRACT_MIGRATION.md). Existing Phase 6 manifests and run artifacts remain byte-for-byte unchanged. Historical records may be read through their original schemas and may be wrapped by a separate migration envelope containing the original artifact hash, detected legacy version, migration timestamp, and unmapped fields. Missing rights, terms, authorization, tier, stage, or annotation facts remain unknown/unavailable; migration must not invent them, retroactively apply 0.2 rights gates, or claim they were never in force. SPEC_05 v1.3 remains the historical record of its then-current rights and evaluation decisions; v1.4's 0.2 decisions superseded conflicts, and v1.5 adds serialization contracts without rewriting either decision record. Migrated records are not scoreable as new runs until required current-run fields are explicitly supplied.
