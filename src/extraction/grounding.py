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


_NON_NUMERIC_DECLARATIONS = frozenset({"MND", "INA", "MNR", "ND", "N/A", "NA", "-", "—", "NONE"})
_LEADING_NUMBER_RE = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)")


def _reconcile_raw_decimal(
    raw: str,
    expected: Decimal | None,
    *,
    decimal_separator: str | None = None,
    thousands_separator: str | None = None,
) -> Decimal:
    """Parse raw numeric string; handles US/EU decimals, scientific notation, and trailing unit text."""
    candidates = [raw.strip()]
    lead = _LEADING_NUMBER_RE.match(raw)
    if lead and lead.group(1) not in candidates:
        candidates.append(lead.group(1))

    parsed: Decimal | None = None
    for cand in candidates:
        try:
            attempt = parse_reported_decimal(
                cand,
                decimal_separator=decimal_separator,
                thousands_separator=thousands_separator,
            )
            if expected is None or attempt == expected:
                return attempt
            if parsed is None:
                parsed = attempt
        except ValueError:
            pass

        for dec_sep, thou_sep in ((",", "."), (".", ",")):
            try:
                alt = parse_reported_decimal(
                    cand, decimal_separator=dec_sep, thousands_separator=thou_sep
                )
                if expected is not None and alt == expected:
                    return alt
                if parsed is None:
                    parsed = alt
            except ValueError:
                continue

    if parsed is not None:
        return parsed
    raise ValueError(f"unparseable numeric notation: {raw!r}")


def verify_numeric_evidence(
    claim: LifecycleClaim,
    citations: dict[str, SourceCitation],
    *,
    decimal_separator: str | None = None,
    thousands_separator: str | None = None,
) -> None:
    if not claim.citation_ids:
        raise ValueError("numeric claim has no citation")
    # Preserve explicit non-numeric EPD declarations (MND, INA, MNR) without zero-coercion
    if claim.value is None and claim.value_raw.strip().upper() in _NON_NUMERIC_DECLARATIONS:
        return
    found = False
    for citation_id in claim.citation_ids:
        citation = citations.get(citation_id)
        if citation is None:
            raise ValueError(f"unresolved citation: {citation_id}")
        if claim.value_raw in citation.text_excerpt or (
            claim.value_raw.replace(",", ".") in citation.text_excerpt.replace(",", ".")
        ):
            found = True
    if not found:
        raise ValueError("raw numeric string does not occur in cited source excerpt")
    parsed = _reconcile_raw_decimal(
        claim.value_raw,
        claim.value,
        decimal_separator=decimal_separator,
        thousands_separator=thousands_separator,
    )
    if claim.value is not None and parsed != claim.value:
        raise ValueError(
            f"parsed value does not reconcile with raw numeric string "
            f"(raw={claim.value_raw!r} -> {parsed}, value={claim.value})"
        )


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def citation_excerpt(
    document: ParsedDocument,
    excerpt: str,
    *,
    preferred_page: int | None = None,
    preferred_element_id: str | None = None,
) -> tuple[int, str]:
    target = _norm_ws(excerpt)
    if not target:
        raise ValueError("citation excerpt is not present in parsed source")

    def _matches(candidate: str) -> bool:
        return excerpt in candidate or target in _norm_ws(candidate)

    # Check the cited page & element first so repeated values (e.g. '1.75') match the exact citation
    if preferred_page is not None:
        for page in document.pages:
            if page.page_number != preferred_page:
                continue
            for block in page.blocks:
                if (
                    not preferred_element_id or block.block_id == preferred_element_id
                ) and _matches(block.text):
                    return page.page_number, block.block_id
            for table in page.tables:
                for cell in table.cells:
                    if (
                        not preferred_element_id or cell.cell_id == preferred_element_id
                    ) and _matches(cell.text):
                        return page.page_number, cell.cell_id
            # Also allow excerpt spanning adjacent blocks/cells on the exact cited page
            page_joined = "\n".join(
                [*(b.text for b in page.blocks), *(c.text for t in page.tables for c in t.cells)]
            )
            if _matches(page_joined):
                fallback_id = preferred_element_id or (
                    page.blocks[0].block_id if page.blocks else f"p{page.page_number}"
                )
                return page.page_number, fallback_id
            # If the LLM formatted a table row summary (e.g. "GWP-total: 0.758 kg CO2e"),
            # verify that every numeric token in the excerpt appears verbatim on this cited page.
            num_tokens = re.findall(r"[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?", excerpt)
            if num_tokens and all(
                (tok in page_joined or tok.replace(".", ",") in page_joined) for tok in num_tokens
            ):
                fallback_id = preferred_element_id or (
                    page.blocks[0].block_id if page.blocks else f"p{page.page_number}"
                )
                return page.page_number, fallback_id

    for page in document.pages:
        for block in page.blocks:
            if _matches(block.text):
                return page.page_number, block.block_id
        for table in page.tables:
            for cell in table.cells:
                if _matches(cell.text):
                    return page.page_number, cell.cell_id
    for table in document.derived_tables:
        for cell in table.cells:
            if _matches(cell.text):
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
        page_no, element_id = citation_excerpt(
            document,
            citation.text_excerpt,
            preferred_page=citation.page_number,
            preferred_element_id=citation.element_id,
        )
        if citation.page_number is not None and citation.page_number != page_no:
            raise ValueError("citation points to a different source page or element")
        if (
            citation.element_id is not None
            and citation.page_number == page_no
            and element_id != citation.element_id
            and not any(b.block_id == citation.element_id for p in document.pages for b in p.blocks)
            and not any(
                c.cell_id == citation.element_id
                for p in document.pages
                for t in p.tables
                for c in t.cells
            )
        ):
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
    if not any(
        raw in citations[cid].text_excerpt
        or raw.replace(",", ".") in citations[cid].text_excerpt.replace(",", ".")
        for cid in citation_ids
        if cid in citations
    ):
        raise ValueError("raw numeric string does not occur in cited source excerpt")
    reconciled = _reconcile_raw_decimal(
        raw,
        parsed_value,
        decimal_separator=decimal_separator,
        thousands_separator=thousands_separator,
    )
    if reconciled != parsed_value:
        raise ValueError(
            f"parsed value does not reconcile with raw numeric string "
            f"(raw={raw!r} -> {reconciled}, value={parsed_value})"
        )
