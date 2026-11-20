# 0.2-A Coding Agent Prompt — Evaluation Contracts and Migration

```markdown
# Phase 0.2-A: Evaluation contracts, project registry, and migration

## Context
Read `specs/PHASE_8_0_2_BUILD_DECISIONS.md`, SPEC_00, SPEC_01, SPEC_02, SPEC_04, SPEC_05, the SDD methodology, requirement traceability, existing models/schemas, Phase 6/7 decisions, current evaluation code, and `docs/08_0.2_Evaluation_Build_Playbook.md`. Inspect the full repository and git status before editing. This phase defines contracts and migration; do not make provider calls or access real data.

## Work
1. Amend/version Pydantic and JSON Schema contracts for evaluation project settings, rights/access metadata, retention/export policy, annotation/pass history, tier profiles (`frontier_high`, `mid`, `low`), external-processing authorization, immutable run/comparison manifests, per-stage outputs, metrics, and capstone artifact references.
2. Preserve separate records for source documents, annotations, model predictions, operational HITL decisions, and deterministic results. Define explicit references and hashes between them.
3. Define run statuses including queued/running/complete/partial/failed/blocked and error records; partial failures cannot be represented as successful metrics.
4. Keep source eligibility independent of free-use rights. Record rights/terms status, access basis, source/terms reference, hash, restrictions, and project authorization. Specify local-only source storage outside Git, configurable retention, and report/export bundles without source bytes by default.
5. Define exact tier registry fields and model/runtime metadata. Tier classification is explicit configuration; reject absent/ambiguous profiles and mutable `latest` IDs for scored runs. Capture supported controls honestly; include cost metadata only when sourced.
6. Define split permissions and held-out one-time final scoring state. Iteration APIs cannot retrieve held-out labels. Secondary A–D config retains a single preregistered reference tier.
7. Add migration notes for historical manifests and `SPEC_05` v1.3 decisions. Do not rewrite old runs or assert that earlier rights gates were never in force.
8. Update traceability, schema index, phase prompts, and build decision records as needed.
9. Record migration behavior in `specs/EVALUATION_CONTRACT_MIGRATION.md`; preserve historical run bytes and report each generated schema digest in the closeout.

## Guardrails
- Do not weaken source evidence, calculation, accounting, or deterministic-divide contracts.
- Do not equate evaluation eligibility with a license or redistribution right.
- Do not store secrets, raw restricted ledger rows, or source documents inside a report bundle.
- Do not change historical run/label artifacts in place.
- Do not add placeholder schemas, `TODO`, or always-success defaults.

## Verification
Add contract/migration tests using synthetic data only. Run `pytest tests/unit/test_evaluation_contracts.py tests/unit/test_run_manifest.py tests/unit/test_annotation_contracts.py -q`; `scope3-harness contracts validate`; `ruff check src tests`; and `mypy src`. Adjust test paths only to match actual repository conventions and update this prompt/playbook in the same change. No live provider or real corpus access. Report exact schema versions/digests, migration behavior, commands/results, and unresolved questions.
```
