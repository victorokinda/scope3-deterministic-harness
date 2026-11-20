# Scope 3 Deterministic Divide — SDD Contract Suite

This directory contains the selected build methodology, six normative contracts, and the requirement traceability map from the stakeholder-derived Step 4 dossier. Read the methodology and traceability map first, then implement the specs in stage order. All defaults accepted during the architectural interview are incorporated; unresolved behavior is represented as abstention, review, or a versioned configuration rather than an undocumented assumption.

1. [SDD methodology](SDD_METHODOLOGY.md)
2. [SPEC_00 — Vision, goals, architecture](SPEC_00_Vision_Goals_and_Architecture.md)
3. [SPEC_01 — Ingestion and preprocessing](SPEC_01_Ingestion_and_Preprocessing.md)
4. [SPEC_02 — KIE and climate reasoning](SPEC_02_KIE_and_Climate_Reasoning.md)
5. [SPEC_03 — Deterministic calculator and scripts](SPEC_03_Deterministic_Calculator_and_Scripts.md)
6. [SPEC_04 — HITL interface and audit lineage](SPEC_04_HITL_User_Interface_and_Audit_Lineage.md)
7. [SPEC_05 — Evaluation, ablation, and testing](SPEC_05_Evaluation_Ablation_and_Testing.md)
8. [Research requirement traceability](RESEARCH_REQUIREMENTS_TRACEABILITY.md)
9. [Phase 7 evaluation decisions](PHASE_7_EVALUATION_DECISIONS.md)
10. [0.2 evaluation build decisions](PHASE_8_0_2_BUILD_DECISIONS.md)
11. [Evaluation contract migration notes](EVALUATION_CONTRACT_MIGRATION.md)
12. [0.2 as-built draft](../docs/09_0.2_As_Built.md)

## Contract schema index

Generated JSON Schemas live in `contracts/`. The shared schema bundle is **1.3.0**; evaluation records use object contract version **0.2.0**. Evaluation schemas: `EvaluationProject`, `RetentionPolicy`, `SourceRightsRecord`, `ExternalProcessingAuthorization`, `CostSchedule`, `TierProfile`, `TierRegistry`, `SplitPermission`, `AnnotationPass`, `AnnotationRecord`, `ModelPredictionRecord`, `OperationalHITLDecision`, `StageOutput`, `EvaluationError`, `MetricValue`, `DeterministicResultReference`, `EvaluationRunManifest`, `HeldOutScoringState`, `ComparisonManifest`, and `CapstoneArtifactReference`. `EvaluationRunManifest` is distinct from the legacy calculation `RunManifest`. Regenerate with `scope3-harness contracts build`; check exact parity with `scope3-harness contracts validate`. Do not alter old run artifacts to conform to new schemas.

The historical implementation build is Phases 0–6, followed by the Phase 7 evaluation-readiness documentation. The 0.2 build proceeds through phases A–D; its current implementation and gate status are tracked in [`BUILD_PROGRESS.md`](../BUILD_PROGRESS.md), and the as-built page remains a draft until the gates are reconciled. After Phases 0–6, use the
[Phase 7 evaluation readiness and execution prompt](prompts/phase_7_evaluation_readiness_and_execution.md)
to reconcile as-built documentation, satisfy the playbook's pre-evaluation gates,
and prepare the [Task 7 evaluation playbook](../docs/07_Evaluation_and_Ablation_Playbook.md).
The separate [corpus acquisition agent instructions](../docs/prompts/agent_corpus_acquisition.md)
describe candidate sourcing, rights review, downloads, and provenance capture.
Phase 7 does not waive any SPEC_05
entry criteria or imply that a real-corpus evaluation has been completed.

For the 0.2 evaluation expansion, use the [0.2 evaluation build playbook](../docs/08_0.2_Evaluation_Build_Playbook.md) and its [phase prompts](../docs/prompts/README.md). The 0.2-B tag is not merged into current `main`; see the build progress record before treating its requirements as implemented. The 0.2 decisions supersede the 2026-11-19 Phase 7 rights, model-comparison, UI-scope, and reporting choices where they conflict. The historical Phase 7 record remains for audit history.

Performance thresholds are study targets, not demonstrated results. Refer to SPEC_00 and SPEC_05 for the research dossier's limits and required evaluation evidence.

## Contract change protocol

The contracts are versioned baselines, not immutable against evidence. A proposed change must identify the affected contract/version, rationale and source, old/new behavior, downstream schema and API impact, migration/replay implications, and tests/acceptance gates. Update the relevant traceability rows and phase prompts in the same change. Changes to arithmetic, category boundaries, accounting treatment, data selection, uncertainty, or compatibility require explicit recorded decisions; defaults must never silently change. Distinguish GHG Protocol or other external guidance from stakeholder interview findings. Until a semantic change is reviewed and merged, the existing contract remains authoritative.
