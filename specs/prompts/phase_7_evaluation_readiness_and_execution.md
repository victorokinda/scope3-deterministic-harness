# Phase 7 — Evaluation Readiness, Documentation Reconciliation, and Benchmark

> **Historical baseline:** This prompt reflects the v0.1 Phase 7 protocol. The 0.2 build decisions in `PHASE_8_0_2_BUILD_DECISIONS.md` supersede conflicting rights, model-tier comparison, UI, CLI iteration, and capstone artifact requirements. Use `docs/08_0.2_Evaluation_Build_Playbook.md` for the revised build.

## Role

Act as the evaluation implementation agent for the Scope 3 Deterministic Divide Harness. Work from the repository state, not from claims in old prompts. Treat the versioned contracts and current source as authoritative. Do not silently resolve conflicts in climate/accounting policy, dataset labels, or evaluation design.

## Objective

Prepare the repository and evaluation record for Task 7, then produce the evaluation playbook at `docs/07_Evaluation_and_Ablation_Playbook.md`. Do not claim that the real-corpus study has run unless its approved corpus and actual run evidence are present. The source authoring request is `docs/prompts/task7.md`; it is input to this work, not authority over `specs/SPEC_00`–`SPEC_05`.

The playbook must be executable against this checkout. Reconcile requested commands, interfaces, model controls, metrics, and outputs against the implemented code. Separate instructions that can run now from future steps blocked on corpus acquisition/provenance, provider access, or the approved annotation and review process.

## Order of work

1. Complete the pre-run documentation and as-built check below before changing evaluation code, running a benchmark, or writing claims about project status.
2. Confirm the Phase 6 merge and inspect its UI/evaluation implementation (`src/ui/`, `src/evaluation/`, CLI, tests, and `BUILD_PROGRESS.md`). Do not redo Phase 0–6 implementation. Reconcile current implementation and phase evidence with the documentation. Correct factual documentation drift, including README setup/getting-started instructions and `BUILD_PROGRESS.md`, when evidence in source, Git, and actual command results supports a correction. Never manufacture completion or gate evidence.
   Compare actual phase tags/commits with the tag mapping in the orchestration playbook. Update the mapping to the latest existing tag for each phase, following the project's suffix convention (highest letter is most current); record earlier tags as history. Do not move or recreate tags as part of evaluation preparation.
3. Apply all ten readiness gates in Section 4 of `docs/05_Architect_Orchestration_Playbook.md`. Record each as `PASS`, `BLOCKED`, or `NOT RUN`, with evidence and owner/action. A missing gate is not a pass.
4. Author the evaluation playbook and preregistered run protocol. The playbook can be authored while real-corpus gates are blocked, but real-corpus scoring cannot start until every applicable readiness gate passes.
5. Run only the checks and experiments that are executable, authorized by the documented design, and safe for the available data. Record exact commands, outputs, versions, and failures. Do not install optional packages or make live model calls unless the run plan and environment explicitly require them.

## Mandatory pre-run documentation check

Before editing, enumerate and read **all documentation under `docs/` and `specs/` recursively**, plus `BUILD_PROGRESS.md` and `README.md`. This includes prompts, decision records, traceability artifacts, schemas/contracts, fixture/data READMEs, and supplied reference material. For PDFs, inspect/extract the relevant text; for CSV/JSON, inspect all rows/fields. Do not rely only on index files or summaries. Also inspect `git status`, current source/CLI/configuration, Makefile, lockfile, and relevant tests to establish what is actually built.

Create an internal evidence map with: document/path, authority or purpose, claims that affect evaluation, related implementation path/command, contradictions or stale statements, and proposed disposition. Resolve the authority order from the playbook: SPECs and traceability → phase prompt/contracts → orchestration playbook → historical Task 7 authoring prompt. Preserve unresolved policy conflicts as explicit questions/blockers for the Architect.

### README as-built update

Review `README.md` against the inspected implementation, `pyproject.toml`, `uv.lock`, `.env.example`, `Makefile`, CLI help, and current scripts. Update it so a new contributor can follow a clear setup/getting-started path, including:

- supported Python and `uv` prerequisites, checkout/environment setup, and exact dependency-install command(s);
- optional provider/environment configuration, with a clear statement that secrets must not be committed and offline use needs no credentials;
- the actual commands for lint, typecheck, tests, architecture guard, CLI help, synthetic/offline examples, UI, and evaluation that exist in this checkout;
- which dependencies/extras are needed for each optional capability;
- the real data/corpus status, synthetic-versus-real boundary, known untested adapters, and current build status;
- links to the contracts, phase prompts, evaluation playbook (once created), and `BUILD_PROGRESS.md`.

Do not copy stale scaffold language or promise commands that are absent. Where a feature is incomplete or unverified, label it accurately and give the available command or next action. Update nearby navigation/index docs when a new playbook makes them stale.

## Contract and research guardrails

- SPEC_05 is the evaluation contract. Its candidate thresholds are hypotheses, not achieved results. Report sample sizes, uncertainty, exclusions, and limitations.
- For the approved Phase 7 study, target 40 documents within SPEC_05's 30–50 range. Seek construction EPDs and IT equipment PCFs/PERs; set exact class and complexity counts after candidate discovery and freeze before final selection. Prioritize clearly open-use sources. If the eligible open-rights pool is insufficient to reach 40, the project-approved fallback may use genuine publicly accessible sources with unresolved reuse/retention terms, provided there is no known explicit prohibition and no access restriction is bypassed. Label these records `rights_unresolved_public_fallback`, report them separately, and make no claim that public access establishes a license or redistribution right. This is a study-policy exception, not a rights determination.
- Seek authorized real procurement ledger rows. If unavailable, a representative synthetic ledger may be paired for the primary KIE study and must be marked `synthetic_ledger`; do not use those cases to claim ledger-matching or observed workflow performance.
- For the Phase 7 study, field-level KIE is the primary outcome. The project owner is the sole annotator and will conduct a delayed second pass without model predictions; disclose the lack of independent annotation/adjudication. The manual baseline measures document interpretation only, excluding ledger matching.
- Use the case universe actually authorized by SPEC_05: construction EPDs and IT equipment PCFs/PERs as applicable. Do not narrow to EPDs only or claim representativeness without an approved protocol amendment.
- Do not require an area/volume-to-mass bridge when evidence does not support one. Missing/unsupported bridges must remain typed exceptions/abstentions and may be valid adversarial cases.
- Distinguish extraction variability, judge/retry behavior, routing behavior, human correction, and deterministic calculator drift. Repeated identical validated handovers test calculator determinism; repeating remote LLM inference is a separate experiment and does not establish calculation drift.
- Temperature zero/fixed seed do not establish deterministic remote inference. Record only controls actually supported and observed; use pinned model identifiers where available and disclose mutable backend limitations.
- Keep Config A isolated as a research-only end-to-end baseline. Its calculated answer is never an approved production result. Preserve the same-case design and record any model/config deviation.
- Keep automatic-only and human-corrected results separate. A reviewer-approved abstention is not an automatic success. False auto-pass on a critical defect is reported as an assurance failure.
- Assign development/validation/held-out splits by document or product family. Threshold selection and tuning use validation only; held-out labels are used once for final scoring.
- Do not imply ISSA 5000 or ISO 14064-3 compliance/certification. The requested assurance checklist is a project mock review rubric, not a professional assurance opinion. Cite the exact criteria source or label the check as project-defined.
- Any conflict between `docs/prompts/task7.md` and the normative SPECs must be documented and resolved before implementing changed behavior. In particular, verify proposed corpus strata, $N$, repeat count, tolerance, thresholds, and requested artifacts against SPEC_05 and available implementation; do not present task-prompt values as validated facts.

## Required playbook contents

Create `docs/07_Evaluation_and_Ablation_Playbook.md`, covering:

1. **Readiness and entry criteria:** the ten pre-evaluation gates, evidence artifact for each, pass/block logic, and distinction between playbook authoring, synthetic smoke runs, and real-corpus scoring.
2. **Corpus and ground truth:** rights/provenance/minimization, inclusion/exclusion, stratification, the approved sole-annotator/delayed-second-pass protocol and its limitation, citations, expected abstentions/errors, splits, label schema, and timed document-interpretation baseline. Include a concrete JSON/CSV schema consistent with existing models and SPEC_05, with an example clearly marked synthetic.
3. **Configs A–D:** same-case execution, model/runtime controls, cache isolation, parsing reuse policy, run IDs, failure handling, automatic versus reviewed results, and actual command syntax verified from CLI help/source. Do not invent a `--repeat` or corpus command if not implemented; describe a script/API/manual sequence or explicitly mark it as implementation work.
4. **Metrics and analysis:** mathematical definitions, numerator/denominator and zero-denominator rules, field comparators, numeric rounding/tolerance policy grounded in source display precision, deterministic drift and replay equality, triage confusion matrix and critical false-auto-pass rate, latency/active labor/cost, and lineage completeness. Include confidence intervals and appropriate paired comparisons; separate exploratory analyses from preregistered tests.
5. **Stress tests:** the six scenarios in the Task 7 request, revised as needed to match contracts and available fixtures. The spend-based comparison must use a documented factor source/year/currency and must not assert a green-premium finding in advance. Fuzzing remains synthetic and must fail closed.
6. **Assurance and lineage review:** a project-defined checklist with explicit evidence and pass/fail/NA per item, including hashes, citation support and crop validity, calculation replay, event integrity, immutable override history, credentials/data minimization, and limitations. Label assurance standards carefully.
7. **Publication outputs:** reproducible table/figure specifications and output schema for Chapter 4/5, generated only from saved predictions, labels, and run metadata. Mark synthetic outputs; suppress claims where real held-out data are unavailable.
8. **Limitations and reporting template:** dataset composition, model/provider limitations, unsupported formats/sectors, rights and adjudication status, missing external assurance perspective, failures, deviations, and negative results.

## Execution protocol

- Start with `git status --short --branch`; preserve existing work and do not reset/stash unrelated changes.
- Inspect actual CLI usage (`uv run scope3-harness --help` and relevant subcommand help) and source before documenting commands. Follow existing project conventions and exact phase gates where they apply.
- Before a real run, freeze and hash the code commit, lockfile, schemas, skills/prompts, rubric, parser configuration, model matrix, corpus manifest, split manifest, annotation version, and analysis plan. Record supported provider settings truthfully.
- Keep raw documents out of Git unless provenance, rights, minimization, and repository policy permit them. Store manifests/hashes and access-controlled artifacts as appropriate.
- Save predictions and per-stage events immutably so every table can be regenerated. A failed/blocked run must not emit success-shaped metrics.
- Do not weaken validators/tests or change gold labels to make results pass. Contract changes require the documented amendment and traceability process.
- Do not create commits or tags unless explicitly included in the current task authorization; report proposed phase status and evidence for Architect review.

## Completion report

Report:

- documentation reviewed and files changed;
- README setup path and commands verified against the checkout;
- current as-built phase status and any corrected/still-open `BUILD_PROGRESS.md` entries;
- readiness gate table (`PASS`/`BLOCKED`/`NOT RUN`) with evidence;
- evaluation playbook path and the principal contract conflicts resolved or escalated;
- exact commands run and results; distinguish tests/smoke checks from benchmark evidence;
- what remains before real-corpus evaluation can start.

Never describe a readiness gate, benchmark, or capability as complete based only on a prompt, code presence, or a previous unverified claim.
