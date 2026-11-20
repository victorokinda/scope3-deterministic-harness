# Architect Orchestration Playbook

**Audience:** Lead Architect for the Scope 3 Deterministic Divide Harness

**Use:** Desk manual for Phases 0–6 in [the phased build roadmap](03_Phased_Build_Roadmap.md)
**Authority order:** SPEC_00–SPEC_05 and the traceability map → phase prompt in specs/prompts/ → this playbook. If this playbook conflicts with a contract or phase prompt, stop and resolve the discrepancy before coding.

This playbook was authored before implementation and contains historical phase examples. The current repository has a `BUILD_PROGRESS.md`; verify its entries against Git and the working tree before relying on them. Phases **0 through 6** are the implementation build. Phase 7 is the follow-on evaluation readiness and Task 7 work described in `specs/prompts/phase_7_evaluation_readiness_and_execution.md`. Do not treat a prompt or historical command example as evidence that a gate passed.

> **0.2 extension:** For the evaluation expansion, use [`docs/08_0.2_Evaluation_Build_Playbook.md`](08_0.2_Evaluation_Build_Playbook.md) and its four phase prompts. The 0.2 decision log supersedes this v0.1 playbook's open-rights-first requirement, single-model primary comparison, and HITL-only UI scope. Evaluation does not require free-use rights; source provenance, authorization, local retention, and export minimization remain required. The primary comparison is frontier/high, mid, and low tiers through the same full pipeline; A–D is secondary. Do not treat this historical readiness checklist as current where it conflicts with SPEC_05 v1.4.

## 1. The Architect’s mental model

You are the Lead Systems Architect, contract owner, and assurance gatekeeper. The coding agent is an implementation accelerator. It can propose code and tests; it cannot silently decide climate methodology, accounting policy, evidence sufficiency, or contract meaning.

| Architect owns and approves | Coding agent implements under the approved contract |
|---|---|
| specs/SPEC_*.md, research-to-contract traceability, and any contract amendment | Runtime modules under src/{module}/, limited to the current phase |
| Pydantic boundary semantics under src/models/: field meaning, requiredness, enum meaning, validation behavior, compatibility and versioning | Model code that realizes the approved boundary; report every change to src/models/ for review |
| Fixture provenance, expected outcomes, and adjudication of any future real ground-truth labels | Synthetic fixture generation and test harness implementation, using only declared synthetic values and Architect-approved expected behavior |
| Phase scope, acceptance gates, exception decisions, release/sign-off, Git commits, and tags | Unit/integration/property tests, docstrings, CLI wiring, and iterative lint/type fixes within scope |
| Decisions on category, method, boundary, unit, GWP basis, allocation, uncertainty and evidence policy | No independent policy choices. Ask before encoding an unresolved choice. |

The Architect owns the **contract** represented by src/models/; the agent may write or modify the implementation only against an approved model design. Do not let an agent weaken a validator merely to get a fixture or test through. Likewise, the Architect owns ground-truth meaning and provenance, not every line of test code. A test’s oracle must be reviewed; test implementation can be delegated.

### The five golden rules

1. **One phase, one clean context session.** Start a fresh Claude Code session after /clear, or a new Cursor Composer thread. Keep the phase prompt and only the relevant contracts, model interfaces, and adjacent phase artifacts in context. A compact handoff note is fine; do not carry an entire prior conversation as hidden authority.
2. **Contract amendments precede code edits.** When behavior is underspecified, pause implementation. Record the question, affected contract/version, evidence, old/new behavior, schema/API and replay impact, tests, and downstream phases. Update traceability and phase prompts in the same reviewed amendment.
3. **Never weaken tests to make broken code pass.** A failing test is evidence to investigate. Inspect test diffs for deleted assertions, broad mocks, swallowed exceptions, expected-value changes, or “always pass” behavior. Amend an incorrect oracle only with an explicit, evidence-backed rationale.
4. **Enforce the deterministic divide on every commit.** src/calculator/ uses validated inputs, Decimal arithmetic, and dimensional checks; it stays free of LLM/provider imports and network access. KIE and climate skills extract/map evidence but do not convert units, aggregate lifecycle modules, scale quantities, or calculate emissions. Run the AST gate on every phase commit.
5. **Commit and tag every green phase gate.** After review and the phase’s required checks pass, update the progress record, commit the phase, and create its annotated tag. Do not tag partial work or move a tag after a failure; use a correction commit and record the disposition.

> **[ARCHITECT RED FLAG]:** A “reasonable default” that selects a supplier variant, method, unit, boundary, lifecycle scenario, Cat1/Cat2 classification, allocation, spend normalization, or GWP basis is still a decision. Require evidence and an event, or route it to HITL.

## 2. Standard operating procedure: the six-step phase loop

Use this loop for each phase. Complete it in order; do not start the next phase until the current phase is signed off.

### Step 2.1 — Context hygiene and branch setup

Use a phase branch from the updated main. Begin only with a clean worktree. If it is not clean, identify and preserve the existing work; do not reset or stash changes you do not own.

~~~bash
cd /path/to/scope3-deterministic-harness
git status --short --branch
git switch main
git pull --ff-only origin main
git switch -c build/phase-0-foundation   # substitute the current phase branch
git status --short --branch
~~~

For later phases use build/phase-1-calculator, build/phase-2-ingestion, build/phase-3-kie, build/phase-4-judge, build/phase-5-pipeline, and build/phase-6-ui-evaluation. If the branch already exists, switch to it only after confirming it is the intended phase branch and has no unreviewed changes.

Then clear agent context and pin the phase prompt at specs/prompts/phase_{N}_*.md, the referenced SPECs, specs/RESEARCH_REQUIREMENTS_TRACEABILITY.md, and the specific existing source/models/tests the phase prompt names. For Phase 0, include all six SPECs, the methodology, traceability, pyproject.toml, src/, and tests/. For later phases, add only the adjacent modules and interfaces called out by that phase prompt.

> **[ARCHITECT RED FLAG]:** Do not start from build/prompts/ or docs/prompts/ as implementation instructions. The executable phase prompts are in specs/prompts/; the former are historical task-authoring prompts.

### Step 2.2 — Dispatch the prompt and verify the plan first

Ask the agent to read the phase prompt and referenced files, inspect current code/tests, then return a **10-line implementation plan without editing files**. Require each line to name: (1) files to change, (2) contract/API involved, (3) tests first, (4) dependencies, (5) deterministic/offline behavior, (6) error/abstention handling, (7) lineage events, (8) exact phase gates, (9) risks/open decisions, and (10) files explicitly out of scope.

Copyable dispatch:

~~~text
Read specs/prompts/phase_N_<name>.md, the referenced SPECs, the traceability map,
and the existing source/models/tests. Do not edit files yet. Return exactly a
10-line plan covering files, contracts, tests-first, dependencies, offline and
deterministic behavior, error/abstention handling, lineage, exact gates, risks,
and out-of-scope files. Flag any contract ambiguity as a question; do not choose
a default. Wait for my plan approval before changing the worktree.
~~~

Check the plan for scope creep, unapproved packages/services, a missing test-first step, edits to earlier-phase behavior, arithmetic in KIE, network/provider imports in the calculator, invented EPD data, changed model semantics, omitted error paths, implicit defaults, or a missing lineage decision. Verify planned gates against the current phase prompt and Makefile. Approve, revise, or resolve contract questions before permitting edits.

### Step 2.3 — Monitor execution and steer early

Let the agent proceed autonomously when it is implementing an approved plan, adding focused tests, running local/offline gates, or fixing a specific lint/type/test failure without changing the contract.

Interrupt immediately if it:

- installs or adds a package, downloads source documents, calls a live model, contacts a supplier, or introduces network access without an approved need;
- changes a required Pydantic type/validator to Any, optional, permissive coercion, or a broad “unknown” pass-through to silence failures;
- places arithmetic, unit conversion, A1+A2+A3 summation, quantity scaling, rounding, or emissions multiplication in KIE/climate skills;
- adds hardcoded conversion factors instead of an explicit Pint registry/mapping, invents a factor/bridge/citation, or turns MND/INA/unknown into zero;
- adds a silent method/unit/boundary/product/scenario/category selection or fallback;
- edits tests/fixtures to reduce coverage, mocks core logic in the only positive test, removes a failing case, or marks a synthetic fixture as real;
- mutates historical extraction/results or omits event records for a choice that affects emissions.

Ask for the relevant diff and failure evidence. Resume only after the agent has reverted the offending change or you have approved the necessary contract amendment.

### Step 2.4 — Five-minute code and test audit

Run these from the repository root after implementation. The repository’s Makefile has lint, typecheck, test, and test-arch; **there is no make check target**. Use the phase prompt’s focused commands as well as the common checks below. Do not report a gate as passed unless its command completed successfully.

~~~bash
git status --short
git diff --check
git diff --stat
git diff -- src/models/ specs/contracts/ tests/fixtures/
git diff -- tests/
rg -n 'TODO|NotImplementedError|pass$|except Exception|return True|MagicMock|Mock\(' src tests
make test-arch
make lint
make typecheck
~~~

Interpret the searches in context: an intentional exception class, protocol stub, pass in an abstract method, or a targeted mock can be valid. The concern is production paths that silently continue and tests whose mocks replace the behavior under test. For the current deterministic-divide guard, inspect the actual protected package and run its AST test:

~~~bash
git diff -- src/calculator tests/arch/test_deterministic_divide.py
uv run pytest tests/arch/test_deterministic_divide.py -q
~~~

Confirm the agent did not weaken models or fixtures; every changed expected value has provenance; tests exercise real local behavior around arithmetic, parser coordinates, schema grounding, retry limits, manifest hashes, or UI actions as relevant. Then run the phase’s exact test command, full make test when the phase requires it, and CLI smoke commands from that phase prompt. A green generic lint run does not substitute for a failed domain gate.

### Step 2.5 — Failure recovery and anti-looping

**A. Three or more turns stuck on Docling/PyMuPDF coordinates or Pint dimensions**

1. Stop the retry loop; ask for the exact failing input, exception, current code path, and last three attempted fixes.
2. Reduce to a local synthetic fixture that isolates one page/box or one unit conversion. Print the raw frame, page rotation, page dimensions, normalized frame, and transformation; for Pint, print the source/target dimensionality and explicit alias mapping.
3. Re-read the normative contract and library API docs. Do not let the agent compensate with fake boxes, scale factors, Any, or broad exception handling.
4. If the contract leaves a real ambiguity (e.g. coordinate convention or whether a count unit can bridge to mass), pause and amend the relevant SPEC/model contract first. Record a regression test for the corrected edge case.
5. Start a fresh context with a concise handoff: symptom, minimal fixture, verified facts, changes tried, relevant contract clause, and next bounded experiment. Permit at most one hypothesis per iteration.

**B. A contract edge case appears during coding**

1. Pause changes to the affected behavior; do not “temporarily” choose a default in code.
2. Create a decision note with source/evidence, affected SPEC/version, old and proposed behavior, input/output examples, model/schema/API impact, calculation/replay impact, and acceptance tests.
3. As Architect, approve or reject the interpretation. Update the SPEC and version, the direct Tier 3B traceability row where applicable, affected Pydantic model/schema, phase prompt, fixtures/tests, and migration/replay note together.
4. Commit the contract amendment separately from implementation. Re-run the prior phase’s impacted gates, then resume the current phase in a clean agent context.

**C. Context use passes 60–70%**

1. Stop adding unrelated files. Ask the agent to checkpoint current phase, changed files, completed tests and exact results, remaining tasks, open questions, and last known good commit.
2. Review the checkpoint against git diff and the phase prompt; write/update BUILD_PROGRESS.md before compacting.
3. Start a new session with only the checkpoint, current phase prompt, relevant SPECs, affected interfaces/models, and failing test output. Explicitly prohibit repeating completed work or reopening settled policy decisions.
4. Continue from the last verified commit. Do not infer “done” from the agent’s memory or summary alone.

### Step 2.6 — Sign-off, progress record, commit, and tag

Sign off only when the phase-specific tests, architecture test, Ruff, strict mypy, and CLI gates required by its prompt pass; the diff is scoped; test outcomes are actual; and remaining limitations are recorded. Update BUILD_PROGRESS.md with phase, date, commit, contract/model changes, files, exact gate commands and results, coverage/replay evidence where required, decisions, risks, unresolved limitations, and next phase. Do not claim real-world accuracy from synthetic fixtures or claim provider determinism merely because temperature is zero.

Commit and annotate the phase tag only after the branch is reviewed and merged/accepted according to the project’s Git workflow:

~~~bash
git add -p
git diff --cached --check
git diff --cached
git commit -m "phase 0: foundation and contracts"
git tag -a v0.1-phase0 -m "Phase 0: foundation and contracts"
git status --short --branch
~~~

The commands above show the Phase 0 example; replace the message and tag with the matching phase below. Current historical tag mapping (verified from Git on 2026-11-19): Phase 0 → `v0.1-phase0`; Phase 1 → `v0.1-phase1`; Phase 2 → `v0.1-phase2e`; Phase 3 → `v0.1-phase3a`; Phase 4 → `v0.1-phase4`; Phase 5 → `v0.1-phase5`; Phase 6 → `v0.1-phase6`. Earlier lettered tags are earlier tagging attempts; the highest suffix is the most current (for example, Phase 2's `v0.1-phase2e` follows `phase2a`–`phase2d`, and Phase 3's `phase3a` follows `phase3`). Phases without a suffix have one tag. This mapping documents existing history; do not move or recreate tags during evaluation preparation. Push branches/tags only under the repository’s agreed release workflow; do not push an unreviewed or failing build.

For historical Phase 0 instructions, the progress file was to be created at the repository root. It now exists; update its evidence record for each phase and reconcile historical entries against the merged Git history before Phase 7. Starter format:

~~~markdown
# Build Progress

| Phase | Status | Branch/commit/tag | Gate evidence | Open items |
|---|---|---|---|---|
| 0 — Foundation | Not started | — | — | — |
| 1 — Calculator | Not started | — | — | — |
| 2 — Ingestion | Not started | — | — | — |
| 3 — KIE and skills | Not started | — | — | — |
| 4 — Judge and triage | Not started | — | — | — |
| 5 — Pipeline and lineage | Not started | — | — | — |
| 6 — HITL and evaluation | Not started | — | — | — |

## Phase decision and evidence log
<!-- For each phase: date, contract versions, changed interfaces, exact commands/results,
     fixture provenance, reviewer sign-off, deviations, limitations, next gate. -->
~~~

## 3. Phase-by-phase Architect watchcards

For every phase, use the shared branch/session loop above, then use the phase-specific kickoff and spot check below. The phase prompts remain the detailed engineering instructions; these cards focus on the Architect’s controls.

### Phase 0 — Foundation, core contracts, and synthetic fixtures

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-0-foundation
git status --short --branch
~~~

Fresh agent context. Invoke specs/prompts/phase_0_contracts_and_fixtures.md. Pin SPEC_00–SPEC_05, methodology, traceability, pyproject.toml, current src/models/, src/config.py, src/exceptions.py, all test locations, and fixture policy. Architect approves model semantics and fixture expected outcomes before accepting generated artifacts.

**Top three failure modes**

1. Pydantic coercion or defaults let unknown unit, boundary, category, method, or GWP data pass a calculation gate; normative models must be strict/frozen and forbid extra fields.
2. JSON Schema output drifts between runs or omits schema identity/version; generated schemas must be reproducible and drift-checked.
3. Synthetic fixtures look like real EPD/PCF evidence or contain unsupported values; every fixture must carry synthetic=true, an expected exception/result, and explicitly synthetic citations.

**Manual spot check:** uv run scope3-harness contracts validate and inspect one generated schema for additionalProperties: false, decimal-as-string policy, and a stable schema identifier. Confirm only five fixtures are Phase 0’s declared fixture set and each is labeled synthetic.

### Phase 1 — Deterministic calculator and unit reconciliation

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-1-calculator
git status --short --branch
~~~

Invoke specs/prompts/phase_1_deterministic_calculator.md. Pin SPEC_00, SPEC_02, SPEC_03, SPEC_04, src/models/calculation.py, extraction models, exceptions, Phase 0 fixtures/schemas, and current src/calculator/ tests/code.

**Top three failure modes**

1. Pint treats piece/functional_unit as if it were mass, or confuses material kg with kg CO2e; only explicit cited physical bridges may connect dimensions.
2. Combined A1–A3 and components A1/A2/A3 are both counted, or displayed-precision conflict tolerance is guessed; choose one representation and event the selection, otherwise block/review.
3. Different methods are summed over overlapping line quantities, hybrid components overlap, or Cat1/Cat2 boundaries/GWP bases are incompatible; preserve disjoint coverage and method strata, and make incompatible totals unavailable.

**Manual spot check:** run the prompt’s focused calculator test suite with coverage, then repeat the same validated case 100 times and compare canonical result/hash. Inspect one formula trace for exact operands, unit path, factor citation, method, and event references.

### Phase 2 — Document ingestion, fingerprinting, parsing, and ledger

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-2-ingestion
git status --short --branch
~~~

Invoke specs/prompts/phase_2_document_ingestion.md. Pin SPEC_00, SPEC_01, SPEC_02, SPEC_04, ingestion/page/citation/ledger models, Phase 0 exception models, Phase 1 interfaces, parser/cache code, and synthetic fixtures.

**Top three failure modes**

1. PDF coordinate origin/frame or page rotation is lost; store raw frame and transform to the contracted unrotated PDF-point top-left frame, and reject invalid/out-of-page boxes.
2. Cross-page tables are stitched on visual similarity alone, or OCR values are treated as certain; require structural checks and retain ambiguity/parse warnings.
3. Ledger row mapping infers Cat1/Cat2, hides bad rows, or assumes a document match; preserve raw row/number, explicit versioned mapping, row-specific errors, and unresolved mapping states.

**Manual spot check:** run the synthetic ingestion integration test and scope3-harness ingest ledger tests/fixtures/synthetic/ledger.csv; compare a cited cell’s displayed crop/box to the stored coordinate frame and inspect row-addressable errors.

### Phase 3 — Schema-constrained KIE and climate reasoning skills

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-3-kie
git status --short --branch
~~~

Invoke specs/prompts/phase_3_kie_extraction.md. Pin SPEC_00, SPEC_01, SPEC_02, SPEC_04, extraction/citation/profile models, parsed document/table contracts, skill registry, provider settings, and offline mocks. Include shared climate core, construction EPD, and IT equipment PCF/PER skill requirements.

**Top three failure modes**

1. “MND” (Module Not Declared), “INA” (not applicable), blank, or unknown is converted into numeric zero or a missing component is silently omitted; preserve raw designation/status and abstain unless the contract provides a source-backed interpretation.
2. Extraction adds A1+A2+A3, scales quantities, converts units, or emits a calculated value; those operations belong only in deterministic code.
3. A headline PCF, product-family result, lifecycle boundary, scenario, or variant is selected without evidence; retain alternatives and route ambiguity to review.

**Manual spot check:** run the offline extraction contract test; inspect one accepted numeric claim and confirm raw string, parsed value, canonical mapping, source cell/citation, skill/schema/prompt hashes, and actual model controls are all distinct and present.

### Phase 4 — Hierarchical judge, bounded repair, and triage

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-4-judge
git status --short --branch
~~~

Invoke specs/prompts/phase_4_hierarchical_judge.md. Pin SPEC_00, SPEC_02, SPEC_04, SPEC_05, verification/triage models, extraction output and rubric, exception codes, and retry/triage tests.

**Top three failure modes**

1. theta >= 0.90 is treated as sufficient despite a hard validator failure or unresolved ambiguity; all hard gates must pass independently.
2. theta is presented as calibrated probability without held-out calibration; label it as an engineering rubric score.
3. Retries exceed three total attempts or push the model to guess an irreducible variant/boundary/scenario; cap at initial plus two repairs, then abstain/refer.

**Manual spot check:** run the prompt’s verification-flow tests and scope3-harness validate-case tests/fixtures/synthetic/ambiguous_epd.json; confirm the 0.89/0.90 boundary, hard-failure veto, retry count, and final calculation-eligibility flag.

### Phase 5 — Pipeline orchestration, JSON-LD lineage, and CLI

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-5-pipeline
git status --short --branch
~~~

Invoke specs/prompts/phase_5_pipeline_and_lineage.md. Pin SPEC_00–SPEC_04, all prior stage public APIs, event/manifest schemas, canonicalization/context versions, CLI, state machine, and replay/integration tests.

**Top three failure modes**

1. Canonical hash construction accidentally includes its own hash field or varies on serialization order/Decimal spelling; specify and test canonicalization and omit exactly the defined hash field.
2. A reviewer edit overwrites the original AI extraction or prior calculation; corrections create new versions and append-only events.
3. Replay calls the current model/parser or silently substitutes a newer dependency; replay the stored validated handover and report unavailable runtime dependencies rather than changing versions.

**Manual spot check:** generate a clean offline manifest, verify it, mutate a copy and confirm verification fails; replay the stored run and compare result hashes. Confirm blocked/review states cannot reach calculation.

### Phase 6 — HITL workbench and four-tier evaluation

**Kickoff sequence**

~~~bash
git switch main && git pull --ff-only origin main
git switch -c build/phase-6-ui-evaluation
git status --short --branch
~~~

Invoke specs/prompts/phase_6_hitl_ui_and_ablation.md. Pin SPEC_00–SPEC_05, traceability, pipeline/events/replay/UI APIs, fixture provenance and split registry, evaluation model matrix, Streamlit components, and offline evaluation tests.

**Top three failure modes**

1. Config A’s intentionally unconstrained LLM baseline is treated as production-approved output; isolate and label it research-only.
2. Evaluation leaks held-out labels into tuning, or presents synthetic fixture metrics as real performance; enforce split isolation and report the absent reviewed 30–50 document corpus as a limitation.
3. UI edits mutate historical extraction/results or omit reviewer reason/evidence; require authenticated actor, reason, rationale, citation/no-new-evidence basis, event, revalidation, and a new calculation version.

**Manual spot check:** run all four offline synthetic configs and scope3-harness ui-smoke; inspect separate automatic-only vs human-corrected metrics, referral labor, category/field breakdowns, synthetic labels, and one override’s immutable event/version history.

## 4. Pre-evaluation readiness: Phase 6 to Task 7

Do not begin a real-corpus evaluation because the pipeline merely runs. Complete and record all ten gates below. A “not yet” is a tracked blocker, not a value to infer. Temperature zero and a fixed seed are provider settings only; they do not prove deterministic remote model output. The system’s deterministic claim applies to validated handover calculation/replay, not unsupported model-provider behavior.

- [ ] **Freeze scope and contracts:** SPEC versions, model/schema versions, skills, prompts, calculator, unit registry, judge rubric, and evaluation configs are versioned and frozen for the run; all approved deviations are recorded.
- [ ] **Reproducible environment:** Python/runtime, lockfile, OS-relevant dependencies, parser versions/configuration, provider/model IDs, and evaluation code commit are captured. No mutable latest model alias is accepted.
- [ ] **Provider controls recorded honestly:** temperature is 0.0 where supported; a seed is fixed and recorded only where supported; unsupported controls are null with provider/runtime metadata. Do not claim remote inference is deterministic unless repeat-run evidence supports it.
- [ ] **Deterministic divide holds:** AST architecture gate passes; calculator imports no LLM/network path; Decimal context, registry version, input handover digest, and formula traces are recorded.
- [ ] **Repeat/replay evidence exists:** repeated calculation of identical validated handover yields identical canonical output/hash; manifest verification and replay succeed; tamper and blocked-state cases fail closed.
- [ ] **JSON-LD lineage is verifiable:** bundled context and canonicalization versions are pinned; source hashes, citations, actual inference controls, method/selection/override events, handover digest, calculation trace, and output hash verify end-to-end.
- [ ] **Ground-truth corpus is ready (v0.1 historical gate; apply 0.2 overlay):** record provenance/access status, project authorization, hash, minimization, product/variant match, labels, citations, and expected abstentions. SPEC_05 v1.4 does not use free-use or recorded rights status as an inclusion gate; do not bypass access controls. Use authorized real ledger rows when available; otherwise clearly mark synthetic rows and exclude those cases from ledger/workflow claims. Record annotation/pass history and disclose self-review limitations. Synthetic fixtures remain separately labeled. For current 0.2 readiness, use the detailed gate set in `docs/08_0.2_Evaluation_Build_Playbook.md`.
- [ ] **Evaluation design is preregistered:** case IDs, held-out split, inclusion/exclusion policy, task-specific labels, metrics, manual baseline protocol, Config A–D model/runtime matrix, and analysis plan are frozen before scoring.
- [ ] **Coverage and limitations are disclosed:** construction and IT equipment, category, document format, standard/method, and field coverage are reported; corpus gaps and unsupported sectors/formats are explicit. Do not claim representativeness from a purposive 30–50 item sample.
- [ ] **Operational review workflow is safe:** UI authorization, mandatory override reason/rationale/evidence, immutable history, export minimization, no credentials in logs/manifests, and incident/rollback ownership are reviewed before real documents are loaded.

**Release evidence to attach to the Task 7 evaluation record:** signed BUILD_PROGRESS.md, commit and tag, lockfile hash, schema/skill/rubric/model matrix hashes, gate outputs, manifest verifier/replay evidence, corpus provenance/rights register, frozen labels with sole-annotator delayed-second-pass record, frozen split assignment, and limitations statement. The dossier does not supply a reviewed EPD/PCF gold corpus; readiness requires the study corpus and label set to be assembled and approved separately.

## 5. Phase sign-off record

For each phase, append a short entry to BUILD_PROGRESS.md:

~~~text
Phase N — <name> | Status: signed off / blocked | Date:
Branch / commit / tag:
Contracts and schemas changed (version + rationale):
Runtime and tests changed:
Exact commands and results:
Fixture provenance (synthetic or approved real):
Replay/hash/coverage evidence required by phase:
Architect decisions and deviations:
Open risks/limitations:
Approver / next phase authorization:
~~~

No phase is complete until its evidence is reviewable from the repository history and progress record.
