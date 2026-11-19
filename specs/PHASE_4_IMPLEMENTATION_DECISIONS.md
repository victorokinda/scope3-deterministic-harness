# Phase 4 implementation decisions

**Status:** Implemented contract amendments and offline engineering gate  
**Related:** SPEC_00, SPEC_02, SPEC_04, SPEC_05, `RESEARCH_REQUIREMENTS_TRACEABILITY.md`, and `prompts/phase_4_hierarchical_judge.md`.

## Contract amendments

- The implemented state name is `AUTO_PASSED`, matching SPEC_04 §2 and the Phase 4 prompt. The earlier Phase 0 enum name `AUTO_ACCEPTED` is removed rather than retained as a serialized alias. `NEEDS_REVIEW` is also represented explicitly. The existing transition model now validates transitions into these states.
- The prompt's example path `tests/fixtures/synthetic/ambiguous_epd.json` did not exist. It is now a synthetic JSON fixture consumed by `scope3-harness validate-case <fixture>`; its unresolved scenario deliberately routes to `NEEDS_REVIEW` and cannot calculate.
- `ValidationContext.facts` contains explicit results from accounting and product-context checks that the Phase 3 extraction payload does not carry (for example, Cat1/Cat2 policy approval, acquisition-year treatment, spend normalization, and hybrid overlap). An absent fact fails closed. These context facts are not model confidence and cannot clear an ambiguity recorded on the extraction.
- Rubric `1.0.0` defines fixed binary criterion IDs and the SPEC_02 weights `0.30/0.35/0.35` for M/B/F. Coverage, variation, and distinction criteria are reported separately. Theta is an engineering routing score, never a probability claim.
- Judge implementation is deterministic and offline. It reports typed criterion status, citations, issue code, critique, and an actionable repair instruction only for correctable schema/citation/numeric-grounding findings. It does not invoke a second model or make semantic choices.
- Retry orchestration accepts only correctable findings, allows three total attempts, and stops immediately on an ambiguity. A caller supplies the mocked/local attempt function; this phase adds no live-provider retry loop.
- State transition records include case/project, actor, prior and resulting state, prior/new state hashes, input hash, rubric version, reason, rationale, and timestamp. These are immutable record objects; persistence and UI presentation remain later pipeline/HITL work.

## Verification boundaries

Validators directly check document/citation identity, required-field coverage, citation resolution, and exact raw-to-Decimal numeric fidelity. Product/accounting/factor checks are supplied as explicit context results because the current extraction model does not contain the necessary ledger, policy, or factor registry data. Missing evidence or context prevents calculation; no fixture context result is evidence of production accuracy. Real EPD/PCF benchmark calibration remains outstanding.
