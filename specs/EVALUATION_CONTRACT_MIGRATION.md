# Evaluation contract migration notes

**Target project/corpus/plan contract:** object version 0.2.1, generated schema bundle 1.5.0. Existing run/evaluation objects can retain their recorded 0.2.0 version.

## Explicit project workspace migration

`scope3-harness evaluate project migrate --project PATH --output NEW_PATH` copies a project tree to a new location, upgrades only the copied project's contract marker, and leaves the input tree intact. The destination must not exist and must remain outside the repository. This operation does not infer missing rights, access, retention, labels, split assignments, or historical run facts. Review the copied workspace and freeze a new corpus snapshot before evaluation. It is a workspace copy, not a rewrite of historical run artifacts.

Corpus snapshots are immutable source-free indexes stored at `corpus/manifest-<sha256>.json`. Frozen plans are immutable files under `plans/`; split versions are stored under `splits/`. Amendments retain hashes linking the previous plan/split to the new version and a written reason.

## Historical manifests and runs

- Keep Phase 6 manifests, JSONL events, predictions, annotations, and calculation outputs immutable. Validate them with their recorded/original schema; never rewrite them in place.
- A reader may produce a separate migration envelope with `legacy_artifact_reference`, `legacy_artifact_sha256`, `detected_schema_version`, `migrated_at`, and `unmapped_fields`. This envelope is an index/interpretation layer, not a replacement manifest.
- Populate a new field only from explicit historical evidence. Otherwise retain null/unavailable or leave it unmapped. In particular, do not infer rights status, terms hash, access basis, retention policy, project authorization, external-processing authorization, tier class, supported controls, costs, annotation passes, or held-out consumption state.
- Historical records without a complete current `RunManifest` cannot be relabeled as complete 0.2 runs and cannot receive newly computed metrics merely by migration. Deterministic results remain independently addressable by their original hashes.
- New 0.2 scored runs require explicit code/runtime/lockfile, parser, rubric, calculator, source-rights, and ledger metadata. Missing historical values remain unmapped and prevent promotion to a current scored run.
- Where no manifest hash exists, hash the preserved legacy bytes in the envelope; do not write that value into the original artifact.

## SPEC_05 decision history

SPEC_05 v1.3 and `PHASE_7_EVALUATION_DECISIONS.md` are retained historical evidence. The Phase 8 0.2 decision record explicitly supersedes conflicting Phase 7 / SPEC_05 v1.3 rights, comparison, workbench, and reporting rules. This does not establish that earlier rights gates were absent or that earlier decisions were invalid when made. SPEC_05 v1.4 records the approved 0.2 policy; v1.5 serializes project/run contracts; v1.6 removes the hidden A–D reference-tier default and advances the generated schema bundle to 1.3.0. Existing projects that explicitly stored `frontier_high` retain that value; new projects leave it unset until selection. The 2026-11-20 taxonomy amendment adds optional versioned project complexity classes and metric dimensions in schema bundle 1.4.0; it does not change prior runs or invent classes for projects before corpus discovery. No historical source eligibility or prior run status is retroactively changed.
