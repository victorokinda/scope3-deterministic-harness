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
| B02-12 | Projects explicitly declare one immutable evaluation purpose: `capstone` or `optimization`; purpose is never inferred from a directory name or changed per run. | Separate project definitions may share frozen input references but use purpose-specific artifact profiles. Optimization runs retain compact machine-readable per-case evidence, scores, skill/config hashes, paired deltas, and failures; capstone prose/export artifacts are generated only for capstone projects. |
| B02-13 | Capstone result reporting uses a declared, saved analysis taxonomy and filters. | Keep `construction_epd`, `it_equipment_pcf`, and `it_equipment_per` distinct; report by document type, field, tier, split, source format/media type, native/scanned status, and preregistered complexity class with counts/denominators and explicit `NA`/`NOT RUN`. |
| B02-14 | Phase 0.2-B adds required project-purpose and analysis-dimension serialization without rewriting prior runs. | Shared JSON Schema bundle advances additively from 1.2.0 to 1.3.0; evaluation object version remains 0.2.0. Preserve the 1.2.0 digest file and record the new 1.3.0 digest. |
| B02-15 | Add a normal daily-run purpose alongside capstone and optimization. | `default` writes core evidence and aggregate metrics only, with no verbose per-case score file or purpose-specific report. All report/artifact generation is local and uses no additional LLM tokens. |
| B02-16 | Serialize all three project purposes and pin purpose in typed run/comparison manifests. | Add `default` to the purpose enum, require it to remain consistent with project history, and advance the shared schema bundle from 1.3.0 to 1.4.0. |

## Supersession and scope

These decisions supersede conflicting rights, model-comparison, UI-scope, and reporting statements in `PHASE_7_EVALUATION_DECISIONS.md`, `SPEC_05` v1.3, and earlier evaluation prompts for the 0.2 build. Earlier records remain in history and are not silently rewritten as if the old decision had not existed.

This is a documentation/build authorization, not authorization to acquire real data, send documents to a model provider, or run a real benchmark. The 0.2 phases must first implement the contracts and local synthetic verification path. Real evaluation remains subject to the updated readiness gates and explicit per-project processing configuration.
