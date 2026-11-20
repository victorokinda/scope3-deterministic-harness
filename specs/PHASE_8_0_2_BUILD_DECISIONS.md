# 0.2 Evaluation Build Decisions

**Status:** User-approved build direction, 2026-11-20  
**Authority:** Amendments to SPEC_00, SPEC_01, SPEC_04, and SPEC_05 for the 0.2 build.  
**Build playbook:** [`docs/08_0.2_Evaluation_Build_Playbook.md`](../docs/08_0.2_Evaluation_Build_Playbook.md)

## Decision log

| ID | Decision | Consequence |
|---|---|---|
| B02-01 | Evaluation does not require free-use or redistribution rights. | Record source, access basis, hash, rights/terms status, restrictions, and project authorization. Never treat evaluation eligibility as a license or permission to redistribute. |
| B02-02 | Keep local source copies in a project-configured, access-controlled workspace when needed for replay. | Keep raw files outside Git; save retention and export policies with project/run metadata; reports and comparison bundles contain hashes/references, not source files, by default. Require configured retention or explicit owner disposition before purge. |
| B02-03 | Preserve the 40-document target and mixed construction EPD / IT PCF-PER scope. | Report actual category counts; do not force quotas. Keep real versus synthetic ledger pairing explicit. |
| B02-04 | Primary comparison runs frontier/high, mid, and low model tiers through the same full production pipeline on the same cases. | Model profiles are configurable and exact IDs/settings are recorded. Tier assignment is explicit, not inferred. Include quality, safety, latency, cost, and lineage measures. |
| B02-05 | Retain A–D as a secondary architecture ablation. | A–D use one preregistered reference tier (default frontier/high); Config A stays research-only. |
| B02-06 | A local UI supports the complete workflow from document-folder and ledger selection through annotation, evaluation, calculation, metrics, results, and artifacts. | Keep annotation labels separate from operational HITL decisions. Show stage blockers and metric denominators. Hosted multi-user access is out of this build. |
| B02-07 | An agent can iterate KIE skill files through scriptable CLI runs, comparison, and report regeneration. | Skill edits are agent/user controlled. Each iteration receives a new immutable run ID and skill/prompt/input hashes. Use development/validation for iteration; gate held-out scoring to one frozen final action. |
| B02-08 | Every run gets a machine-readable artifact bundle and Method, Results, and Discussion draft snippets. | Snippets are generated only from saved run data, use explicit `NA`/`NOT RUN` text when evidence is absent, and cite run artifacts. Comparison artifacts list exact constituent run IDs. |
| B02-09 | External model processing is explicitly enabled per project before source content is sent. | Show provider/model routing before launch; capture the authorization setting and actual provider/model controls per run. |
| B02-10 | Project-owner annotation with a delayed second pass remains the default study protocol; additional annotators are supported. | Record annotator count, pass history, and adjudication. Do not describe self-review as independent annotation. |
| B02-11 | Evaluation records use immutable, versioned project/run/annotation/prediction/HITL/result contracts with explicit references and hashes. | Shared JSON Schema bundle 1.2.0 and evaluation object version 0.2.0; historical artifacts stay unchanged and migrate only through a separate evidence-preserving envelope. |

## Supersession and scope

These decisions supersede conflicting rights, model-comparison, UI-scope, and reporting statements in `PHASE_7_EVALUATION_DECISIONS.md`, `SPEC_05` v1.3, and earlier evaluation prompts for the 0.2 build. Earlier records remain in history and are not silently rewritten as if the old decision had not existed.

**Implementation supersession (2026-11-20):** B02-05's historical `frontier_high` default is superseded by the no-hidden-default guardrail: the project reference tier is nullable until an ablation launch, and the user must explicitly choose the reference tier. SPEC_05 v1.6 advances the shared schema bundle to 1.3.0. This implementation note does not alter the historical decision table.

This is a documentation/build authorization, not authorization to acquire real data, send documents to a model provider, or run a real benchmark. The 0.2 phases must first implement the contracts and local synthetic verification path. Real evaluation remains subject to the updated readiness gates and explicit per-project processing configuration.

## Accepted 2026-11-20 amendment

**B02-12 — Project-configured complexity taxonomy.** After corpus discovery, the project owner may define a versioned list of complexity classes and assign classes to documents. Freeze the taxonomy before final sample/split selection; do not infer classes from model output. Until a corpus is discovered and classified, complexity breakdowns remain `NA`/`NOT RUN`. `AnalysisDimensions` and project/metric contract fields are added in schema bundle 1.4.0. This amendment does not adopt the tagged 0.2-B branch's unrelated `EvaluationPurpose` contract fields or its separate run format.
