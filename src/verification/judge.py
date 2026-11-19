"""Structured deterministic judge result assembled from validators and rubric."""

from typing import Any

from ..models.verification import JudgeResult
from .rubric import DEFAULT_RUBRIC, Rubric, score_rubric
from .validators import ValidationContext, validate_extraction


def judge_extraction(
    extraction: dict[str, Any],
    *,
    context: ValidationContext | None = None,
    rubric: Rubric = DEFAULT_RUBRIC,
) -> JudgeResult:
    validation = validate_extraction(extraction, context)
    by_check = {check.check_id: check for check in validation.checks}
    map_check = {
        "M_SOURCE_IDENTITY": "source_integrity",
        "M_REQUIRED_METADATA": "required_fields",
        "M_CITATION_RESOLUTION": "citations",
        "B_CLAIM_SUPPORT": "citations",
        "B_BOUNDARY_UNIT": "method_indicator_boundary",
        "B_VARIANT_SCENARIO": "product_variant",
        "F_NUMERIC": "numeric_fidelity",
        "F_COVERAGE": "lifecycle_completeness",
        "F_VARIATION": "table_cell_linkage",
        "F_DISTINCTION": "distinction",
    }
    outcomes: dict[str, bool | None] = {}
    for criterion in rubric.criteria:
        gate_id = map_check.get(criterion.criterion_id)
        gate = by_check.get(gate_id or "")
        outcomes[criterion.criterion_id] = gate.passed if gate else None
    score = score_rubric(outcomes, rubric)
    citations = tuple(
        sorted(
            {
                citation
                for claim in extraction.get("lifecycle_values", [])
                if isinstance(claim, dict)
                for citation in claim.get("citation_ids", [])
            }
        )
    )
    criteria = tuple(
        item.model_copy(
            update={
                "citation_ids": citations,
                "issue_code": (
                    None
                    if item.status == "pass"
                    else (map_check.get(item.criterion_id) or "EVIDENCE_UNCERTAIN")
                ),
                "critique": (
                    "Criterion passed its deterministic evidence check."
                    if item.status == "pass"
                    else (
                        by_check[map_check[item.criterion_id]].message
                        if map_check.get(item.criterion_id) in by_check
                        else "Required criterion evidence is unavailable."
                    )
                ),
                "repair_instruction": (
                    "Correct the cited source linkage or raw-to-parsed value reconciliation."
                    if item.status == "fail"
                    and map_check.get(item.criterion_id)
                    in {"required_fields", "citations", "numeric_fidelity"}
                    else None
                ),
            }
        )
        for item in score.criteria
    )
    hard_failed = any(check.hard_gate and not check.passed for check in validation.checks)
    repairable_codes = {"required_fields", "citations", "numeric_fidelity"}
    retryable = not validation.ambiguities and any(
        check.check_id in repairable_codes and not check.passed for check in validation.checks
    )
    abstentions = validation.ambiguities
    if hard_failed and not abstentions:
        abstentions = ("HARD_VALIDATION_FAILURE",)
    return JudgeResult(
        judge_version="1.0.0",
        rubric=score,
        validation=validation,
        criteria=criteria,
        retryable=retryable,
        abstention_codes=abstentions,
    )
