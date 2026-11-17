# Spec-Driven Development Methodology

**Status:** Build contract, version 1.1
**Applies to:** Datacenter construction materials and IT equipment product carbon footprint (PCF) workflow.

## Selected method

Use **Contract-First, Schema-Driven Development with Golden Fixture TDD**. Treat the reviewed Step 4 dossier's Tier 3B module matrix and 37 Level 3 requirements as the stakeholder-derived requirements baseline; consult `RESEARCH_REQUIREMENTS_TRACEABILITY.md` for source subgroup/idea/extract lineage and the contract location of every ID. Define the typed handover contracts and JSON Schemas before implementing adapters. For each stage, keep a compact set of reviewed gold fixtures containing the source artifact, expected extraction, evidence locations, decisions, and calculation result. The agent implements against these contracts; it does not infer missing business rules from examples.

### Stage contract cycle

1. Write or amend the Markdown contract and its Pydantic v2 model.
2. Export the canonical JSON Schema and store its digest with the release.
3. Add or update fixtures that cover normal, boundary, exception, and abstention cases.
4. Implement the smallest stage that satisfies the schema and deterministic invariants.
5. Run contract, fixture, integration, and property-based tests; review diffs in outputs and lineage.
6. Version the contract, rules/skill files, parser/model configuration, fixtures, and migration notes together.

No stage may silently coerce an invalid value, infer an undocumented selection, or discard source evidence. Contract changes require migration notes and regression review. Model or skill changes do not change calculation code or historical run records.

## Contract layers

- **Source contracts:** immutable document and procurement ledger identities, byte hashes, parser artifacts, and source locations.
- **Semantic contracts:** extracted claims, verbatim source strings, canonical mappings, and uncertainty/abstention reasons.
- **Calculation handover:** validated quantities, units, selected indicator and boundary, conversion bridges, and explicit inclusion decisions. Only this contract crosses the deterministic divide.
- **Decision/event contracts:** append-only record of human/system selections, rationale, evidence, actor, timestamp, and resulting state version.
- **Output contracts:** line and project totals, calculation trace, exceptions, and machine-verifiable lineage manifest.

## Golden fixture policy

Every fixture has a stable ID, category (`construction` or `it_equipment`), corpus/split, source hash, expected extracted fields with citations, expected uncertainty flags, selected skill and schema versions, expected calculator result or exception, and expected lineage event types. Fixtures must include locale-specific numbers, scientific notation, table continuations, multi-product reports, ambiguous boundaries, both aggregate and disaggregated A1–A3, PCFs with multiple scenarios, missing physical bridges, and reviewer overrides. Held-out evaluation cases cannot be used to tune rules.

## Release gates

Hard gates are schema validity, source/evidence traceability for every accepted value, no hidden selection, dimensional validity, deterministic replay of calculation, and zero calculator drift on fixed inputs. Extraction F1, reviewer referral rate, latency, and labor reduction are measured outcomes; the dossier reports that these were not measured in the research run. Proposed values (for example, 95% F1, 20% referrals, 30 seconds, 40% time reduction) are hypotheses until supported by a labeled benchmark and matched manual baseline.

## Change control

All material changes carry a version, author/actor, timestamp, reason, affected contracts and fixtures, before/after schema or skill hashes, and migration/replay behavior. Reviewer corrections become candidate fixtures only after curation. Skill-file edits require regression evaluation and held-out evaluation before release. Fine-tuning model weights is outside the default method and requires a separate approved experiment, pinned model artifacts, and its own evaluation.
