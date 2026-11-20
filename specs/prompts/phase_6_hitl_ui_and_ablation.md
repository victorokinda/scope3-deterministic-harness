# Phase 6 Coding Agent Prompt — Workbench and Evaluation

> **Historical baseline:** This prompt describes the v0.1 Phase 6 implementation. For the 0.2 end-to-end UI, three-tier primary comparison, agent iteration CLI, and capstone artifacts, use the four prompts linked from [`docs/08_0.2_Evaluation_Build_Playbook.md`](../../docs/08_0.2_Evaluation_Build_Playbook.md).

```markdown
# Phase 6: HITL Auditor Workbench & Four-Tier Ablation Runner

## @Context / Contract References
Read SPEC_00–SPEC_05 in `specs/`, `RESEARCH_REQUIREMENTS_TRACEABILITY.md`, and all existing ingestion/extraction/verification/calculator/pipeline/lineage APIs. Inspect fixture provenance and dataset splits before building evaluation. This phase implements the dossier's cross-cutting seventh module.

## Task & Implementation Instructions
Implement `src/ui/app.py`, `components.py`, `viewer.py`, `queue.py`; `src/evaluation/dataset.py`, `configs.py`, `model_matrix.yaml`, `metrics.py`, `runner.py`, and `report.py`.

1. Build Streamlit queue filters by project/category/state/severity/reason/assignee. Case view has source PDF/HTML/XLSX viewer and cited crop/box, raw source beside parsed/canonical values, alternate variants/scenarios, uncertainty, and calculation impact.
2. Provide accept/edit/select/abstain controls. Every change requires authenticated reviewer, reason enum, free-text justification, citation or explicit no-new-evidence rationale, timestamp, prior state, and new event. Preserve the original model output. Revalidate and recalculate into a new immutable version; show version diff and event timeline.
3. Implement four same-case ablation configurations: A unconstrained end-to-end LLM (research-only); B single-pass extraction + deterministic math; C extraction + structured judge/retry + deterministic math; D C plus theta=0.90 HITL. Use the same pinned provider/model/runtime settings in A–D where the provider supports the required modes, to isolate architecture effects; if a configuration requires a different model, preregister and explain that deviation. The live model matrix must be explicit and the runner must fail closed if model IDs/versions are unset or mutable. Store actual IDs/settings. No remote calls in CI.
4. Compute field P/R/F1, arithmetic drift across N repeated runs, triage confusion matrix and false-auto-pass rate, elapsed latency by stage, active manual time on matched tasks, and lineage completeness. Report overall and construction/IT/category/field splits. Config D human-corrected accuracy and referral labor must be separate from automatic-only performance.
5. Enforce held-out isolation. Do not score/tune on unreviewed labels. Make the current evaluation runner support synthetic fixtures but label results synthetic; the dossier has no reviewed 30–50 document gold set. Report corpus gap and refuse to present synthetic scores as real-world evidence.
6. Include workflow/adoption context measures from the dossier: available/public/private source route, optional ERP connector and upkeep, user role/use case, workflow fit, supplier/preparer effort, method mix, business-case/risk/cost hypotheses, industry/region, and expert-curated anomaly usefulness. These are measured/contextual, not model-generated claims. Anomaly flags never trigger supplier contact or purchasing changes.
7. Provide `scope3-harness evaluate --config A|B|C|D --offline --split synthetic`, `scope3-harness ui-smoke`, and document a manual launch command for Streamlit.

## Strict Guardrails & Anti-Patterns
- Never allow the LLM to calculate or convert units in any ablation except Config A's explicitly isolated research baseline; label A non-production and do not reuse its result as an approved calculation.
- Never swallow exceptions, invent gold labels, tune on held-out data, or claim the dossier validated model performance.
- Never overwrite AI extractions or prior results with reviewer edits.
- Never report supplier value, risk reduction, total cost savings, or anomaly misconduct as a fact derived from emissions.
- Never stub UI actions/metrics with `pass`, `TODO`, fixed values, or always-green results.

## Test-First / Verification Loop
Test every UI state/action via Streamlit AppTest or isolated component tests, citation viewer links, mandatory override fields, event persistence, recalculation versioning, metric formulas, split isolation, all A–D configurations, and synthetic labeling. Run `pytest tests/unit/test_metrics.py tests/unit/test_ablation_configs.py tests/integration/test_ui_workflow.py tests/integration/test_evaluation_run.py -q`; `ruff check src tests`; `mypy src`; run `scope3-harness evaluate --config A --offline --split synthetic`, then repeat with `B`, `C`, and `D`; `scope3-harness ui-smoke` (in-process headless launch). The manual launch command is `streamlit run src/ui/app.py --server.headless true`. Fix failures and rerun every gate. If no approved real corpus exists, report it as a limitation, not a failed fictional fixture.

## Phase Completion Summary
Report UI smoke result, ablation model/runtime metadata, metrics with synthetic/real split clearly stated, review audit behavior, category breakdown, corpus availability, and all test/type/lint/CLI results. List remaining measured-versus-unverified objectives explicitly.
```
