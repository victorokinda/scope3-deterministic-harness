# Evaluation and Ablation Playbook

**Status:** Protocol draft; real-corpus evaluation is blocked. No reviewed real corpus, model matrix, corpus command, saved prediction scorer, or benchmark output is present. This document does not claim an evaluation has run.

**Study decisions:** See [Phase 7 Evaluation Decisions](../specs/PHASE_7_EVALUATION_DECISIONS.md). KIE is primary; the target is 40 documents; unresolved public-access source and synthetic-ledger fallbacks are explicit and separately reported.

**Authority:** `specs/SPEC_05_Evaluation_Ablation_and_Testing.md` and `specs/RESEARCH_REQUIREMENTS_TRACEABILITY.md` govern. Then apply versioned contracts and phase prompts, `docs/05_Architect_Orchestration_Playbook.md`, and the historical authoring guide `docs/prompts/task7.md`. Conflicts are explicitly escalated below.

## 1. Readiness and entry criteria

Playbook authorship, offline synthetic fixture inventory, and real-corpus scoring are separate activities. The current command `uv run scope3-harness evaluate --offline --config D --split synthetic` lists synthetic fixtures and reports `metrics: null`. It is not a scored smoke benchmark. The loader rejects real splits, and the evaluation runner refuses non-synthetic data. Real-corpus scoring requires all applicable gates below to pass and a corpus-scoring implementation to be reviewed. `BLOCKED` means a prerequisite is absent; `NOT RUN` means it has not been checked. Neither is a pass.

The statuses below are the documentation-time assessment. “Architect” is owner for every blocker, per the project direction.

| # | Gate | Status | Evidence/artifact needed | Current evidence and owner/action |
|---|---|---|---|---|
| 1 | Freeze scope and contracts | BLOCKED | Signed run plan with SPEC/schema/skill/prompt/rubric/config versions and approved deviations | SPEC_05 v1.3 and code versions exist, but no frozen run manifest. Exact corpus counts by class/complexity remain to be proposed after discovery and frozen before selection. |
| 2 | Reproducible environment | BLOCKED | Commit, lockfile hash, Python/runtime, parser/config and dependency versions | `pyproject.toml`/`uv.lock` exist; Python 3.11.18 and `.venv` were present, but `uv` was absent from PATH. No run freeze. Architect supplies/records reproducible invocation. |
| 3 | Provider controls recorded honestly | BLOCKED | Config A–D provider/model IDs and supported inference controls per run | `src/evaluation/model_matrix.yaml` is empty. `.env.example` is not evidence of observed provider controls. Architect approves matrix before any remote calls. |
| 4 | Deterministic divide holds | NOT RUN | Architecture guard result, calculator dependency boundary, Decimal/runtime metadata | Source and `tests/arch/test_deterministic_divide.py` exist; no guard was run for this documentation task. Architect records result in a future run. |
| 5 | Repeat/replay evidence | NOT RUN | Identical validated handover repeats, canonical result/hash equality, manifest verify/replay and tamper cases | Source and historical progress statements exist; no fresh command output is recorded here. Architect collects exact evidence. |
| 6 | Verifiable lineage | BLOCKED | Frozen context/canonicalization, hashes, citations, control metadata, selection/override events, trace, output/replay verification | Contracts/source exist, but no corpus-run lineage package exists. Architect prepares and reviews one. |
| 7 | Source provenance, rights status and ground truth | BLOCKED | Target-40 candidate/source register, rights status, source/terms URLs, hashes, open-rights shortfall evidence for any fallback, ledger class, labels, and delayed second pass | No candidate corpus or labels exist. Apply open-rights-first; label unresolved public fallback separately, without describing it as rights-cleared. Use authorized real ledger rows when available; otherwise marked synthetic rows for KIE only. |
| 8 | Preregistered design | BLOCKED | Frozen case/split manifests, inclusion/exclusion, labels, manual protocol, model matrix, metrics and analysis plan | This playbook defines a draft protocol; no corpus IDs, approved split manifest, or model matrix exists. Architect signs the frozen plan. |
| 9 | Coverage and limitations | BLOCKED | Counts by category, format, language, method/standard, parse type, complexity and split | No real corpus exists to count. Architect reviews final coverage and limitations before scoring. |
| 10 | Safe operational review workflow | BLOCKED | UI actor/access review, immutable override checks, export/minimization and incident owner | Local reviewer ID is attribution, not authentication, per project progress; no real-data operational review evidence. Architect reviews controls and authorizes any real-data loading. |

Phase/tag reconciliation: Git history shows Phase 6 merged to `main` at `ddf91eb`; tag `v0.1-phase6` is on merge parent `ea5a106`. The orchestration playbook mapping now reflects the latest existing tags, including the highest suffix where a phase has multiple tagging attempts. Phase 0's tag remains on a commit outside current `main` ancestry. No tags were moved or created.

## 2. Corpus, rights, and ground truth

### 2.1 Authorized universe and sampling

SPEC_05 targets 30–50 verified industrial/construction EPDs and IT equipment PCFs/PERs; this study targets 40. Seek both construction and IT documents, including IT PCFs and PERs where suitable sources exist. Exact class and complexity counts will be proposed after candidate discovery and frozen before final selection. Do not use the historical EPD-only or 40/40/20 quotas. Report actual composition and make no representativeness claim.

For each candidate record category (construction EPD / IT PCF / IT PER), issuer/program operator, standard/method, geography, language, publication/validity, native/scanned/HTML/XLSX format, complexity, product family, boundary/modules, indicator, bridge availability, and annotation status. Include clean, multi-product/variant, disaggregated module, scientific notation, alternate scenario, and ambiguous/unsupported cases when source evidence permits. Missing bridges and unsupported mappings are valid abstention cases; never fabricate a bridge to fill a quota. Report every exclusion and reason.

### 2.2 Rights, provenance, minimization

Use `docs/prompts/agent_corpus_acquisition.md`. Prioritize clear open-use sources. If the eligible open-rights pool is insufficient to reach 40, the approved last-resort study exception permits genuine publicly accessible documents with unresolved reuse/retention terms. Exclude sources with a known explicit prohibition and never bypass access controls. Record source/terms URLs, access date, artifact hash, storage restrictions, and the shortfall rationale. Mark them `rights_unresolved_public_fallback`; do not call them rights-cleared, infer a license, or redistribute them. Report open-rights and fallback groups separately. This is a study-policy exception, not a legal conclusion.

Store source artifacts outside Git in an approved access-controlled location. Keep minimized manifests and hashes in the approved evaluation store; do not expose supplier-sensitive ledger data, personal data, API keys, or signed URLs in logs. Gate 7 remains blocked until a candidate register documents the open-rights shortfall trigger, rights statuses, hashes, storage handling, and any fallback rationale.

Seek an authorized real ledger row identifying the actual product/variant and quantity/unit. If unavailable, pair a representative synthetic ledger row with the document for primary KIE evaluation, mark it `synthetic_ledger`, and do not imply an observed purchase. Synthetic-ledger cases do not support ledger-matching, procurement workflow, or real ledger-quality claims; report them separately.

### 2.3 Labels, annotation, adjudication, splits

The project owner is the sole annotator for this study. Label identity, variant, declared unit, conversion property, indicator, lifecycle value, boundary/module, scenario, geography/date/method, citation, expected route, and expected calculator result or typed exception. Preserve raw text and cite source locations. After a delay, conduct a second pass over every label without viewing model predictions; record timestamps, changes, rationale, and annotation version. This is self-review, not independent annotation or adjudication; disclose the limitation. Unresolved fields are `unmapped`/abstention with reason and severity, never coerced to zero. Label whether review is required and whether a defect is critical. Do not expose held-out rationales/labels to prompt, skill, rubric, model, or threshold tuning.

Assign splits by document or product family to prevent leakage. Development supports implementation; validation supports threshold/configuration selection; held-out labels are opened once for final scoring after the freeze. Record grouping rule, seed or deterministic assignment procedure, manifest hash, and exclusions. SPEC_05's 30–50 target is small and purposive; report uncertainty and avoid population-level representativeness claims.

### 2.4 Proposed annotation record (not yet a runtime contract)

This JSONL record is a proposed evaluation-label wrapper. Nested claims/citations should validate against `EPDExtractionResult`/`SourceCitation`; handover and outputs should use `ValidatedCalculationInput`, `CalculationResult`, and lineage contracts. It is not yet accepted by `src/evaluation/dataset.py`.

```json
{
  "record_schema": "scope3-eval-label/0.1",
  "evidence_class": "synthetic_example",
  "case_id": "SYN-001",
  "document": {
    "document_id": "synthetic-doc-001",
    "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "category": "construction_epd",
    "source_uri": "synthetic://fixture/clean-epd",
    "rights_status": "synthetic",
    "product_family_id": "synthetic-family-1",
    "format": "synthetic_pdf",
    "complexity": ["combined_a1_a3", "mass_declared_unit"]
  },
  "ledger": {
    "ledger_row_id": "synthetic-row-001",
    "quantity_raw": "2",
    "quantity": "2",
    "purchase_unit_raw": "kg",
    "purchase_date": null,
    "reporting_year": 2026,
    "synthetic": true
  },
  "labels": {
    "product_variant": {"status": "mapped", "value": "synthetic-product", "citation_ids": ["syn-cite-1"]},
    "declared_unit": {"status": "mapped", "value": "1 kg", "citation_ids": ["syn-cite-1"]},
    "indicator": {"status": "mapped", "value": "GWP-total", "citation_ids": ["syn-cite-1"]},
    "lifecycle_values": [{"status": "mapped", "module": "A1-A3", "value": "0.50", "unit": "kg_CO2e/kg", "display_decimals": 2, "citation_ids": ["syn-cite-1"]}],
    "conversion_properties": [],
    "expected_route": "automatic_eligible",
    "critical_defect": false,
    "expected_calculation": {"status": "synthetic_expected_only", "total_kg_co2e": "1.00", "exception_code": null}
  },
  "citations": [{"citation_id": "syn-cite-1", "page_number": 1, "bbox": [10, 20, 100, 40], "text_excerpt": "Synthetic GWP-total A1-A3 0.50 kg CO2e/kg"}],
  "manual_baseline": {"reviewer_id": "synthetic-reviewer", "active_seconds": 0, "stage_seconds": {"find_value": 0, "mapping_classification": 0, "unit_boundary_decision": 0, "citation": 0}, "quality_passed": true},
  "annotation": {"annotator_id": "synthetic-owner", "second_pass_complete": true, "status": "synthetic_only", "version": "0.1"},
  "split": "synthetic"
}
```

For real records, require source/terms URLs, truthful rights status (including `rights_unresolved_public_fallback` where applicable), source artifact hash, full citation coordinate frame/page dimensions, annotator identity under access control, first/second-pass status/version, and `development|validation|held_out_test`; null is allowed only where contract semantics support unknown/absent. A synthetic ledger row must be explicitly labeled. Validate field enums and nested contract consistency before freeze.

### 2.5 Timed manual baseline

The timed baseline covers document interpretation only: identify product/variant, extract and classify relevant values, record units/boundaries/citations, and state abstention where needed. It excludes ledger matching and downstream workflow. Train the project-owner annotator on a separate practice set. Start timing when the source document is available and stop when the interpretation record is complete. Record active seconds for finding claims, mapping/classifying, unit/boundary decisions, and citations; record interruptions separately. Compare quality under the same label rubric. This single-reviewer timing is a within-study observation, not a population estimate.

## 3. Configurations and execution

### 3.1 A–D design

Run the same frozen cases, source artifacts, ledger rows, selected metric/boundary/category labels, and parse artifact policy in each configuration. Save case-level input hashes, exact run/config versions, parser artifact IDs, model/runtime metadata, predictions, per-stage events, errors, and timing.

| Config | Intended comparison | Current implementation boundary |
|---|---|---|
| A | End-to-end unconstrained LLM baseline; research-only, never production approved | Descriptor exists. No remote end-to-end runner/model matrix is configured. |
| B | Single extraction and deterministic calculation without judge/retry | Descriptor and offline fixture inventory only; no corpus execution. |
| C | B plus judge/retry | Descriptor and offline fixture inventory only; no corpus execution. |
| D | C plus triage threshold and review workflow | Descriptor and offline fixture inventory only; no corpus execution. Threshold 0.90 is an engineering rubric score, hard gates veto it, and it is not calibrated probability. |

### 3.2 Commands verified against source/help

At documentation time `uv` was absent from PATH, so `uv run` could not execute. The existing environment did render CLI help with `.venv/bin/python -m src.cli`. Its relevant syntax is:

```sh
uv run scope3-harness --help
uv run scope3-harness evaluate --help
uv run scope3-harness evaluate --offline --config D --split synthetic
uv run scope3-harness ui-smoke
uv run scope3-harness contracts validate
uv run scope3-harness calc fixture clean-a1-a3
uv run scope3-harness extract fixture clean-a1-a3 --offline
```

Only the `evaluate` help options were inspected directly: required `--config`, optional `--offline`, `--split` default `synthetic`. The source confirms no `--repeat`, corpus path, corpus split, or report-output argument. Do not issue the commands above as evidence of execution in this review. For offline fixtures, use `make ablation` or the single synthetic evaluate command after dependencies are available; both are inventory/smoke behavior and produce no metrics. `make ui` launches Streamlit and needs the `ui` extra; `ui-smoke` needs that extra as well. Config A–D model-backed calls must not be attempted with the current empty matrix.

Real scoring requires new reviewed implementation: a dataset/manifest loader for approved real splits, staged execution orchestration, immutable predictions/events, a scorer that joins frozen labels, and report generation. Do not invent a CLI flag before that interface exists and is verified.

### 3.3 Cache, repeats, failures, and review

Record parsing cache key/material for each artifact. Reusing a parser artifact across configs is valid only when source hash, parser/version/configuration and captured content match; label this shared upstream work consistently. Keep model response caches, judge retries, and config-specific outputs isolated by run/config/case/model/prompt hashes. Do not let outputs or annotations from one config become another config's inputs. Freeze whether extraction is one pass per case or repeated inference before testing; remote inference repeats measure model variability, not calculator drift.

Calculator determinism repeats use the exact same validated handover and pinned calculator/environment. Save each canonical result/hash and compare with the reference. Model retries are limited by the contract; capture attempts and failures. A blocked case emits an explicit error/abstention record and no success-shaped score. Preserve automatic-only metrics separately from reviewer-corrected outcomes, reviewer time, and overrides. Reviewer-approved abstention remains abstention.

Before an eventual real run, hash/record commit, lockfile, schema bundle, skills/prompts, rubric, parser config, model matrix, corpus/split manifests, annotation version, and analysis plan. Record only actual provider controls. Temperature zero and seed do not establish remote inference determinism.

## 4. Metrics and analysis

Field-level KIE metrics are the primary endpoint. Routing, calculation/replay, lineage, and timed manual document interpretation are supporting endpoints and safety checks. Use `src/evaluation/metrics.py` semantics as the present implementation baseline. For every statistic report numerator, denominator, number of independent documents/families, exclusions, and undefined-denominator handling. Current helpers use exact object equality for fields; no tolerance comparator is implemented.

### 4.1 Field extraction

For each predeclared field/comparator, `TP = correct non-null predictions`, `FP = incorrect/unexpected non-null predictions`, `FN = expected non-null values not correctly predicted`; `P=TP/(TP+FP)`, `R=TP/(TP+FN)`, `F1=2PR/(P+R)`. Existing helper returns `None` when a denominator or P+R is zero. It treats exact equality as the comparator, so raw strings/Decimal canonicalization must be decided and versioned before scoring. Report per-field and micro/macro summaries by document class, format, and complexity where denominators permit. Do not use a blanket `1e-4` epsilon: numeric tolerance must follow source display precision and be preregistered per field. For displayed value with `d` decimal places and stated rounding to nearest, a candidate half-unit interval is `±0.5×10^-d` in the source unit; document policy and conversion effects before adopting. Source value and output calculator precision are distinct.

### 4.2 Calculation accuracy and drift

For accepted calculation cases, report exact Decimal match against expected handover result, absolute error `|ŷ-y|`, and relative error `|ŷ-y|/|y|` only when `y != 0`; zero-reference cases use absolute error and are excluded from relative-error denominator with count reported. Do not substitute MAPE with silent zero handling. Distinguish a source-display tolerance comparison from deterministic replay equality.

For `R` repeated outputs from one identical validated handover, `drift_rate = count(output_r != reference_output)/R`; R must be selected in the approved run plan. Also report canonical byte/hash equality and absolute/relative error. This estimates calculator replay behavior only. Extraction variability, judge retries, route changes, and human correction are separate endpoints.

### 4.3 Triage and assurance failures

Define gold-positive as “review required or hard defect present”; prediction-positive as referred, blocked, or abstained before calculation under the preregistered route rule. Report TP/FP/FN/TN and per-class counts. `critical_false_auto_pass_rate = critical defects passed automatically / all gold critical-defect cases`; `referral_rate = referred cases / eligible cases`; `over_referral_rate = valid cases referred / all gold-valid cases`. Undefined denominators are `NA`, never zero. A critical false auto-pass is explicitly an assurance failure even if aggregate F1 is high. A reviewer-approved abstention is not an automatic success.

The threshold is the current fixed engineering rubric score `theta >= 0.90` plus hard gates. Threshold sweep or ROC analysis is not implemented. Any threshold selection must use validation only and be frozen before opening held-out labels; report calibration separately before calling a score a probability.

### 4.4 Latency, effort, and cost

Measure elapsed wall time from accepted input to result/queue state, with parse, extraction, judge, calculator, and review wait separated. Report count, median, p90, failures, cold/warm cache. Manual and system active labor use matched tasks: `effort_reduction = (manual_active_seconds - system_active_seconds)/manual_active_seconds`; require positive manual time. If reporting effective time, define whether queue/wait is included; do not multiply a global referral rate by a retrospective average without uncertainty. Token/API cost is `sum(input/output tokens × applicable unit price)` for provider calls, with dated source/currency and missing-price cases marked NA; no cost is available for the current offline runner.

### 4.5 Lineage and statistical uncertainty

Per output `LCS = present required lineage items / required lineage items`, where required items are frozen in advance: source and ledger hashes, parser artifact/config, cited claims, model/prompt/skill/schema/rubric versions, validator/judge/retry records, route and selection/override events, handover digest, calculation trace/version, output, and replay status. Report per-case and aggregate distribution plus missing-item classes. A calculated output missing a required safety item is a hard failure, not repaired by a high mean.

Report 95% intervals with the independent sampling unit documented. For proportions use Wilson intervals; for paired config differences use paired bootstrap resampling at document/product-family cluster, preserving same-case pairing. If enough independent clusters do not exist, state that interval estimates are unstable. Keep confirmatory preregistered comparisons separate from exploratory subgroup analysis. Never tune on held-out data.

## 5. Stress tests

Run only against synthetic fixtures until real-corpus readiness is approved. Preserve each adversarial input, expected typed route/result, observed output, and regression reference.

1. **Silent unit trap:** swap emissions-unit labels (`kg`, `t`, `g` CO2e) in synthetic tables; verify unit mismatch/unsupported mapping fails closed, not a plausible scaled result.
2. **MND/absent module:** use MND, blank, or missing lifecycle modules; verify no substitution of zero and route to typed unmapped/abstention state.
3. **Missing physical bridge:** pair mass ledger activity with area/volume declared unit without supported cited bridge; verify exception/abstention and review route. No mandatory invented density or `ERR_MISSING_DENSITY_BRIDGE` assumption where no bridge contract exists.
4. **Physical activity vs spend proxy:** this is secondary and exploratory. The acquisition agent must source a credible, versioned U.S. or EU EEIO factor set and document source, factor/table ID, year, currency/price basis, geography, sector mapping, boundary, and all normalization assumptions. Match geography to the real ledger; for synthetic/no-geography ledger use U.S. and disclose. Compare only when both methods apply to the same activity. Report observed differences in either direction; make no predicted green-premium/distortion claim.
5. **Cross-model sensitivity:** future remote Config D runs across two pinned models require approved provider access, immutable IDs/versions, supported-control capture, same cases, isolated caches, and cost/rights review. No such run is available now.
6. **Determinism and corrupt-input fuzzing:** synthetic property/failure cases only; test invariant preservation, parser rejection, schema failure, event/hash mutation detection, and identical handover replay. Fuzzing must fail closed; never use fuzz output as gold corpus evidence.

## 6. Project-defined assurance and lineage review

This is a project mock review checklist, not ISSA 5000/ISO 14064-3 compliance, certification, or professional assurance. If external criteria are later used, cite exact publication/version/paragraph and obtain qualified review. Record each row `PASS`, `FAIL`, or `NA`, evidence URI/hash, reviewer, date, and rationale; missing evidence is not PASS.

| Check | Evidence to inspect |
|---|---|
| Source rights/provenance and raw SHA-256 | Source register, access terms, acquired artifact hash/size, capture date |
| Document identity and product/variant match | Registry, model/SKU, issuer/report ID and evidence-backed human match review |
| Citation supports each accepted value | Source page/table/cell, text excerpt, claim-to-citation link |
| Crop/coordinate validity | Page dimensions, coordinate frame, in-bounds box and visual review; IoU only if a gold box protocol is defined |
| Schema, unit, boundary and bridge validity | Contract validation output, explicit mapping evidence, typed exceptions for unsupported bridge |
| Deterministic calculation replay | Validated handover hash, formula trace, calculator version, repeated canonical result/hash |
| Event/manifest integrity | Event-chain and manifest verification, tamper test, context/canonicalization versions |
| Reviewer edits remain immutable | Before/after extraction/result IDs, reason/rationale, actor attribution, appended override event |
| Data minimization and credential safety | Storage/access controls, redacted logs/manifests, secret scan/policy review, retention decision |
| Limitations and exception reporting | Failure/abstention register, corpus coverage, unsupported source types and unverified adapters |

## 7. Publication outputs

The repository has no `generate_capstone_outputs.py`, corpus scorer, or frozen real predictions. These are specifications for future implementation only. Generate from saved predictions, frozen labels (including single-annotator/second-pass metadata), run metadata, and immutable event artifacts; never hand-enter results. Current output status is `NOT RUN — NO REAL HELD-OUT DATA`.

Proposed artifacts: `run_manifest.json`; `case_predictions.jsonl` (one row per case/config/run, with raw/canonical field predictions, citations, route, handover/result hashes, error/abstention, stage timings, model/runtime metadata); `metric_summary.json` (metric version, denominator, estimate, interval, split, evidence class); tables for corpus composition, field metrics, calculation/replay, triage, latency/labor/cost, and lineage; figures for paired config differences, validation threshold/referral/error tradeoff, and exploratory activity-vs-spend cases. Include synthetic marker on every synthetic output. Suppress real-performance prose and charts when held-out real labels are unavailable. The output schema must be validated and versioned before implementation.

## 8. Limitations and reporting template

For every report, complete:

```text
Evidence class (synthetic / real held-out / mixed):
Corpus counts and construction/IT composition; format, language, method, geography:
Source rights, provenance, minimization and adjudication status:
Split assignment and independent sampling unit:
Models/providers, immutable IDs, observed controls and mutable-backend limits:
Configs/run IDs, code/lock/schema/skill/prompt/rubric hashes:
Metrics, denominators, intervals, exclusions and zero-denominator cases:
Automatic-only results; human-corrected results; abstentions and critical false-auto-passes:
Manual protocol, reviewer experience, active labor, queue time:
Parser/sector/format limitations and untested adapters:
Failures, negative results, deviations and unresolved policy decisions:
External assurance perspective (if none, say none):
Claims suppressed because real held-out data are unavailable:
```

Current blockers include corpus acquisition and source-by-source rights/provenance records; class/complexity counts and family-level splits still to be frozen after discovery; ledger availability (real preferred, synthetic fallback permitted for KIE); the sole annotator's first and delayed second pass; model matrix/provider access; corpus execution/scoring/report implementation; fresh gate evidence; and operational review for real documents. No benchmark or model-backed run was performed for this playbook.
