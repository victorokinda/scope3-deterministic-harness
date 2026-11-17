# Phase 4 Coding Agent Prompt — Judge, Repair, and Triage

```markdown
# Phase 4: Hierarchical Multi-Criteria Judge, Repair & Confidence Triage

## @Context / Contract References
Read `specs/SPEC_00_Vision_Goals_and_Architecture.md`, `SPEC_02_KIE_and_Climate_Reasoning.md`, `SPEC_04_HITL_User_Interface_and_Audit_Lineage.md`, `SPEC_05_Evaluation_Ablation_and_Testing.md`, and `RESEARCH_REQUIREMENTS_TRACEABILITY.md`. Inspect Phase 0 exception/status models, Phase 3 extraction outputs and skill rubric, and current CLI.

## Task & Implementation Instructions
Implement `src/verification/validators.py`, `rubric.py`, `judge.py`, and `retry.py`, plus `src/triage/router.py` for confidence routing and state transitions.

1. Implement deterministic validators for schema/required fields/citations/source integrity, declared units, product variant, numeric fidelity, method/indicator/boundary grounding, lifecycle completeness, scenario selection, factor data quality, hybrid component overlap, Cat1/Cat2 policy decision, acquisition-year treatment, spend inflation/FX normalization, dimensional plausibility, and lineage resolution.
2. Implement structured criteria for source integrity/metadata (M), claim support/boundary/unit grounding (B), and variable fidelity (F). Rubric score is `theta = 0.30*M + 0.35*B + 0.35*F`; each component is the mean of versioned binary checks. Include coverage, variation, and distinction checks and report them separately. Save rubric version and every criterion result.
3. Gate `theta >= 0.90` only when all hard validators pass and there is no unresolved ambiguity. A score below threshold, missing evidence, incompatible dimension, unclear boundary, ambiguous scenario/variant, or bad table cell routes to HITL. Do not call theta a calibrated probability unless a separate held-out calibration study demonstrates it.
4. Implement structured judge output with criterion IDs, pass/fail/uncertain, citations, issue code, critique, and repair instruction. Bound total extraction/judge attempts to three (initial plus at most two repairs). Repair only correctable schema/grounding errors; never prompt the model to guess an irreducible ambiguity.
5. Implement triage outcome mapping to `AUTO_PASSED`, `NEEDS_REVIEW`, `BLOCKED`, `IN_REVIEW`, `REVIEWED_APPROVED`, `REVIEWED_ABSTAINED`, and `CALCULATED`. Every transition/event links to case, prior state hash, input, rubric, reviewer or model, and reason.
6. Add `scope3-harness validate-case <fixture>` that reports each criterion, theta inputs, retries, final state, and whether calculation is allowed. Keep all tests offline/mocked.

## Strict Guardrails & Anti-Patterns
- Never let the judge perform arithmetic/unit conversion or override the deterministic calculator.
- Never swallow validation/judge errors, treat missing as zero, auto-pass ambiguous cases, or invent a rationale.
- Never retry more than three total attempts or use retries to force a confident selection.
- Never use confidence as a probability claim without benchmark calibration.
- Never stub verification or state transitions with `pass`, `TODO`, or always-green results.

## Test-First / Verification Loop
Test each hard gate, score reproducibility, threshold edge, conflicting criteria, retry count, irreducible ambiguity, state transition, and event linkage. Run `pytest tests/unit/test_validators.py tests/unit/test_rubric.py tests/unit/test_retry.py tests/unit/test_triage.py tests/integration/test_verification_flow.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness validate-case tests/fixtures/synthetic/ambiguous_epd.json`. Confirm 0.89 refers, 0.90 passes only with all hard gates, and one hard failure always refers/blocks. Fix and rerun all gates.

## Phase Completion Summary
Report rubric/version and score breakdown, hard-gate coverage, attempt-limit result, triage command output, and exact tests/type/lint results. Note that scoring is an engineering gate pending calibration.
```
