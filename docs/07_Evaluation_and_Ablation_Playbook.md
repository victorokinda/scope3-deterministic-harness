# Evaluation and Ablation Playbook

**Protocol version:** 0.2
**Authority:** `specs/SPEC_05_Evaluation_Ablation_and_Testing.md` v1.6; `specs/PHASE_8_0_2_BUILD_DECISIONS.md`
**Build instructions:** [`08_0.2_Evaluation_Build_Playbook.md`](08_0.2_Evaluation_Build_Playbook.md)
**Current status:** See the [Phase 0.2 as-built draft](09_0.2_As_Built.md). Real-corpus scoring has not been run; no provider was contacted during the workbench build.

## 1. Purpose and comparison design

This playbook defines evaluation protocol, not evidence of a completed study. A local project workbench and saved-run reporting are committed in current `main`; consult [current CLI help](08_0.2_Evaluation_Build_Playbook.md#5-current-cli-and-ui-interface) and the [0.2 as-built draft](09_0.2_As_Built.md) for executable behavior and limits. Project evaluation launch is currently through the UI; project `evaluate run` and `list` CLI commands are absent. Real-corpus scoring has not been run.

The **primary comparison** runs the same production extraction/validation path on the same selected cases with three explicitly configured model profiles: `frontier_high`, `mid`, and `low`. The comparison is paired only when its saved run inputs are compatible; the current runner stores child metrics and compatibility status but does not calculate paired differences. The **A–D architecture ablation** remains secondary and requires one explicitly selected reference tier; there is no default tier. Config A remains research-only.

The primary KIE endpoint and supporting safety/operational measures are defined in SPEC_05. The target remains 40 purposively selected construction EPDs and IT equipment PCFs/PERs; report actual composition and do not force category quotas or claim representativeness. Real and synthetic evidence, real and synthetic ledger pairings, automatic and human-corrected outputs, and primary and secondary comparisons remain separate.

## 2. Data eligibility, provenance, and retention

Evaluation does not require free-use or redistribution rights. A document can be evaluated when the project has an authorized access route and processing basis, even where terms do not grant reuse or redistribution. Record `rights_status` (`open_use`, `permission_required`, `prohibited`, `unresolved`, `owner_supplied`, or `unknown`), source and terms references, access date/route, artifact SHA-256, project authorization basis, and restrictions. Rights status is metadata, not a harness inclusion gate, and evaluation eligibility makes no rights determination beyond this project policy. Never bypass access controls.

Keep raw source copies in a project-configured access-controlled local workspace when needed for parsing or source-level replay; keep the workspace outside Git. Set a retention rule in project metadata. Retain copies while their runs are designated replayable, then purge only after the configured period or explicit project-owner disposition. Record purge events and retain the hash/provenance metadata. Reports and comparison bundles contain hashes/references, not raw documents or restricted ledger rows, by default. After source purge, source-level replay is unavailable; deterministic recalculation may still use a stored validated handover.

Use an authorized real ledger row where available. A representative synthetic ledger can be paired for KIE evaluation, marked `synthetic_ledger`; it cannot support ledger-matching, ledger-quality, or observed workflow claims. Keep source document category and ledger evidence class visible in every metric/report.

The corpus agent must follow [agent corpus acquisition instructions](prompts/agent_corpus_acquisition.md). It prepares candidates and provenance only; it does not annotate, call models, score cases, or assign held-out splits.

## 3. Annotation and split protocol

For each case, record product/variant, declared unit, conversion properties, indicator, lifecycle value/module, boundary, scenario, geography/date/method, citations, uncertainty/abstention, expected route, critical-defect status, expected calculation or typed exception, and annotation version. Preserve raw source text and source coordinates. An unsupported value remains unmapped/abstained, never zero.

The study default is project-owner first-pass annotation plus a delayed second pass without model predictions. Record annotator ID under access control, timestamps, changed fields, rationale, and final label version. This is self-review, not independent annotation or adjudication. The schema supports additional annotators; if used, record independent pass status, disagreements, adjudicator, and resolution. Gold labels, model predictions, and operational HITL edits are separate versioned records.

Group cases by product/document family so related documents cannot cross splits. Freeze case IDs, family mapping, split assignment method/hash, inclusion/exclusion, label version, and analysis plan before tuning. Use development for implementation/regression, validation for skill/model decisions, and held-out labels once after final freeze. Iteration tools must not expose held-out labels or rationales. Re-scoring requires a new approved dataset/split version and an amendment.

If a real manual baseline is collected, time document interpretation only: identify product/variant, extract/classify fields, make unit/boundary/citation decisions, and state abstention. Exclude ledger matching and downstream workflow time. Record task protocol, reviewer experience, active time by subtask, interruptions, and quality under the same rubric.

## 4. Model profiles and execution

Configure the exact provider/model ID and version/digest for each tier. Tier assignment is explicit project metadata, never inferred from model name, size, price, or catalog. Capture request date/region, endpoint, structured-output support, temperature/seed and other controls only when supported, token counts, and mutable backend limitations. Never use `latest` for scored runs. Temperature zero or a seed does not establish remote determinism.

Before any document content is sent to an external provider, the project owner enables external processing in project configuration. The UI displays the selected provider/model routing before launch; the run manifest records the authorization setting and exact route. Offline CI uses deterministic fakes and makes no network or paid calls.

For the primary tier comparison, run all three profiles through identical pipeline stages, case IDs, parser artifacts, skill/prompt/rubric versions, thresholds, calculator, and analysis plan. Model outputs and retries are isolated per run/tier. Reuse parsing only when source and parser/configuration hashes match. A batch produces a distinct immutable run ID per tier plus a comparison record listing those IDs.

For secondary A–D ablations, explicitly select and preregister one reference tier before execution; there is no default tier. A is unconstrained end-to-end LLM research baseline only; B is single-pass KIE plus deterministic math; C adds judge/retry; D adds the 0.90 engineering routing threshold and review. The current retry action is manual and explicit, capped at three total attempts, and held-out retries are disabled. Report automatic-only and human-corrected results separately. Reviewer-approved abstention is not automatic success. Do not combine tier effects with architecture effects in one comparison.

### 4.1 Agent-led skill iteration

The agent may edit KIE skill files between development/validation runs. It invokes a new run, reviews saved metrics/errors, edits a skill, then reruns. The CLI snapshots the skill and prompt content/hash for every run; it does not edit skills or labels. Each iteration creates a new run ID. Compare runs by exact case set and identify changed skill/prompt/model/config hashes. Do not tune with held-out data. The CLI must return structured status and artifact paths and preserve partial/failed runs as failures, not zero-filled scores.

### 4.2 Current implementation interface

The current CLI includes the saved-run report, verification, and comparison commands:

```sh
scope3-harness evaluate report RUN_ID --project PATH
scope3-harness evaluate verify RUN_ID --project PATH
scope3-harness evaluate compare RUN_ID... --project PATH
scope3-harness ui-smoke
```

Project evaluation launch and local workflow are performed through the Streamlit UI; the CLI does not yet have project `run` or `list` commands. The legacy `evaluate --offline --config A|B|C|D --split synthetic` command reports synthetic fixture inventory and does not score model performance. See the [0.2 as-built draft](09_0.2_As_Built.md) for limits and gates.

## 5. Run artifacts and capstone snippets

Every run writes to a new immutable directory keyed by run ID. At minimum save: validated run manifest; input/source/ledger/split/annotation references and hashes; per-case predictions; stage events, errors, and timings; calculation/replay records; metric JSON and CSV; lineage verification; and generated report text. Save each tier separately. A comparison bundle identifies exact child run IDs and paired case set. `report` regenerates prose/tables from saved artifacts and never reruns models.

Each run produces draft Markdown files for capstone Method, Results, and Discussion:

- **Method:** actual sample and evidence classes, annotation/pass setup, split, model tier and exact ID, skill/prompt/parser/calculator versions, pipeline/configuration, metrics, software/runtime, and external-processing setting.
- **Results:** computed estimates, numerators/denominators, confidence intervals, independent family count, cost/latency when measured, referrals/critical errors, calculation/replay, lineage, exclusions, and failures.
- **Discussion:** interpretation limited to observed comparisons, negative/failure patterns, annotation/sample/provider limitations, rights/access context, synthetic-ledger boundaries, and unsupported generalization.

Every material claim references its run ID and metric/artifact path. Missing data are explicitly `NA` or `NOT RUN`; absence of held-out real labels produces `NOT RUN — NO REAL HELD-OUT DATA`. These drafts require human academic review. Do not overwrite edited report text; create a new artifact version.

## 6. Metrics and analysis

Report numerator, denominator, independent document/product-family count, evidence class, exclusions, and zero-denominator handling for every measure. Undefined values are `NA`, never zero.

| Dimension | Required measures |
|---|---|
| Extraction quality | Field-level P/R/F1, exact/canonical match, citation support, numeric fidelity; micro/macro and field/category/type breakdowns. Comparator and any display-precision tolerance are versioned and preregistered. |
| Tier comparison | Paired per-case differences in quality, critical defects/referrals, latency, and attributable cost. Report model ID/version and any unavailable cost/controls. |
| Routing/safety | TP/FP/FN/TN for review-required cases; per-class precision/recall; referral and over-referral; critical false-auto-pass count/rate. A critical false-auto-pass is an assurance failure. |
| Calculation | Expected Decimal match, absolute and relative error where defined, method/category conformance, identical-handover drift and canonical output/hash equality. Separate calculator drift from extraction variability. |
| Operations | Stage and end-to-end wall time, median/p90, failures, cold/warm cache; active human time separate from queue/wait; matched-task effort reduction when a valid baseline exists. |
| Cost | Input/output token counts × dated provider price schedule, including available cached/tool/image charges. Record currency and price source/date. Missing data = `NA`. |
| Lineage | Required item completeness by case and run; missing-item distribution; event/manifest verification and replay status. A calculated result missing a required safety item is a hard failure. |

Use Wilson intervals for proportions and paired bootstrap at document/product-family cluster for paired differences when cluster counts support it. Report instability when sample size is too small. Keep confirmatory analyses separate from exploratory subgroup analysis. Use held-out data once. Do not call theta a calibrated probability without calibration evidence.

Candidate thresholds in SPEC_00/SPEC_05 (including F1, referral, latency, effort, and 100% lineage targets) remain hypotheses until supported by measured held-out results. Zero calculator drift and deterministic replay are engineering invariants for fixed validated inputs, not evidence of extraction accuracy.

## 7. Stress tests and safety review

Run synthetic cases during build; do not use synthetic outcomes as real benchmark performance.

1. **Unit trap:** incompatible mass/activity/emissions unit labels must fail closed.
2. **Missing or MND module:** never convert MND, blank, or absent modules to zero.
3. **Unsupported bridge:** absent/uncited physical bridges remain typed errors/abstentions.
4. **Activity versus spend:** exploratory only, with documented EEIO source, factor/table ID, year, currency, geography, sector mapping, boundary, and normalization evidence. Report either direction; predict no green premium.
5. **Cross-tier sensitivity:** same cases/full pipeline, exact tier IDs, isolated caches, paired reporting, cost and latency metadata.
6. **Corrupt inputs/replay:** malformed files, invalid schema/citations, event/hash mutation, failed provider response, and identical handover replay must fail safely or reproduce exactly.

The assurance checklist is project-defined, not ISSA 5000/ISO 14064-3 certification or professional assurance. For each check record PASS/FAIL/NA, evidence URI/hash, reviewer, date, and rationale: source provenance/hash and authorization; product/variant match; citation support and crop validity; schema/unit/boundary/bridge; deterministic replay; event/manifest integrity; immutable reviewer history; data minimization/credential safety/retention; and limitations/exceptions.

## 8. Report template and current blockers

```text
Run/comparison ID and status:
Evidence class; corpus size and independent product-family count:
Construction/IT document counts, formats, methods, languages, and exclusions:
Rights/access statuses, project authorization, retention rule, source availability:
Ledger evidence class (real/synthetic) and claims excluded for synthetic rows:
Annotation count, pass history, adjudication, and limitation:
Split and held-out consumption status:
Tier profiles, provider/model IDs, supported controls, and mutable-backend limits:
Primary tier comparison runs; secondary A–D reference tier/configuration:
Field metrics, denominators, intervals, failures, and critical false-auto-passes:
Cost, latency, active labor, calculation/replay, and lineage:
Generated Method/Results/Discussion artifact paths and template version:
Unsupported formats/sectors, negative findings, deviations, and unresolved limitations:
Claims withheld because held-out evidence is unavailable:
```

At publication, current blockers must be replaced with actual evidence: implementation and review of the 0.2 runner/UI/report generator; source/ledger acquisition and authorization; labels and delayed second pass; frozen family split; exact tier profiles; frozen analysis plan; synthetic gate output; and operational retention/export review. No real benchmark, provider-backed tier comparison, or capstone result is claimed by this document.
