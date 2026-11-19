# Phase 3 Extraction Contract Decisions

**Status:** implementation decision for the SPEC_02 contract baseline. This document records serialization and adapter choices; it does not supersede SPEC_02 requirements.

## Extraction models and calculation handover

The Phase 3 schema-constrained extraction output is represented by `EPDExtractionResult`, `LifecycleClaim`, `SourceCitation`, `ProductVariantClaim`, and `ExtractionUncertainty` in `src/models/extraction.py`, with generated Draft 2020-12 JSON Schemas under `specs/contracts/`. These models preserve the raw report claim, optional canonical mapping, epistemic status, and source citation before review. They are separate from `LifecycleValue` and `ValidatedCalculationInput`: those existing contracts represent calculation handover inputs and retain their SPEC_03 role. This implements SPEC_02 §3 without changing the calculation contract's purpose.

Extraction results resolve citation IDs, enforce document/hash identity, require citations for accepted numeric claims, and require canonical indicator/module/unit for claims marked mapped. Parser-side grounding further checks raw numeric text, Decimal reconciliation, and source element/page identity. Physical unit conversion, module aggregation, and emission calculations remain out of extraction.

The `EPDExtractionResult` contract is versioned as `1.0.0` in the result field; JSON schema generation adds the repository contract version marker. Subsequent incompatible model changes require a schema/version update and regression review.

Numeric separators may be explicitly set on an extraction profile. When locale rules are absent, ambiguous grouped-thousands/decimal spellings remain unresolved rather than guessed.

## Provider configuration

`ModelConfig` requires a provider, model ID, and explicit model version/digest; `latest` is rejected. Temperature is fixed at zero. Seed is nullable because providers may not support it; absent seed is recorded as null. The optional OpenAI adapter uses the already-declared `extraction` dependency extra with Instructor structured output. Tests and the fixture CLI inject a local mock and require no credentials or network. Provider/model labels are configuration assertions; the system records them and does not independently verify a remote deployment's hidden revision.

Existing environment settings are retained and expanded with `SCOPE3_MODEL_VERSION`. `Settings.pinned_model_config()` fails closed when any required identity field is missing. API keys remain secret settings and are excluded from extraction lineage.

## Skill selection and replay

`construction_epd.v1.json` and `it_equipment_pcf.v1.json` are versioned category skill files under `src/skills/`; `climate_core.v1.json` records shared requirements. The registry deterministically routes known document categories, rejects unknown categories, and computes a SHA-256 over canonical JSON content. No model selects or mutates skills. Profile content hashes and prompt hashes are recorded with each result. The `extract fixture clean-a1-a3 --offline` command exercises the mock, schema validation, and grounding chain using explicitly synthetic source text.

## Traceability

- SPEC_00 §§5–8: no arithmetic, purpose-bound fields, versioned skills, no silent defaults.
- SPEC_01 §§2–5: parsed document hashes, source artifacts, page/table/cell locations, and coordinate frame.
- SPEC_02 §§1–7: category skills, raw/canonical claim preservation, epistemic status, strict abstention, pinned inference identity, and no arithmetic.
- SPEC_04 §§2, 4–6: immutable extraction output and replayable evidence/model/skill references.
- `RESEARCH_REQUIREMENTS_TRACEABILITY.md`, T3B-02 and T3B-03: purpose-scoped extraction, evidence/uncertainty, judge and review gates.

## Current limits

The remote Instructor/OpenAI adapter is optional and was not exercised as part of offline tests. The fixture is synthetic and establishes contract behavior only; it is not accuracy evidence. The project has no reviewed real-report gold set. Judge scoring and bounded repair belong to Phase 4 and are not implemented by this Phase 3 extraction adapter.
