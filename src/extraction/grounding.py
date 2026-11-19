"""Deterministic numeric parsing and source-cell grounding."""

import re
from decimal import Decimal, InvalidOperation

from ..ingestion.parsers import ParsedDocument
from ..models.extraction import EPDExtractionResult, LifecycleClaim, SourceCitation
from .profiles import ExtractionProfile


def parse_reported_decimal(
    raw: str, *, decimal_separator: str | None = None, thousands_separator: str | None = None
) -> Decimal:
    text = raw.strip().replace("−", "-").replace("–", "-")
    if not text:
        raise ValueError("empty numeric notation")
    if decimal_separator is None:
        if "," in text and "." in text:
            raise ValueError("ambiguous decimal and thousands separators")
        if text.count(",") > 1 or text.count(".") > 1:
            raise ValueError("ambiguous numeric notation")
        if re.fullmatch(r"[+-]?\d{1,3}[.,]\d{3}", text):
            raise ValueError("ambiguous decimal versus grouped-thousands notation")
        decimal_separator = "," if "," in text else "."
    if decimal_separator not in {".", ","} or thousands_separator not in {None, ".", ","}:
        raise ValueError("unsupported locale separators")
    if thousands_separator and thousands_separator != decimal_separator:
        text = text.replace(thousands_separator, "")
    if decimal_separator == ",":
        text = text.replace(",", ".")
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", text):
        raise ValueError(f"unparseable numeric notation: {raw!r}")
    try:
        result = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"unparseable numeric notation: {raw!r}") from exc
    if not result.is_finite():
        raise ValueError("numeric notation must be finite")
    return result


def verify_numeric_evidence(
    claim: LifecycleClaim,
    citations: dict[str, SourceCitation],
    *,
    decimal_separator: str | None = None,
    thousands_separator: str | None = None,
) -> None:
    if not claim.citation_ids:
        raise ValueError("numeric claim has no citation")
    found = False
    for citation_id in claim.citation_ids:
        citation = citations.get(citation_id)
        if citation is None:
            raise ValueError(f"unresolved citation: {citation_id}")
        if claim.value_raw in citation.text_excerpt:
            found = True
    if not found:
        raise ValueError("raw numeric string does not occur in cited source excerpt")
    parsed = parse_reported_decimal(
        claim.value_raw,
        decimal_separator=decimal_separator,
        thousands_separator=thousands_separator,
    )
    if claim.value is not None and parsed != claim.value:
        raise ValueError("parsed value does not reconcile with raw numeric string")


def citation_excerpt(document: ParsedDocument, excerpt: str) -> tuple[int, str]:
    for page in document.pages:
        for block in page.blocks:
            if excerpt and excerpt in block.text:
                return page.page_number, block.block_id
        for table in page.tables:
            for cell in table.cells:
                if excerpt and excerpt in cell.text:
                    return page.page_number, cell.cell_id
    for table in document.derived_tables:
        for cell in table.cells:
            if excerpt and excerpt in cell.text:
                return table.page_number, cell.cell_id
    raise ValueError("citation excerpt is not present in parsed source")


def validate_grounding(
    document: ParsedDocument,
    result: EPDExtractionResult,
    profile: ExtractionProfile,
) -> None:
    if (
        result.document_id != document.document_id
        or result.document_sha256 != document.document_sha256
    ):
        raise ValueError("extraction document identity does not match parsed source")
    citations = {item.citation_id: item for item in result.citations}
    for citation in result.citations:
        page_no, element_id = citation_excerpt(document, citation.text_excerpt)
        if citation.page_number != page_no or citation.element_id != element_id:
            raise ValueError("citation points to a different source page or element")
    for lifecycle_claim in result.lifecycle_values:
        verify_numeric_evidence(
            lifecycle_claim,
            citations,
            decimal_separator=profile.decimal_separator,
            thousands_separator=profile.thousands_separator,
        )
    for property_claim in result.conversion_properties:
        if property_claim.value is not None:
            _verify_raw_number(
                property_claim.value_raw,
                property_claim.value,
                property_claim.citation_ids,
                citations,
                decimal_separator=profile.decimal_separator,
                thousands_separator=profile.thousands_separator,
            )
    for unit_claim in result.declared_units:
        if unit_claim.quantity is not None and unit_claim.quantity_raw is not None:
            _verify_raw_number(
                unit_claim.quantity_raw,
                unit_claim.quantity,
                unit_claim.citation_ids,
                citations,
                decimal_separator=profile.decimal_separator,
                thousands_separator=profile.thousands_separator,
            )


def _verify_raw_number(
    raw: str,
    parsed_value: Decimal,
    citation_ids: tuple[str, ...],
    citations: dict[str, SourceCitation],
    *,
    decimal_separator: str | None,
    thousands_separator: str | None,
) -> None:
    if not citation_ids:
        raise ValueError("numeric claim has no citation")
    if not any(raw in citations[cid].text_excerpt for cid in citation_ids if cid in citations):
        raise ValueError("raw numeric string does not occur in cited source excerpt")
    if (
        parse_reported_decimal(
            raw,
            decimal_separator=decimal_separator,
            thousands_separator=thousands_separator,
        )
        != parsed_value
    ):
        raise ValueError("parsed value does not reconcile with raw numeric string")
