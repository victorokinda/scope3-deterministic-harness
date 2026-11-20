# Phase 7 Evaluation Decisions

**Status:** Approved study-specific clarifications, 2026-11-19
**Authority:** SPEC_05 v1.3 and the Phase 7 readiness prompt. These decisions define the present study protocol; they do not claim that a corpus has been acquired, provider controls are available, or any evaluation gate has passed.

**Historical status:** For the 0.2 build, see [`PHASE_8_0_2_BUILD_DECISIONS.md`](PHASE_8_0_2_BUILD_DECISIONS.md). Its decisions supersede D7-03 (open-rights-first/fallback gate), D7-09 (cross-model comparison exploratory), and any narrower HITL-only UI or non-run-versioned reporting language. Other Phase 7 study choices remain in force unless 0.2 explicitly amends them.

## Decision log

| ID | Decision | Implementation in study documents |
|---|---|---|
| D7-01 | Target 40 documents within SPEC_05's 30–50 range. Include construction EPDs and IT equipment PCFs/PERs; seek both PCFs and PERs where suitable. | `SPEC_05` §2, playbook, acquisition instructions. |
| D7-02 | Do not preassign construction/IT or complexity quotas. Candidate discovery informs exact counts; freeze counts before final sample selection. | Playbook and acquisition instructions. Do not use Task 7's EPD-only 40/40/20 quotas. |
| D7-03 | Prefer sources with clear open-use rights. If the eligible open-rights pool is insufficient to reach 40, the study may use genuine publicly accessible sources with unresolved reuse/retention terms as a last-resort exception. Do not bypass restrictions or use a source with a known explicit prohibition. Mark `rights_unresolved_public_fallback`, retain source/terms provenance and hashes, do not redistribute, and do not call these documents rights-cleared. | SPEC_05 §2 and gate disposition; report open-rights and fallback groups separately. Public availability is not treated as a license or legal conclusion. |
| D7-04 | Seek authorized real procurement rows when available. If unavailable, pair representative synthetic ledger rows with documents for KIE evaluation; label `synthetic_ledger` and exclude those cases from ledger matching and observed workflow claims. | SPEC_05 §2, playbook, acquisition instructions. |
| D7-05 | KIE field quality is the primary outcome. Routing, calculation/replay, lineage, and manual interpretation are supporting outcomes and safety checks. | SPEC_05 §2, playbook and Task 7 guide. |
| D7-06 | Project owner is the sole annotator. The owner performs a delayed second pass across all labels without model predictions. Report no independent annotator/adjudication as a limitation. | Study deviation recorded in SPEC_05 §2, playbook and run manifest. General two-annotator contract remains for future studies where feasible. |
| D7-07 | Split by document/product family. Set split counts after candidate inventory and freeze before tuning or scoring. Use held-out labels once. | Playbook; split manifest must record grouping and assignment procedure. |
| D7-08 | Config D primary threshold remains fixed at θ=0.90. Any validation-only sweep is secondary; 0.90 remains an engineering score, not a calibrated probability. | Playbook and analysis plan. |
| D7-09 | Primary A–D comparison uses one pinned model across configurations where possible. Select exact provider/model IDs after access is confirmed and before preregistration/scoring; record only controls actually supported and observed. Cross-model sensitivity is separate/exploratory. | Playbook, model matrix and run manifest. |
| D7-10 | Manual baseline measures document interpretation only: product/variant, extracted fields, unit/boundary/citation decisions, and abstentions. It excludes ledger matching and downstream workflow. | Playbook and manual timing record. |
| D7-11 | Spend-based versus activity-based comparison is exploratory and conditional on suitable factor evidence. Report differences in either direction without a predicted green-premium result. Source a credible U.S. or EU EEIO factor set; match ledger geography, default to U.S. if synthetic/no geography, and document factor ID/year/currency/sector mapping and normalization assumptions. | Playbook and acquisition agent instructions. |
| D7-12 | The highest lettered suffix denotes the latest historical phase tag. Update the orchestration playbook's mapping to the existing latest tags; retain earlier tags as history and do not move/create tags. | `docs/05_Architect_Orchestration_Playbook.md` and `BUILD_PROGRESS.md`. |

## Gate interpretation and remaining evidence

The rights/provenance gate is not passed merely because this study policy permits a last-resort unresolved-rights group. It can pass only after the candidate inventory documents each source's status, the open-rights shortfall trigger, any fallback inclusion rationale, permitted access/storage handling, hashes, and separation in reporting. No document with a known explicit prohibition or access restriction requiring bypass is eligible. The status remains visibly unresolved and is not described as rights-cleared.

The synthetic-ledger fallback does not satisfy real ledger/workflow evidence. It permits KIE evaluation against the same source cases when actual procurement rows are unavailable; ledger-matching and workflow claims stay out of scope for those cases.

Other real-run gates remain blocked until corpus acquisition, annotation and delayed second pass, family-level split freeze, exact model matrix, run freeze, implementation of corpus execution/scoring/output generation, and required operational review are complete. No evaluation is authorized by this decision record alone.

## Contract change record

- **SPEC_05:** version 1.2 → 1.3. Added study target, open-rights-first/unresolved-public fallback pathway, synthetic-ledger KIE fallback, and primary-outcome/manual-baseline scope. Future studies continue to use the general annotation requirement unless separately amended.
- **Phase 7 prompt:** aligned tag mapping, corpus/rights gate, KIE primary outcome, single-annotator protocol, and ledger fallback with this approved study design.
- **Traceability:** Q07 public-data mapping now points to SPEC_05 §2's explicit rights-status and provenance handling; this study exception does not reinterpret public access as a license.
- **Git history:** no tags moved or created. Phase tag map records the latest existing tag per phase and the suffix convention.
