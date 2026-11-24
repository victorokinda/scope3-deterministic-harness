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
    # Verify decimal-equivalence grounding ("1.50E+00" vs "1.5" in excerpt) still rejects wrong values
    cit_eq = SourceCitation(
        citation_id="c_eq",
        document_id="d1",
        document_sha256="a" * 64,
        source_artifact_id="parse-1",
        page_number=1,
        element_id="b1",
        text_excerpt="GWP-fossil Upstream: 1.5 kg CO2e",
    )
    claim_eq = LifecycleClaim(
        value_id="v_eq",
        indicator_raw="GWP-fossil",
        indicator_canonical="GWP-fossil",
        module_raw="Upstream",
        module_canonical="A1",
        value_raw="1.50E+00",
        value=Decimal("1.5"),
        unit_raw="kg CO2e/kg",
        unit_canonical="kg_CO2e/kg",
        product_variant_id="variant-1",
        scenario_id="scenario-1",
        citation_ids=("c_eq",),
    )
    verify_numeric_evidence(claim_eq, {"c_eq": cit_eq})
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
    assert _reconcile_raw_decimal("One", Decimal("1")) == Decimal("1")
    assert _reconcile_raw_decimal("one", Decimal("1")) == Decimal("1")
    assert _reconcile_raw_decimal("3.83E\u201002", Decimal("0.0383")) == Decimal("0.0383")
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


def test_context_compression_markdown_tables_and_vision_trigger() -> None:
    from src.extraction.parsers import _compact_document_for_llm, _compact_skill_for_llm
    from src.extraction.skills import select_skill_by_id
    from src.ingestion.pipeline import needs_vision_table_fallback

    # 1. Text EPD with 9 pages: narrative pages dropped, table rendered as Markdown, no VLM trigger
    pages = [
        ParsedPage(
            1,
            "100",
            "100",
            0,
            (LayoutBlock("p1-b1", "text", "Cover: Product X EPD", 1),),
        ),
        ParsedPage(
            2,
            "100",
            "100",
            0,
            (LayoutBlock("p2-b1", "text", "Declared unit: 1 kg of Product X", 2),),
        ),
    ]
    for pno in range(3, 9):
        pages.append(
            ParsedPage(
                pno,
                "100",
                "100",
                0,
                (
                    LayoutBlock(
                        f"p{pno}-b1",
                        "text",
                        f"Boilerplate methodology page {pno} mentioning CO2 and upstream processes.",
                        pno,
                    ),
                ),
            )
        )
    pages.append(
        ParsedPage(
            9,
            "100",
            "100",
            0,
            (LayoutBlock("p9-b1", "text", "Environmental Impact Table\nGWP-fossil\n1.25", 9),),
            (
                LayoutTable(
                    "p9-t1",
                    9,
                    (
                        TableCell("c00", "Indicator", 0, 0),
                        TableCell("c01", "Upstream", 0, 1),
                        TableCell("c02", "Core", 0, 2),
                        TableCell("c10", "GWP-fossil", 1, 0),
                        TableCell("c11", "1.25", 1, 1),
                        TableCell("c12", "0.35", 1, 2),
                        TableCell("c20", "GWP-total", 2, 0),
                        TableCell("c21", "1.30", 2, 1),
                        TableCell("c22", "0.36", 2, 2),
                    ),
                ),
            ),
        )
    )
    doc = ParsedDocument(
        document_id="d-long",
        document_sha256="d" * 64,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=tuple(pages),
    )
    assert needs_vision_table_fallback(doc) is False
    compact = _compact_document_for_llm(doc)
    kept_pages = [p["page"] for p in compact["pages"]]
    assert 1 in kept_pages and 2 in kept_pages and 9 in kept_pages
    assert len(kept_pages) <= 5  # Narrative-only pages pruned
    p9 = next(p for p in compact["pages"] if p["page"] == 9)
    assert "| GWP-fossil | 1.25 | 0.35 |" in p9["tables"][0]["md"]
    assert "GWP-fossil" not in p9["text"]  # Deduplicated against Markdown table

    # 2. Runtime skill projection strips governance metadata
    skill_proj = _compact_skill_for_llm(select_skill_by_id("chemical"))
    assert "sha256" not in skill_proj and "judge_rubric" not in skill_proj
    assert "indicator_rules" in skill_proj

    # 3. Image-only EPD (no numeric GWP text) triggers Option E VLM fallback
    img_only = ParsedDocument(
        document_id="d-img",
        document_sha256="e" * 64,
        parser_name="test",
        parser_version="1",
        configuration={},
        pages=(
            ParsedPage(
                1,
                "100",
                "100",
                0,
                (LayoutBlock("p1-b1", "text", "Potenziali impatti ambientali (see image)", 1),),
            ),
        ),
    )
    assert needs_vision_table_fallback(img_only) is True
