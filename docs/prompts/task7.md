# Task 7 — Evaluation authoring guide (as-built)

> **Historical authoring prompt:** Its 2026-11-19 open-rights-first fallback protocol and single-model primary comparison are superseded for 0.2 by `specs/PHASE_8_0_2_BUILD_DECISIONS.md` and `docs/08_0.2_Evaluation_Build_Playbook.md`. Keep this file as provenance for the earlier Phase 7 authoring task; do not use it as the current evaluation contract.

## Purpose and authority

Produce an executable evaluation playbook for this checkout and a separately usable corpus-acquisition agent instruction. Treat `specs/SPEC_00`–`SPEC_05` and `specs/RESEARCH_REQUIREMENTS_TRACEABILITY.md` as normative; then apply phase contracts/prompts, the Architect orchestration playbook, and this guide. This guide is historical Task 7 authoring input, not a contract amendment. Do not resolve accounting, rights, dataset, or statistical-design conflicts by assumption. Record them for Architect disposition.

The playbook is a protocol and current-state guide. Its authorship does not mean that a corpus has been sourced, gates have passed, or a real benchmark has run. Do not fetch or score documents while authoring this guide. The dedicated corpus agent must follow `docs/prompts/agent_corpus_acquisition.md` after corpus acquisition is authorized.

## Verified as-built boundary

- The current checkout contains Phase 0–6 implementation, a Streamlit workbench, metric primitives, four configuration descriptors, and an offline synthetic evaluation inventory command.
- `scope3-harness evaluate` accepts `--config A|B|C|D`, `--offline`, and `--split`; the dataset loader accepts only `synthetic`. It emits `metrics: null`. There is no corpus execution command, saved prediction scorer, repeat option, or capstone-output generator.
- `src/evaluation/model_matrix.yaml` is empty. Model-backed execution is not available until each configuration has explicit immutable model metadata. Do not claim model/runtime pins, temperature, or seed controls from `.env.example` alone.
- The code's D threshold is a fixed engineering rubric score at 0.90, not a calibrated probability. The rubric has ten M/B/F checks, weights 0.30/0.35/0.35, and hard validation failures veto calculation.
- Available citation and calculation models preserve raw claims, citations, typed units, selected metrics, and deterministic calculation traces. Do not claim that the existing evaluation runner scores these against a real ground truth.
- Git shows Phase 6 merged to `main` at `ddf91eb`, with tag `v0.1-phase6` on merge parent `ea5a106`. The Architect playbook's expected Phase 1–6 tag names/versions differ from actual tags. Record for Architect; do not move or recreate tags.
- The working environment used for documentation has Python 3.11.18 and an existing `.venv`; `uv` is absent from PATH, so `uv run` commands were not verified in this environment. Do not describe a command as executed when only its source/help syntax was inspected.

## Design guardrails

1. Preserve SPEC_05's case universe: construction EPDs and IT equipment PCFs/PERs as applicable. The approved study target is 40 within the contract's 30–50 range. Seek both document classes and both IT document types where suitable sources are available; set exact class and complexity counts after candidate discovery and freeze before final selection. Do not retain Task 7's EPD-only 40/40/20 quotas.
2. Candidate performance thresholds in SPEC_05 are hypotheses only: field F1 ≥95%, calculation drift 0%, referral ≤20%, document latency ≤30 seconds, effort reduction ≥40%, lineage completeness 100%. Report confidence intervals, denominators, exclusions, and limitations. No result is established by existing fixtures.
3. Do not require unsupported area/volume-to-mass bridges. A missing bridge remains a typed exception/abstention and can be an adversarial case.
4. Separate extraction, judge/retry, routing, human correction, and deterministic calculator replay. Repeated identical validated handovers test calculator determinism; repeated remote inference is a separate experiment.
5. Config A is an isolated research baseline; its calculated answer is never a production-approved result. Report automatic-only and human-corrected D results separately. Reviewer-approved abstention is not automatic success; a critical false auto-pass is an assurance failure.
6. Split by document or product family. Tune only on validation data; use held-out labels once for final scoring. Freeze the actual model/config matrix and data manifests before scoring.
7. Do not claim ISSA 5000 or ISO 14064-3 conformity, certification, or assurance. Any checklist is a project-defined mock review rubric unless criteria are explicitly sourced.
8. Prioritize clear open-use sources. If that eligible pool is insufficient to reach 40, the approved study exception allows genuine publicly accessible sources with unresolved reuse/retention terms as last-resort cases, absent a known explicit prohibition and without bypassing access controls. Preserve `rights_unresolved_public_fallback`; do not call it rights-cleared or redistribute the source. This is a study-policy exception, not a rights determination.
9. Use authorized real ledger rows when available. Otherwise pair representative synthetic ledger rows for KIE only, label `synthetic_ledger`, and exclude those cases from ledger-matching/workflow claims.
10. The project owner is the sole annotator and will perform a delayed second pass without model predictions. Disclose lack of independent annotation/adjudication. KIE field quality is primary; routing, calculation/replay, lineage, and timed document-interpretation labor are supporting outcomes.

## Required authoring work

1. Reconcile the checkout, commands, model controls, data contracts, and phase evidence before proposing evaluation instructions. Update factual repository documentation only where source/Git/command evidence supports it.
2. Create `docs/07_Evaluation_and_Ablation_Playbook.md`. Cover ten readiness gates; corpus rights/provenance and real-or-synthetic ledger pairing; sole-annotator/delayed-self-review protocol and its limitation; family-level splits; concrete labels consistent with existing models; A–D same-case design; implemented versus planned execution; metric math and uncertainty; six stress tests; project-defined assurance review; reproducible publication outputs; and reporting limitations.
3. Create `docs/prompts/agent_corpus_acquisition.md` to direct an agent to discover, rights-classify, download open-rights sources first, use the approved unresolved-public fallback only if needed to reach 40, hash, inventory, and pair construction EPDs and IT equipment PCFs/PERs with real rows when available or synthetic ledger rows otherwise. The agent must record unresolved rights truthfully and must not invent purchase facts, gold labels, or rights. It must also source and document an EEIO factor baseline, matching ledger geography (U.S. default for synthetic/no-geography ledger).
4. Link both artifacts from README and navigation docs. Keep real data outside Git unless rights, minimization, and repository policy explicitly allow it.
5. Do not install optional dependencies, call live models, download the corpus, run a real benchmark, create commits, or create/move tags as part of documentation authoring. List needed next actions and evidence.

## Metric and artifact authoring rules

- Use the implemented `src/evaluation/metrics.py` behavior where applicable: exact equality in field metrics, explicit `None` for undefined precision/recall/F1 or false-auto-pass rate, drift as unequal outputs divided by non-empty repeats, nonempty triage labels, p50/p90 latency, active-time savings, and lineage completeness. Define any normalized/tolerance comparator as a future preregistered extension, not current code behavior.
- The current source has no corpus prediction output schema or generator. Specify a versioned, proposed record format derived from `EPDExtractionResult`, `SourceCitation`, `ValidatedCalculationInput`, `CalculationResult`, `DecisionEvent`, and `RunManifest`; label it proposed and do not imply it is accepted by the runner.
- Do not impose Task 7's floating epsilon `1e-4`, repeat count R=10, threshold sweep 0.50–0.99, or 5+5 spend comparison as normative. SPEC_05 instead requires source-display precision tolerance, identical-handover drift testing, validation-only tuning, and documented factor source/year/currency. Propose these values only as open choices for preregistration/Architect approval.
- Stress tests must fail closed. Spend-based comparisons require a cited factor source, reference year, geography, category mapping, currency conversion and deflation evidence; do not predetermine a green-premium finding.
- Generate tables/figures only from saved predictions, labels, and run metadata. Since no such real artifacts exist, templates must show `NOT RUN`/`NO REAL DATA`, not invented values.

## Completion record

State which sources were reviewed, which files changed, exact command/help checks that ran and their outputs, the ten gate statuses and evidence, unresolved Architect decisions, and what is required before acquisition and held-out scoring. Synthetic fixture inventory is a smoke check, not benchmark evidence.
