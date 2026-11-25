"""Deterministic numeric parsing and source-cell grounding."""

import re
from decimal import Decimal, InvalidOperation

from ..ingestion.parsers import ParsedDocument
from ..models.extraction import EPDExtractionResult, LifecycleClaim, SourceCitation
from .profiles import ExtractionProfile


def parse_reported_decimal(
    raw: str, *, decimal_separator: str | None = None, thousands_separator: str | None = None
) -> Decimal:
    text = (
        raw.strip()
        .replace("\u2212", "-")
        .replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u2012", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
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
_EMBEDDED_NUMBER_RE = re.compile(r"[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?")
_NUMBER_WORDS: dict[str, Decimal] = {
    "one": Decimal("1"),
    "single": Decimal("1"),
    "a": Decimal("1"),
    "an": Decimal("1"),
    "uno": Decimal("1"),
    "una": Decimal("1"),
    "un": Decimal("1"),
    "une": Decimal("1"),
    "eins": Decimal("1"),
    "two": Decimal("2"),
    "three": Decimal("3"),
    "four": Decimal("4"),
    "five": Decimal("5"),
    "ten": Decimal("10"),
    "hundred": Decimal("100"),
    "thousand": Decimal("1000"),
}


def _reconcile_raw_decimal(
    raw: str,
    expected: Decimal | None,
    *,
    decimal_separator: str | None = None,
    thousands_separator: str | None = None,
) -> Decimal:
    """Parse raw numeric string; handles US/EU decimals, scientific notation, and unit/word wrappers."""
    cleaned = (
        raw.strip()
        .replace("\u2212", "-")
        .replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u2012", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
    word_val = _NUMBER_WORDS.get(cleaned.casefold())
    if word_val is not None and (expected is None or word_val == expected):
        return word_val
    candidates = [cleaned]
    lead = _LEADING_NUMBER_RE.match(cleaned)
    if lead and lead.group(1) not in candidates:
        candidates.append(lead.group(1))
    # Support word-wrapped declared quantities like "one (1)" or "per 1 kg"
    if expected is not None:
        for tok in _EMBEDDED_NUMBER_RE.findall(cleaned):
            if tok not in candidates:
                candidates.append(tok)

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


def _excerpt_has_numeric_match(
    raw: str,
    target_val: Decimal | None,
    excerpt: str,
    *,
    decimal_separator: str | None = None,
    thousands_separator: str | None = None,
) -> bool:
    if raw in excerpt or raw.replace(",", ".") in excerpt.replace(",", "."):
        return True
    if target_val is None:
        return False
    cleaned_excerpt = (
        excerpt.replace("\u2212", "-")
        .replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u2012", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
    for tok in _EMBEDDED_NUMBER_RE.findall(cleaned_excerpt):
        try:
            if (
                _reconcile_raw_decimal(
                    tok,
                    target_val,
                    decimal_separator=decimal_separator,
                    thousands_separator=thousands_separator,
                )
                == target_val
            ):
                return True
        except ValueError:
            continue
    return False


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
    parsed = _reconcile_raw_decimal(
        claim.value_raw,
        claim.value,
        decimal_separator=decimal_separator,
        thousands_separator=thousands_separator,
    )
    found = False
    for citation_id in claim.citation_ids:
        citation = citations.get(citation_id)
        if citation is None:
            raise ValueError(f"unresolved citation: {citation_id}")
        if _excerpt_has_numeric_match(
            claim.value_raw,
            parsed,
            citation.text_excerpt,
            decimal_separator=decimal_separator,
            thousands_separator=thousands_separator,
        ):
            found = True
    if not found:
        raise ValueError("raw numeric string does not occur in cited source excerpt")
    if claim.value is not None and parsed != claim.value:
        raise ValueError(
            f"parsed value does not reconcile with raw numeric string "
            f"(raw={claim.value_raw!r} -> {parsed}, value={claim.value})"
        )


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _page_joined_text(page) -> str:
    return "\n".join(
        [*(b.text for b in page.blocks), *(c.text for t in page.tables for c in t.cells)]
    )


def _tokens_present_in_text(tokens: list[str], text: str) -> bool:
    return all(
        (tok in text or tok.replace(".", ",") in text or tok.replace(",", ".") in text)
        for tok in tokens
    )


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

    num_tokens = re.findall(r"[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?", excerpt)

    def _match_page(page, *, req_element_id: str | None = None) -> tuple[int, str] | None:
        for block in page.blocks:
            if (not req_element_id or block.block_id == req_element_id) and _matches(block.text):
                return page.page_number, block.block_id
        for table in page.tables:
            for cell in table.cells:
                if (not req_element_id or cell.cell_id == req_element_id) and _matches(cell.text):
                    return page.page_number, cell.cell_id
        page_joined = _page_joined_text(page)
        fallback_id = req_element_id or (
            page.blocks[0].block_id if page.blocks else f"p{page.page_number}"
        )
        if _matches(page_joined):
            return page.page_number, fallback_id
        if num_tokens and _tokens_present_in_text(num_tokens, page_joined):
            return page.page_number, fallback_id
        return None

    # 1. Check the cited page & element first so repeated values match the exact citation.
    if preferred_page is not None:
        for page in document.pages:
            if page.page_number != preferred_page:
                continue
            hit = _match_page(page, req_element_id=preferred_element_id)
            if hit is not None:
                return hit
            if preferred_element_id is not None:
                hit = _match_page(page, req_element_id=None)
                if hit is not None:
                    return hit

    # 2. Exact/normalized match across all pages and derived tables.
    for page in document.pages:
        for block in page.blocks:
            if _matches(block.text):
                return page.page_number, block.block_id
        for table in page.tables:
            for cell in table.cells:
                if _matches(cell.text):
                    return page.page_number, cell.cell_id
        if _matches(_page_joined_text(page)):
            fallback_id = page.blocks[0].block_id if page.blocks else f"p{page.page_number}"
            return page.page_number, fallback_id
    for table in document.derived_tables:
        for cell in table.cells:
            if _matches(cell.text):
                return table.page_number, cell.cell_id

    # 3. Cross-page numeric-token match (handles printed EPD footer vs PDF 1-indexed page offsets
    #    and LLM-formatted row summaries like "GWP-fossil: 2.8606 kg CO2e").
    if num_tokens:
        for page in document.pages:
            if _tokens_present_in_text(num_tokens, _page_joined_text(page)):
                fallback_id = page.blocks[0].block_id if page.blocks else f"p{page.page_number}"
                return page.page_number, fallback_id
        for table in document.derived_tables:
            table_joined = "\n".join(c.text for c in table.cells)
            if _tokens_present_in_text(num_tokens, table_joined):
                fallback_id = table.cells[0].cell_id if table.cells else f"p{table.page_number}"
                return table.page_number, fallback_id

    # 4. Cross-page non-numeric wording match (e.g. declared unit / scope notes with minor punctuation diffs).
    if not num_tokens:
        words = [w.lower() for w in re.findall(r"[A-Za-z]{3,}", target)]
        if words:
            for page in document.pages:
                lower_page = _page_joined_text(page).lower()
                if all(w in lower_page for w in words):
                    fallback_id = page.blocks[0].block_id if page.blocks else f"p{page.page_number}"
                    return page.page_number, fallback_id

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
        citation_excerpt(
            document,
            citation.text_excerpt,
            preferred_page=citation.page_number,
            preferred_element_id=citation.element_id,
        )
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
    reconciled = _reconcile_raw_decimal(
        raw,
        parsed_value,
        decimal_separator=decimal_separator,
        thousands_separator=thousands_separator,
    )
    if not any(
        _excerpt_has_numeric_match(
            raw,
            reconciled,
            citations[cid].text_excerpt,
            decimal_separator=decimal_separator,
            thousands_separator=thousands_separator,
        )
        for cid in citation_ids
        if cid in citations
    ):
        raise ValueError("raw numeric string does not occur in cited source excerpt")
    if reconciled != parsed_value:
        raise ValueError(
            f"parsed value does not reconcile with raw numeric string "
            f"(raw={raw!r} -> {reconciled}, value={parsed_value})"
        )
