# Evaluation contract migration notes

**Target evaluation contract:** object version 0.2.0, generated schema bundle 1.4.0.

The 1.3.0 schema bundle added required project purpose and typed analysis dimensions. Bundle 1.4.0 adds `default` to the purpose enum and pins project purpose into run/comparison manifests. Historical project/run manifests remain unchanged; readers may expose absent purpose/dimensions as unavailable but must not infer them from paths or source filenames. New evaluation projects must declare purpose and explicit case dimensions.

## Historical manifests and runs

- Keep Phase 6 manifests, JSONL events, predictions, annotations, and calculation outputs immutable. Validate them with their recorded/original schema; never rewrite them in place.
- A reader may produce a separate migration envelope with `legacy_artifact_reference`, `legacy_artifact_sha256`, `detected_schema_version`, `migrated_at`, and `unmapped_fields`. This envelope is an index/interpretation layer, not a replacement manifest.
- Populate a new field only from explicit historical evidence. Otherwise retain null/unavailable or leave it unmapped. In particular, do not infer rights status, terms hash, access basis, retention policy, project authorization, external-processing authorization, tier class, supported controls, costs, annotation passes, or held-out consumption state.
- Historical records without a complete current `RunManifest` cannot be relabeled as complete 0.2 runs and cannot receive newly computed metrics merely by migration. Deterministic results remain independently addressable by their original hashes.
- New 0.2 scored runs require explicit code/runtime/lockfile, parser, rubric, calculator, source-rights, and ledger metadata. Missing historical values remain unmapped and prevent promotion to a current scored run.
- Where no manifest hash exists, hash the preserved legacy bytes in the envelope; do not write that value into the original artifact.

## SPEC_05 decision history

SPEC_05 v1.3 and `PHASE_7_EVALUATION_DECISIONS.md` are retained historical evidence. The Phase 8 0.2 decision record explicitly supersedes conflicting Phase 7 / SPEC_05 v1.3 rights, comparison, workbench, and reporting rules. This does not establish that earlier rights gates were absent or that earlier decisions were invalid when made. SPEC_05 v1.4 records the approved 0.2 policy; v1.5 serializes project/run contracts. No historical source eligibility or prior run status is retroactively changed.
