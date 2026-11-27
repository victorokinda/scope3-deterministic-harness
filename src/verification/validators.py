"""Deterministic hard gates for evidence-grounded extraction claims."""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from ..extraction.grounding import _reconcile_raw_decimal
from ..models.verification import ValidationCheck, ValidationReport

SoftGrade = Literal["pass", "partial", "fail"]

HARD_AMBIGUITY_CODES = frozenset(
    {
        "AMBIGUOUS_VARIANT",
        "AMBIGUOUS_SCENARIO",
        "BOUNDARY_UNCLEAR",
        "INDICATOR_UNCLEAR",
        "UNIT_UNPARSEABLE",
        "NUMBER_FORMAT_AMBIGUOUS",
        "TABLE_CELL_LINK_UNCERTAIN",
        "CONFLICTING_VALUES",
        "LOW_CONFIDENCE",
    }
)


@dataclass(frozen=True)
class ValidationContext:
    """Facts that require project/accounting context beyond the extraction payload."""

    facts: dict[str, bool] = field(default_factory=dict)
    soft_grades: dict[str, SoftGrade] = field(default_factory=dict)
    soft_gates: frozenset[str] = frozenset()
    gate_messages: dict[str, str] = field(default_factory=dict)
    has_unique_grounded_claim: bool = False
    required_fields: tuple[str, ...] = ()
    expected_document_sha256: str | None = None


_CONTEXT_GATES = (
    "declared_unit",
    "product_variant",
    "method_indicator_boundary",
    "lifecycle_completeness",
    "scenario_selection",
    "factor_data_quality",
    "hybrid_component_overlap",
    "category_policy",
    "acquisition_year",
    "spend_normalization",
    "dimensional_plausibility",
    "lineage_resolution",
    "table_cell_linkage",
    "distinction",
)


def _has_citations(record: dict[str, Any]) -> bool:
    return bool(record.get("citation_ids"))


def validate_extraction(
    extraction: dict[str, Any], context: ValidationContext | None = None
) -> ValidationReport:
    """Validate content and explicit context facts; unspecified gates fail closed."""
    context = context or ValidationContext()
    checks: list[ValidationCheck] = []
    cited = {item.get("citation_id") for item in extraction.get("citations", [])}
    citation_records = extraction.get("citations", [])
    document_id = extraction.get("document_id")
    digest = extraction.get("document_sha256")
    integrity = bool(
        document_id and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)
    )
    integrity = integrity and all(
        item.get("document_id") == document_id and item.get("document_sha256") == digest
        for item in citation_records
    )
    if context.expected_document_sha256 is not None:
        integrity = integrity and digest == context.expected_document_sha256
    checks.append(
        ValidationCheck(
            check_id="source_integrity",
            passed=bool(integrity),
            message="Document identity and citation hashes agree.",
        )
    )

    required = tuple(context.required_fields or extraction.get("required_fields", ()))
    missing = [name for name in required if not extraction.get(name)]
    checks.append(
        ValidationCheck(
            check_id="required_fields",
            passed=not missing,
            message="Missing required fields: " + ", ".join(missing),
        )
    )

    citation_ids = [item.get("citation_id") for item in citation_records]
    citation_ok = (
        bool(citation_records) and all(citation_ids) and len(set(citation_ids)) == len(citation_ids)
    )
    for group in (
        "lifecycle_values",
        "declared_units",
        "conversion_properties",
        "product_variants",
    ):
        for claim in extraction.get(group, ()):
            refs = claim.get("citation_ids", ())
            if (claim.get("value") is not None or group == "product_variants") and not refs:
                citation_ok = False
            if any(ref not in cited for ref in refs):
                citation_ok = False
    checks.append(
        ValidationCheck(
            check_id="citations",
            passed=citation_ok,
            message="Every accepted claim has resolving source citations.",
        )
    )

    values = extraction.get("lifecycle_values", ())
    numeric_ok = True
    for item in values:
        raw, value = item.get("value_raw"), item.get("value")
        if value is not None:
            try:
                parsed_value = Decimal(str(value))
                raw_value = _reconcile_raw_decimal(str(raw), parsed_value)
                numeric_ok = (
                    numeric_ok
                    and raw_value.is_finite()
                    and parsed_value.is_finite()
                    and raw_value == parsed_value
                )
            except (InvalidOperation, TypeError, ValueError):
                numeric_ok = False
    checks.append(
        ValidationCheck(
            check_id="numeric_fidelity",
            passed=numeric_ok,
            message="Numeric values reconcile exactly with raw strings.",
        )
    )

    # Explicit ambiguity signals are never erased by a passing score.
    # Under evidence-anchored severity gating, low-severity LLM uncertainty notes on a
    # uniquely resolved, citation-grounded claim are downgraded to soft theta penalties
    # rather than hard abstentions (deterministic multi-variant / missing-data checks remain hard).
    ambiguities = tuple(sorted(set(extraction.get("ambiguities", ()))))
    for item in extraction.get("uncertainties", ()):
        code = str(item.get("code") or "").strip().upper()
        if code and code in HARD_AMBIGUITY_CODES:
            severity = str(item.get("severity") or "high").strip().casefold()
            if severity == "low" and context.has_unique_grounded_claim:
                continue
            ambiguities = tuple(sorted(set((*ambiguities, code))))

    extra_gates = ("claim_support",) if ("claim_support" in context.facts or "claim_support" in context.soft_grades) else ()
    for gate in (*_CONTEXT_GATES, *extra_gates):
        soft_grade = context.soft_grades.get(gate)
        if soft_grade is not None:
            passed = soft_grade != "fail"
        else:
            passed = context.facts.get(gate, False)
        default_msg = (
            "Context validation fact passed with partial evidence strength."
            if soft_grade == "partial"
            else (
                "Context validation fact is satisfied."
                if passed
                else "Context validation fact is missing or failed."
            )
        )
        checks.append(
            ValidationCheck(
                check_id=gate,
                passed=passed,
                hard_gate=gate not in context.soft_gates,
                message=context.gate_messages.get(gate, default_msg),
            )
        )
    return ValidationReport(checks=tuple(checks), ambiguities=ambiguities)
