# 0.2-D Coding Agent Prompt — Capstone Outputs and As-Built Closeout

```markdown
# Phase 0.2-D: Reproducible reporting, capstone snippets, and as-built documentation

## Context
Read `docs/08_0.2_Evaluation_Build_Playbook.md`, `PHASE_8_0_2_BUILD_DECISIONS.md`, SPEC_00–SPEC_05, outputs/contracts from 0.2-A through 0.2-C, current README, `BUILD_PROGRESS.md`, docs/spec indexes, and all actual CLI help. Do not infer completion from plans or previous prompts.

## Work
1. Generate per-run `report.md` and separate `capstone/method.md`, `results.md`, and `discussion.md` from immutable manifests, labels, predictions, metrics, stage events, calculation/replay, and comparison references.
1a. Enforce the project output profile. Only projects whose immutable `project.json` declares `purpose: capstone` receive capstone prose snippets and capstone report/export bundles. For `purpose: optimization`, regenerate only the compact machine-readable tuning report (per-case scores, aggregate numerator/denominator metrics, paired skill-version deltas, hashes, and failures); never emit capstone prose. For `purpose: default`, retain only the existing concise daily summary and core evidence; do not generate any additional prose/report bundle. Report generation is local deterministic code and never calls an LLM in any mode. Directory names and run flags cannot override project purpose.
2. Add assertion provenance: each report claim points to run ID and artifact/metric path. Emit explicit `NA` or `NOT RUN` where data are absent. Report sample counts, denominators, intervals, exclusions, failures, synthetic/real evidence class, source access/rights metadata, annotation limitation, model tier/provider/ID, skill/prompt/parser hashes, cost/latency, and limitations.
2a. In capstone Results, generate overall metrics plus saved, reproducible breakdowns and selectable views by document type (`construction_epd`, `it_equipment_pcf`, `it_equipment_per`, `unknown`), field, tier, split, source format/media type, native-versus-scanned status, and preregistered complexity class. Keep PCF and PER separate. Show counts and metric denominators in every slice; use `NA`/`NOT RUN` for unsupported or empty slices, and disclose small denominators instead of hiding them.
3. Generate comparison bundles against exact child run IDs. Make report regeneration deterministic and never rerun providers or rewrite run records.
4. Exclude raw source files and restricted ledger rows from report/export bundles by default. Verify all linked source hashes and report unavailable replay inputs after configured purge.
5. Create `docs/09_0.2_As_Built.md` only after actual phase gates are complete. Include actual features, commands copied from current help, schemas, artifact layout, UI workflow, verification results, test data classes, provider calls actually made, retention/export behavior, gate status, defects, and open work.
6. Update README, `BUILD_PROGRESS.md`, SPEC/docs navigation, and the evaluation playbook to match implementation. Do not rewrite old decision records; add supersession notes where needed.

## Guardrails
- Do not invent results, screenshots, commands, test runs, model IDs, or completion evidence.
- Do not state rights clearance or redistribution permission from evaluation eligibility.
- Do not claim population representativeness, causal tier effects, regulatory compliance, or professional assurance.
- Do not overwrite user-edited capstone text; create a new versioned artifact.

## Verification
Use synthetic saved runs to test deterministic regeneration and all missing-data paths. Verify links/hashes, run comparisons, source-free export, and no success-shaped output for incomplete runs. Run `pytest tests/unit/test_evaluation_report.py tests/integration/test_capstone_artifacts.py tests/integration/test_evaluation_cli.py -q`; `scope3-harness evaluate report --help`; `scope3-harness evaluate verify --help`; synthetic report regeneration; `ruff check src tests`; `mypy src`; and applicable UI smoke. Adjust test paths only to match actual conventions and update the build playbook. Final response lists exact commands/results and states whether as-built evidence is complete. If any prior phase gate is missing, record that blocker and leave the final as-built marked draft.
```
