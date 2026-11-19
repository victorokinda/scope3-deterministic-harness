from decimal import Decimal

import pytest
from pydantic import ValidationError
from src.extraction.client import MockExtractionClient, extract
from src.extraction.profiles import ExtractionProfile
from src.extraction.skills import select_skill
from src.ingestion.parsers import LayoutBlock, ParsedDocument, ParsedPage
from src.models.config import ModelConfig
from src.models.enums import DocumentCategory
from src.models.extraction import EPDExtractionResult, LifecycleClaim, SourceCitation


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


def test_mocked_extraction_is_offline_and_captures_provider_metadata() -> None:
    doc = sample_document()
    citation = SourceCitation(
        citation_id="c1",
        document_id=doc.document_id,
        document_sha256=doc.document_sha256,
        source_artifact_id="parse-1",
        page_number=1,
        element_id="b1",
        text_excerpt="GWP-total 1.25 kg CO2e/m2",
    )
    claim = LifecycleClaim(
        value_id="v1",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        module_raw="A1-A3",
        module_canonical="A1-A3",
        value_raw="1.25",
        value=Decimal("1.25"),
        unit_raw="kg CO2e/m2",
        unit_canonical="kg_CO2e/m^2",
        product_variant_id="variant-1",
        scenario_id="scenario-1",
        citation_ids=("c1",),
    )
    profile = ExtractionProfile(
        profile_id="test",
        version="1",
        purpose="test decision",
        requested_fields=("lifecycle_values",),
    )
    skill = select_skill(DocumentCategory.CONSTRUCTION_EPD)
    config = ModelConfig(
        provider="mock", model_id="fixture-model", model_version="1", temperature=Decimal("0")
    )
    result = extract(
        doc,
        profile,
        skill,
        config,
        client=MockExtractionClient({"lifecycle_values": [claim], "citations": [citation]}),
    )
    assert result.model_provider == "mock"
    assert result.model_version_or_digest == "1"
    assert result.lifecycle_values[0].value == Decimal("1.25")


def test_claim_with_missing_citation_is_rejected() -> None:
    claim = LifecycleClaim(
        value_id="v1",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        module_raw="A1-A3",
        module_canonical="A1-A3",
        value_raw="1.25",
        value=Decimal("1.25"),
        unit_raw="kg CO2e/m2",
        unit_canonical="kg_CO2e/m^2",
        product_variant_id="variant-1",
        scenario_id="scenario-1",
        citation_ids=("missing",),
    )
    with pytest.raises(ValidationError):
        EPDExtractionResult(
            extraction_id="x",
            document_id="d",
            document_sha256="a" * 64,
            category=DocumentCategory.CONSTRUCTION_EPD,
            decision_purpose="p",
            extraction_profile_id="p",
            extraction_profile_version="1",
            skill_id="s",
            skill_version="1",
            skill_sha256="b" * 64,
            schema_version="1.0.0",
            model_provider="mock",
            model_id="m",
            model_version_or_digest="1",
            inference_parameters={},
            generated_at="2026-01-01T00:00:00Z",
            lifecycle_values=(claim,),
            citations=(),
            confidence_components={},
            composite_confidence=0,
            validation_status="needs_review",
            attempt_number=1,
        )


def test_profile_prevents_unrequested_claim_fields_from_escaping() -> None:
    from src.extraction.parsers import select_requested_fields

    profile = ExtractionProfile(
        profile_id="p",
        version="1",
        purpose="one claim",
        requested_fields=("lifecycle_values",),
    )
    selected = select_requested_fields(
        {"lifecycle_values": [], "manufacturer": "Acme", "citations": [], "uncertainties": []},
        profile,
    )
    assert "manufacturer" not in selected
    assert "lifecycle_values" in selected


def test_unknown_document_category_cannot_use_category_skill() -> None:
    from src.extraction.skills import select_skill

    with pytest.raises(ValueError, match="no skill"):
        select_skill(DocumentCategory.UNKNOWN)


def test_provider_response_schema_rejects_uncontracted_fields() -> None:
    from src.extraction.parsers import ExtractionPayload

    with pytest.raises(ValidationError):
        ExtractionPayload.model_validate({"uncontracted_claim": "invented"})
