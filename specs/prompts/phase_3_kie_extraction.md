# Phase 3 Coding Agent Prompt — KIE and Climate Skills

```markdown
# Phase 3: Schema-Constrained KIE Agent & Climate Reasoning

## @Context / Contract References
Read `specs/SPEC_00_Vision_Goals_and_Architecture.md`, `SPEC_01_Ingestion_and_Preprocessing.md`, `SPEC_02_KIE_and_Climate_Reasoning.md`, `SPEC_04_HITL_User_Interface_and_Audit_Lineage.md`, and `RESEARCH_REQUIREMENTS_TRACEABILITY.md`. Inspect current Pydantic extraction schemas, parsed-document/table contracts, skill registry, model configuration, and CLI. Implement the shared core and two category skills: construction EPD and IT equipment PCF/PER.

## Task & Implementation Instructions
Implement `src/extraction/client.py`, `prompts.py`, `profiles.py`, `skills.py`, `parsers.py`, and `grounding.py`, with versioned files in `src/skills/`.

1. Define protocol `extract(document: ParsedDocument, profile: ExtractionProfile, skill: ClimateSkill, model_config: ModelConfig) -> EPDExtractionResult`. Use Instructor/Pydantic structured output or the configured provider's native schema mode. Mock the client for offline tests.
2. `ClimateSkill` includes skill ID/version/hash, supported category/method/standard versions, terminology/indicator rules, field selection, variant/scenario rules, abstentions, examples, prohibited inferences, judge rubric, and regression fixture IDs. Implement shared `climate_core`, `construction_epd`, and `it_equipment_pcf`; selection is deterministic from document/user context and is logged.
3. Require source evidence before canonical mappings. Keep raw numeric string, unit, row/column/citation, parsed Decimal, normalized enum, epistemic status (`reported`, `inferred_mapping`, `reviewer_confirmed`, `unknown`), and mapping status distinct. Verify each numeric string parser-side against its source excerpt/table cell.
4. Construction skill must distinguish A1/A2/A3/A1–A3, GWP-total/fossil/biogenic/luluc, standard edition, declared unit, product variants, and explicit physical properties. Never combine modules or calculate emissions here.
5. IT equipment skill must accept varied manufacturer PCF/PER conventions; capture product/model/configuration, reporting period, geography, technology, method, metric, unit, boundary, scenarios, allocation assumptions, assurance status/type, and primary/secondary data share as reported where present. Preserve quality gaps and flag non-cradle-to-gate values as unsuitable for Cat1/2 unless separable upstream values are evidenced. Map only where evidence supports it; retain unmapped claims and route uncertainties to HITL. No implicit headline/scenario selection.
6. Extract only fields requested by `ExtractionProfile`; profile names user/decision purpose and has a version/hash. Preserve all relevant source material for replay. Source availability and pilot context are metadata, not proof of general applicability.
7. Require an explicit pinned provider and model ID/version from configuration; do not choose a mutable `latest` alias. Request temperature 0.0 and fixed seed only where provider supports them. Store actual provider/model/version, prompt/skill/schema hashes, parameters, retries and outputs. If seed is unavailable, record null; never promise remote determinism based on T=0.
8. Implement strict abstention for ambiguous table rows, numeric notation, variant, indicator, boundary, unit, or scenario. Add local mocked fixtures and `scope3-harness extract fixture <id> --offline`.

## Strict Guardrails & Anti-Patterns
- Never allow the LLM to execute arithmetic, sum A1+A2+A3, scale quantities, perform Pint conversions, or multiply emissions.
- Never swallow provider/schema/grounding exceptions or substitute invented factor, unit, boundary, variant, scenario, product, or seed.
- Never present a reported PCF as verified or claim an EPD equivalence without a cited mapping.
- Never use synthetic fixture performance as real-world accuracy. The source dossier has no reviewed EPD/PCF gold set.
- Never stub core extraction or grounding with `pass`, `TODO`, fixed successful outputs, or fake citations.

## Test-First / Verification Loop
Add tests for skill routing, schema failures, missing citations, raw/canonical preservation, locale/scientific notation, wrong-cell references, ambiguity abstention, category boundaries, profile-based field selection, and provider metadata. Run `pytest tests/unit/test_skill_selection.py tests/unit/test_grounding.py tests/integration/test_extraction_contract.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness extract fixture clean-a1-a3 --offline`. CI must run without model credentials/network. Fix failures and rerun.

## Phase Completion Summary
Report skill versions/hashes, supported providers/structured-output mode, recorded inference controls, fixture source status, abstention coverage, command results, and remaining limitations. Confirm that no arithmetic is performed in extraction.
```
