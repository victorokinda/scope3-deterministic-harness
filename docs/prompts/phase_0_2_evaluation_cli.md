# 0.2-B Coding Agent Prompt — Evaluation Engine and Agent CLI

```markdown
# Phase 0.2-B: Multi-tier full-pipeline evaluation and iteration CLI

## Context
Read the 0.2 build playbook, `PHASE_8_0_2_BUILD_DECISIONS.md`, SPEC_00–SPEC_05, 0.2-A contracts/migrations, existing `src/evaluation/`, model adapters, pipeline, lineage, metrics, CLI, and tests. Confirm the current interface from source/help before editing. Work only with synthetic fixtures; do not call external providers.

## Work
1. Implement a corpus/project loader that validates source/ledger manifests, labels, family-level splits, rights/access metadata, retention references, and annotation pass completeness. Do not require a free-use rights flag.
2. Implement the primary same-case comparison across `frontier_high`, `mid`, and `low` using the same full production pipeline. Each tier creates its own immutable run ID; a comparison record links all tier runs. Keep secondary A–D architecture ablation separate and use one frozen reference tier (frontier/high by default).
3. Validate external-processing authorization before any provider-backed work. For CI, use deterministic fakes only. Snapshot exact model, prompt, skill, parser, rubric, code, schema, and calculator identities/settings.
4. Implement CLI command families documented in `docs/08_0.2_Evaluation_Build_Playbook.md`: evaluate run, compare, list, verify, and report. Final syntax must appear in help and as-built docs. Machine-readable output includes status, run/comparison IDs, and artifact paths.
5. Enable agent-driven iteration: skills are changed by the caller, content-addressed at run start, and compared across fresh development/validation runs. Do not mutate skills, prompts, labels, splits, or prior runs from the CLI.
5a. Each project declares one immutable `purpose` in `project.json`: `default`, `capstone`, or `optimization`. `default` is the normal daily mode. Never infer purpose from a directory name and do not allow a per-run override. Separate projects may reference the same frozen corpus/split while keeping their artifact stores isolated.
5b. Optimization-purpose runs emit a compact machine-readable tuning bundle: per-case KIE predictions/scores, aggregate metric numerators/denominators, paired case deltas against explicitly selected prior development/validation runs, skill/model/prompt/parser/rubric/schema/code hashes, and per-case/stage failure records. `report` regenerates this machine report only. Do not generate capstone prose or capstone export/report bundles for these runs. Retain enough case-level data to diagnose regressions; do not retain only aggregates.
5c. Capstone-purpose runs retain the evaluation evidence needed by the later reporting phase. They are the only purpose eligible for capstone report-back artifacts; `report` generates those artifacts only for these projects. The report command selects the output profile from the immutable project purpose.
5d. Default-purpose runs persist the minimum daily-run evidence: manifest, predictions, stage events/errors/timings, calculation outputs, and aggregate metric records. Omit verbose per-case score records and all purpose-specific report/prose files. `report` returns the existing metrics artifact without generating a duplicate. Artifact/report generation must remain deterministic local code and must never invoke an LLM or add inference tokens in any purpose.
6. Prevent held-out label access during iteration. Require a frozen plan and one-time final intent for held-out scoring; track consumption against split/plan hashes. Re-scoring requires a new approved split/data version and documented amendment.
7. Isolate caches by source/parser config and by run/case/model/skill/prompt for inference, judge, and outputs. Reuse parsing only on identical hashes/configuration.
8. Save predictions, stage events/errors/timings, calculation outputs, metric numerator/denominators, model cost when attributable, and artifact hashes. Failures remain visible and cannot produce success-shaped metrics.
9. Implement reproducible comparison with paired cases; do not silently drop failed/missing runs. Treat undefined metrics/cost as `NA`.
10. Validate declared analysis dimensions on cases: document type (`construction_epd`, `it_equipment_pcf`, `it_equipment_per`, `unknown`), field, tier, split, source format/native-vs-scanned status, and a versioned/preregistered complexity class. Preserve dimensions and denominators in saved score records so Phase 0.2-C/D can slice results without recomputing predictions. Keep PCF and PER distinct.
11. Extend the typed project/run/metric contracts and generated schemas as needed for all three purposes and analysis dimensions. Update migration notes without rewriting historical artifacts. Validate that the project purpose cannot be changed per run and that unknown/missing taxonomy values remain explicit rather than inferred from filenames or model output.

## Guardrails
- Keep all arithmetic inside deterministic calculator code.
- Config A remains research-only and never feeds production results.
- Do not tune on held-out labels or use run history to alter gold labels.
- Do not infer model tiers or silently substitute a provider/model.
- Do not make paid/network calls, download data, expose secrets, or include raw source bytes in exports.

## Verification
Test all command behavior with synthetic fixtures and fake providers, including tier matrix validation, all three output profiles, default-mode omission of verbose/report artifacts, optimization compact output/no capstone prose, capstone report eligibility, local zero-token report generation, paired comparison by skill hash and declared dimensions, run immutability, cache isolation, held-out denial/consumption, partial failure, cost `NA`, and report regeneration. Run `pytest tests/unit/test_tier_registry.py tests/unit/test_evaluation_dataset.py tests/unit/test_metrics.py tests/integration/test_evaluation_run.py tests/integration/test_evaluation_cli.py -q`; `scope3-harness evaluate --help`; `scope3-harness evaluate run --help`; a synthetic offline run for each purpose; `ruff check src tests`; and `mypy src`. Adjust new test paths only to match actual conventions and update the playbook. Report exact final help, artifact schemas for all three purposes, run layout, and limitations. Do not claim a real model comparison.
```
