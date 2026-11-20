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
6. Prevent held-out label access during iteration. Require a frozen plan and one-time final intent for held-out scoring; track consumption against split/plan hashes. Re-scoring requires a new approved split/data version and documented amendment.
7. Isolate caches by source/parser config and by run/case/model/skill/prompt for inference, judge, and outputs. Reuse parsing only on identical hashes/configuration.
8. Save predictions, stage events/errors/timings, calculation outputs, metric numerator/denominators, model cost when attributable, and artifact hashes. Failures remain visible and cannot produce success-shaped metrics.
9. Implement reproducible comparison with paired cases; do not silently drop failed/missing runs. Treat undefined metrics/cost as `NA`.

## Guardrails
- Keep all arithmetic inside deterministic calculator code.
- Config A remains research-only and never feeds production results.
- Do not tune on held-out labels or use run history to alter gold labels.
- Do not infer model tiers or silently substitute a provider/model.
- Do not make paid/network calls, download data, expose secrets, or include raw source bytes in exports.

## Verification
Test all command behavior with synthetic fixtures and fake providers, including tier matrix validation, paired comparison, skill-hash changes, run immutability, cache isolation, held-out denial/consumption, partial failure, cost `NA`, and report regeneration. The current repository's focused test paths are `tests/unit/test_ablation_configs.py`, `tests/unit/test_metrics.py`, `tests/unit/test_evaluation_report.py`, `tests/integration/test_evaluation_run.py`, `tests/integration/test_evaluation_cli.py`, and `tests/integration/test_capstone_artifacts.py`; run them with `uv run pytest ... -q`. Inspect `scope3-harness evaluate --help` and `scope3-harness evaluate run --help`; run a successful project-scoped synthetic case through the explicit mock profile and separately confirm the legacy `evaluate --offline --config B --split synthetic` output is fixture inventory only. Run `uv run ruff check src tests` and `uv run mypy src`. Record missing dedicated held-out/cache/skill-snapshot test coverage as incomplete rather than treating adjacent tests as equivalent. Report exact help, artifact schema, run layout, and limitations. Do not claim a real model comparison.
```
