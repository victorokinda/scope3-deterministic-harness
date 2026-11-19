# Phase 6 implementation decisions

**Status:** Implemented with explicit evidence limits  
**Related:** SPEC_04, SPEC_05, `RESEARCH_REQUIREMENTS_TRACEABILITY.md`, and `prompts/phase_6_hitl_ui_and_ablation.md`.

## Reviewer identity and event persistence

- The local workbench requires the reviewer to enter an ID before opening a case or recording a decision. This is attribution in the local prototype, not identity-provider authentication. A deployed multi-user system must integrate authenticated identity and project authorization before relying on reviewer identity.
- Local decisions are JSONL append-only events with reviewer, UTC time, prior/new state and version, changed field path/value, controlled reason, rationale, citations or explicit no-additional-evidence rationale, parent references, and canonical event/state hashes. The AI extraction and prior case payload are not overwritten.
- Approval is followed by typed handover validation and deterministic recalculation. These are appended as separate approval and calculation events; the original manifest, extraction, and prior result are preserved. Edits are restricted to JSON Pointers under `/handover` and validated with the existing Pydantic contract. This remains local JSONL storage, not a production-grade concurrent review database.

## Evaluation boundary

- The six existing fixture manifests are the only registered evaluation dataset. `synthetic` is accepted; development, validation, and held-out splits are refused until a reviewed gold corpus is registered with provenance and family-level isolation.
- Synthetic evaluation emits case inventory and explicit evidence-class/limitation metadata, not accuracy or operational scores. Metric primitives are provided for reproducible scoring when verified predictions and labels are available; missing labels are never filled in.
- A–D definitions are explicit. Fixture runs invoke no remote model and do not represent model performance. Model-backed runs must load a complete pinned A–D matrix; missing or mutable IDs fail closed. Config A remains research-only.
- No provider adapters, network calls, tuning, supplier contact, or procurement actions are added in this phase. Streamlit is an optional `ui` extra and the interface reads local captured artifacts only.

## Verification boundary

The phase's automated tests cover metric formulas, model pinning, synthetic split refusal/labeling, reviewer evidence requirements, append-only version handling, and CLI/UI entry points. A local reviewer ID is not authentication; source-backed corrections still require downstream revalidation. No real-world accuracy, latency, workflow-fit, or adoption claim is supported by the synthetic fixtures.
