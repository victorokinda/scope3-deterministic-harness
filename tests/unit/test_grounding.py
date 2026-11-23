from decimal import Decimal

import pytest
from src.extraction.grounding import parse_reported_decimal, verify_numeric_evidence
from src.ingestion.parsers import LayoutBlock, LayoutTable, ParsedDocument, ParsedPage, TableCell
from src.models.extraction import LifecycleClaim, SourceCitation


def sample_document() -> ParsedDocument:
    return ParsedDocument(
        document_id="d1",
        document_sha256="b" * 64,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(
                1, "100", "100", 0, (LayoutBlock("b1", "text", "GWP-total 1.25 kg CO2e/m2", 1),)
            ),
        ),
    )


def test_locale_and_scientific_numeric_parsing() -> None:
    assert parse_reported_decimal("1.42E+02") == Decimal("1.42E+02")
    assert parse_reported_decimal(
        "1.234,56", decimal_separator=",", thousands_separator="."
    ) == Decimal("1234.56")
    with pytest.raises(ValueError, match="ambiguous"):
        parse_reported_decimal("1,234")


def test_numeric_claim_must_match_its_cited_excerpt() -> None:
    citation = SourceCitation(
        citation_id="c1",
        document_id="d1",
        document_sha256="a" * 64,
        source_artifact_id="parse-1",
        page_number=1,
        element_id="b1",
        text_excerpt="GWP-total 1.42E+02 kg CO2e",
    )
    claim = LifecycleClaim(
        value_id="v1",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        module_raw="A1-A3",
        module_canonical="A1-A3",
        value_raw="1.42E+02",
        value=Decimal("142"),
        unit_raw="kg CO2e/m2",
        unit_canonical="kg_CO2e/m^2",
        product_variant_id="variant-1",
        scenario_id="scenario-1",
        citation_ids=("c1",),
    )
    verify_numeric_evidence(claim, {"c1": citation})
    wrong = claim.model_copy(update={"value_raw": "1.43E+02", "value": Decimal("143")})
    with pytest.raises(ValueError, match="does not occur"):
        verify_numeric_evidence(wrong, {"c1": citation})


def test_text_citation_is_linked_to_document_source() -> None:
    from src.extraction.grounding import citation_excerpt

    document = sample_document().__class__(
        document_id="d1",
        document_sha256="b" * 64,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(
                1, "100", "100", 0, (LayoutBlock("b1", "text", "Reported PCF: 12 kg CO2e", 1),)
            ),
        ),
    )
    assert citation_excerpt(document, "12 kg CO2e") == (1, "b1")


def test_numeric_claim_citing_wrong_table_cell_is_rejected() -> None:
    from src.extraction.grounding import validate_grounding
    from src.extraction.profiles import ExtractionProfile
    from src.models.enums import DocumentCategory
    from src.models.extraction import EPDExtractionResult

    document = ParsedDocument(
        document_id="d1",
        document_sha256="b" * 64,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(
                1,
                "100",
                "100",
                0,
                (),
                (
                    LayoutTable(
                        "t1",
                        1,
                        (TableCell("cell-1", "1.25", 1, 0), TableCell("cell-2", "2.50", 1, 1)),
                    ),
                ),
            ),
        ),
    )
    citation = SourceCitation(
        citation_id="c1",
        document_id="d1",
        document_sha256="b" * 64,
        source_artifact_id="parse-1",
        page_number=1,
        element_id="cell-2",
        text_excerpt="2.50",
    )
    claim = LifecycleClaim(
        value_id="v1",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        module_raw="A1-A3",
        module_canonical="A1-A3",
        value_raw="1.25",
        value=Decimal("1.25"),
        unit_raw="kg CO2e",
        unit_canonical="kg_CO2e",
        product_variant_id="v1",
        scenario_id="s1",
        citation_ids=("c1",),
    )
    result = EPDExtractionResult(
        extraction_id="x",
        document_id="d1",
        document_sha256="b" * 64,
        category=DocumentCategory.CONSTRUCTION_EPD,
        decision_purpose="test",
        extraction_profile_id="p",
        extraction_profile_version="1",
        skill_id="s",
        skill_version="1",
        skill_sha256="a" * 64,
        schema_version="1.0.0",
        model_provider="mock",
        model_id="m",
        model_version_or_digest="1",
        inference_parameters={},
        generated_at="2026-01-01T00:00:00Z",
        lifecycle_values=(claim,),
        citations=(citation,),
        validation_status="needs_review",
        attempt_number=1,
    )
    profile = ExtractionProfile(
        profile_id="p",
        version="1",
        purpose="grounding test",
        requested_fields=("lifecycle_values",),
    )
    with pytest.raises(ValueError, match="does not occur in cited source excerpt"):
        validate_grounding(document, result, profile)


def test_word_wrapped_declared_unit_and_cross_page_citation_grounding() -> None:
    from src.extraction.grounding import _reconcile_raw_decimal, citation_excerpt

    assert _reconcile_raw_decimal("one (1)", Decimal("1")) == Decimal("1")
    doc = ParsedDocument(
        document_id="d2",
        document_sha256="b" * 64,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(1, "100", "100", 0, (LayoutBlock("p1-b1", "text", "Cover page", 1),)),
            ParsedPage(
                2, "100", "100", 0, (LayoutBlock("p2-b1", "text", "GWP-fossil 2,8606 kg CO2e", 2),)
            ),
        ),
    )
    # Printed page footer mismatch (preferred_page=1, actual PDF page=2) still grounds verbatim number
    page_no, _ = citation_excerpt(doc, "GWP-fossil: 2.8606 kg CO2e", preferred_page=1)
    assert page_no == 2
