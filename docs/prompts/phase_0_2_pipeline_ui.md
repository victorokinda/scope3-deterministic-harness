# 0.2-C Coding Agent Prompt — End-to-End Local Workbench

```markdown
# Phase 0.2-C: Local project workflow and evaluation workbench

## Context
Read the developing-with-streamlit skill and its relevant references before editing Streamlit code. Then read `docs/08_0.2_Evaluation_Build_Playbook.md`, `PHASE_8_0_2_BUILD_DECISIONS.md`, SPEC_00, SPEC_01, SPEC_04, SPEC_05, the 0.2-A/0.2-B contracts and APIs, and existing UI/tests. Follow the skill's current API guidance; use native Streamlit elements where possible. Do not add CSS or custom components without need.

## Work
1. Extend the UI from the HITL queue to a complete local project workflow: project workspace; supported-document folder selection; ledger file selection; ingest/parse inventory; row validation and pairing; annotation; model-tier/evaluation setup and launch; review; calculation; metrics/results; run history and artifact exports.
2. Show each pipeline stage, state, progress, failure, and blocking reason. Do not hide unsupported files or failed rows.
3. Keep source evidence, gold annotations, model predictions, HITL corrections, and calculation outputs visibly distinct. Annotation supports owner first pass/delayed second pass and configurable additional annotators; preserve events and versions.
4. Before evaluation launch, display all three tier profiles, exact provider/model IDs and available controls/cost metadata, selected split/skills, and whether external processing is authorized. Require explicit launch action; never call models on render/rerun.
5. Results show overall and per-tier metrics and breakdowns by a declared analysis taxonomy: document type (`construction_epd`, `it_equipment_pcf`, `it_equipment_per`, `unknown`), field, tier, split, source format/media type, native-versus-scanned status, and the versioned/preregistered complexity class. Provide filters and cross-tabs for these dimensions; in particular, make EPD-only, PCF-only, and PER-only views straightforward. Preserve actual counts and denominators for every slice; undefined and empty slices show `NA`/`NOT RUN`, never zero. Do not merge PCF and PER. Include quality, citation/numeric fidelity, critical false-auto-pass/referral, deterministic calculation/replay, latency, active labor, model cost, and lineage. Synthetic-ledger results are labeled KIE-only.
6. Keep reviewer corrections append-only and calculate only from an approved validated handover. Navigate from metrics/results to source citation and event history. Download metadata/reports without source bytes by default.
7. Keep the experience local-only for this build. Do not imply the entered local reviewer ID is authenticated identity or add hosted/multi-user behavior.
8. Read the immutable project purpose (`default`, `capstone`, or `optimization`) and present the corresponding run history/output profile. Default runs expose concise daily summaries and core artifacts; optimization runs expose verbose per-case tuning evidence and skill-version comparisons; capstone runs expose report-ready results. Do not let UI filters rewrite saved scores or create an unregistered analysis dimension.

## Guardrails
- Do not mutate original extraction, labels, prior reviewer events, or calculations.
- No implicit external or paid calls, background side effects on rerun, or hidden default tier.
- Never display unavailable metrics as zero or present synthetic scores as real performance.
- Do not expose source content or ledger data in logs/exports beyond the project's configured access policy.

## Verification
Use Streamlit AppTest or the project's equivalent for file/folder selectors, each stage, explicit launch, failure/block states, annotation separation, metric drill-down, and export minimization. Run `pytest tests/integration/test_ui_workflow.py tests/integration/test_evaluation_run.py -q`; `scope3-harness ui-smoke`; `ruff check src tests`; and `mypy src`. Adjust paths only to match actual conventions and update the build playbook. Report the actual supported input selectors and any local filesystem limitations. Do not load real source data or contact a provider.
```
