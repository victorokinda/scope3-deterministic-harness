"""Unit tests for the audited DecisionRouter guardrails and decision model role."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from src.calculator.eeio import load_eeio_table
from src.config import DEFAULT_DECISION_MODEL_ID, resolve_model_for_role
from src.ingestion.parsers import LayoutBlock, ParsedDocument, ParsedPage
from src.routing.decision_router import DecisionRouter, analyze_dimensional_gap


class _StubDecisionClient:
    def __init__(self, responses: list[dict[str, Any]], model_id: str = "qwen/qwen3.7-flash:floor") -> None:
        self.responses = list(responses)
        self.model_id = model_id
        self.calls: list[tuple[str, str]] = []

    def complete_json(
        self, *, system_prompt: str, user_prompt: str, max_tokens: int = 256
    ) -> dict[str, Any]:
        _ = max_tokens
        self.calls.append((system_prompt, user_prompt))
        return self.responses.pop(0)


def test_decision_role_defaults_to_qwen_floor_with_no_reasoning_effort(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "OPENAI_BASE_URL=https://openrouter.ai/api/v1\n"
        "OPENAI_API_KEY=test-key-not-secret\n"
        "SCOPE3_MODEL_ID=deepseek/deepseek-v4.1-flash-1017:floor\n"
        "SCOPE3_REASONING_EFFORT=low\n",
        encoding="utf-8",
    )
    prof = resolve_model_for_role("decision", env_file=env_file)
    assert prof.model_id == DEFAULT_DECISION_MODEL_ID
    assert prof.model_id == "qwen/qwen3.7-flash:floor"
    assert prof.reasoning_effort is None

    env_file.write_text(
        "OPENAI_BASE_URL=https://openrouter.ai/api/v1\n"
        "OPENAI_API_KEY=test-key-not-secret\n"
        "DECISION_MODEL_ID=mistralai/mistral-nemo\n",
        encoding="utf-8",
    )
    custom = resolve_model_for_role("decision", env_file=env_file)
    assert custom.model_id == "mistralai/mistral-nemo"


def test_unit_router_guardrails_verbatim_tokens_and_deterministic_decimal_math() -> None:
    client = _StubDecisionClient(
        [
            # 1. Valid alias map_unit
            {
                "action": "map_unit",
                "canonical_unit": "metric_ton",
                "confidence": 0.98,
                "rationale": "MT is metric ton",
            },
            # 2. Valid unpack_package with verbatim '25'
            {
                "action": "unpack_package",
                "canonical_unit": "kg",
                "multiplier_raw": "25",
                "confidence": 0.97,
                "rationale": "25kg sack unpacks to 25 kg",
            },
            # 3. Valid unpack_dimensions with verbatim '4' and '8'
            {
                "action": "unpack_dimensions",
                "canonical_unit": "ft^2",
                "width_raw": "4",
                "height_raw": "8",
                "dimension_unit": "ft",
                "confidence": 0.96,
                "rationale": "4' x 8' sheet is 32 ft^2",
            },
            # 4. Hallucinated multiplier ('40' NOT in 'pallet') -> MUST BE REJECTED
            {
                "action": "unpack_package",
                "canonical_unit": "kg",
                "multiplier_raw": "40",
                "confidence": 0.99,
                "rationale": "Guessed pallet weight",
            },
            # 5. Low confidence -> MUST BE REJECTED
            {
                "action": "map_unit",
                "canonical_unit": "metric_ton",
                "confidence": 0.75,
                "rationale": "Bare ton might be short ton",
            },
        ]
    )
    router = DecisionRouter(client)

    r1 = router.route_purchase_unit(quantity=Decimal("3"), unit_raw="MT")
    assert r1.accepted and r1.effective_quantity == Decimal("3") and r1.resolved_unit == "metric_ton"

    r2 = router.route_purchase_unit(quantity=Decimal("10"), unit_raw="25kg sack")
    assert r2.accepted and r2.effective_quantity == Decimal("250") and r2.resolved_unit == "kg"

    r3 = router.route_purchase_unit(quantity=Decimal("5"), unit_raw="4' x 8' drywall board")
    assert r3.accepted and r3.effective_quantity == Decimal("160") and r3.resolved_unit == "ft^2"

    r4 = router.route_purchase_unit(quantity=Decimal("2"), unit_raw="pallet", description="Mortar")
    assert not r4.accepted and r4.action == "abstain"
    assert "verbatim" in r4.rationale

    r5 = router.route_purchase_unit(quantity=Decimal("4"), unit_raw="ton")
    assert not r5.accepted and r5.action == "abstain"


def test_prescreen_bypasses_normal_epds_and_scans_and_catches_non_pcf_checklists() -> None:
    def _make_doc(text: str) -> ParsedDocument:
        return ParsedDocument(
            document_id="doc-1",
            document_sha256="a" * 64,
            parser_name="pymupdf",
            parser_version="1.0",
            configuration={},
            pages=(ParsedPage(1, "612", "792", 0, (LayoutBlock("b1", "text", text, 1),)),),
        )

    client = _StubDecisionClient(
        [
            {"verdict": "NON_PCF_NO_CO2E", "confidence": 0.98, "rationale": "ECMA-370 eco attributes only."},
            {"verdict": "NON_PCF_NO_CO2E", "confidence": 0.85, "rationale": "Uncertain."},
        ]
    )
    router = DecisionRouter(client)

    # Normal EPD -> deterministic bypass (zero model call)
    epd_doc = _make_doc("Environmental Product Declaration EN 15804+A2 " + ("detail " * 80) + "GWP-total A1-A3: 145.0 kg CO2e")
    out_epd = router.prescreen_non_pcf_document(filename="epd.pdf", parsed_doc=epd_doc, category="construction_epd")
    assert not out_epd.skip_kie and not out_epd.called_model
    assert len(client.calls) == 0

    # Scanned low-text PDF -> deterministic fail-open bypass (zero model call)
    scan_doc = _make_doc("Page 1")
    out_scan = router.prescreen_non_pcf_document(filename="scan.pdf", parsed_doc=scan_doc, category="construction_epd")
    assert not out_scan.skip_kie and not out_scan.called_model
    assert len(client.calls) == 0

    # Text-rich ECMA-370 Eco Declaration with zero CO2e -> model confirms NON_PCF_NO_CO2E at 0.98 -> skip_kie=True
    eco_text = "THE ECO DECLARATION ECMA-370 Annex B2 Legal and Market Requirements Energy Consumption 18.5 W Acoustic Noise 24 dB " * 10
    eco_doc = _make_doc(eco_text)
    out_eco = router.prescreen_non_pcf_document(filename="eco_decl.pdf", parsed_doc=eco_doc, category="it_equipment_pcf")
    assert out_eco.skip_kie and out_eco.called_model and out_eco.verdict == "NON_PCF_NO_CO2E"

    # Below 0.95 confidence -> fails safely open to full KIE
    out_low = router.prescreen_non_pcf_document(filename="eco_decl2.pdf", parsed_doc=eco_doc, category="it_equipment_pcf")
    assert not out_low.skip_kie and out_low.called_model


def test_category_and_eeio_router_closed_enum_validation() -> None:
    catalog = load_eeio_table()
    target_id = catalog[0].factor_id
    client = _StubDecisionClient(
        [
            {"category": "it_equipment_pcf", "confidence": 0.95, "rationale": "Rack switch sheet"},
            {"factor_id": target_id, "confidence": 0.92, "rationale": "Matches sector"},
            {"factor_id": "USEEIO-HALLUCINATED", "confidence": 0.99, "rationale": "Invalid"},
        ]
    )
    router = DecisionRouter(client)

    # Clear margin skips LLM
    no_call = router.route_document_category(
        filename="concrete_epd.pdf", text_sample="EN 15804 EPD", heuristic_category="construction_epd", heuristic_margin=4
    )
    assert not no_call.called_model and no_call.category == "construction_epd"

    # Tied margin calls LLM
    routed_cat = router.route_document_category(
        filename="datasheet.pdf", text_sample="Rack product sheet", heuristic_category="construction_epd", heuristic_margin=0
    )
    assert routed_cat.called_model and routed_cat.category == "it_equipment_pcf"

    # Valid EEIO factor accepted; hallucinated ID rejected
    ok_eeio = router.route_eeio_sector(description="Custom item", catalog=catalog)
    assert ok_eeio.factor_id == target_id
    bad_eeio = router.route_eeio_sector(description="Custom item", catalog=catalog)
    assert bad_eeio.factor_id is None


def test_dimensional_gap_analyzer_and_missing_bridge_guardrails() -> None:
    gap_av = analyze_dimensional_gap("ft^2", "kg_CO2e/m^3")
    assert gap_av is not None
    assert gap_av.missing_property_canonical == "thickness"
    assert gap_av.bridge_numerator_unit == "m^3"
    assert gap_av.bridge_denominator_unit == "m^2"

    gap_am = analyze_dimensional_gap("m^2", "kg_CO2e/kg")
    assert gap_am is not None and gap_am.missing_property_canonical == "areal_mass"

    gap_vm = analyze_dimensional_gap("m^3", "kg_CO2e/kg")
    assert gap_vm is not None and gap_vm.missing_property_canonical == "density"

    assert analyze_dimensional_gap("ft^2", "kg_CO2e/m^2") is None
    assert analyze_dimensional_gap("kWh", "kg_CO2e/kg") is None

    def _make_doc(pages_text: list[str]) -> ParsedDocument:
        pages = tuple(
            ParsedPage(idx, "612", "792", 0, (LayoutBlock(f"b{idx}", "text", txt, idx),))
            for idx, txt in enumerate(pages_text, start=1)
        )
        return ParsedDocument(
            document_id="doc-board",
            document_sha256="b" * 64,
            parser_name="pymupdf",
            parser_version="1.0",
            configuration={},
            pages=pages,
        )

    doc_single = _make_doc(["Particleboard EPD", "Nominal board thickness: 18 mm. Density: 660 kg/m3."])
    doc_range = _make_doc(["Particleboard EPD", "Available board thickness: EcoMaxx 10 - 38 mm."])

    client = _StubDecisionClient(
        [
            # 1. Valid single grounded thickness from document
            {
                "status": "single_grounded_value",
                "source": "document",
                "value_raw": "18",
                "unit_raw": "mm",
                "page_number": 2,
                "evidence_excerpt": "Nominal board thickness: 18 mm",
                "confidence": 0.97,
                "rationale": "Single fixed thickness reported on p. 2",
            },
            # 2. Valid range_or_multiple diagnostic (SYN-0015 style)
            {
                "status": "range_or_multiple",
                "source": "document",
                "range_or_options_raw": "EcoMaxx 10 - 38 mm",
                "page_number": 2,
                "evidence_excerpt": "Available board thickness: EcoMaxx 10 - 38 mm.",
                "confidence": 0.98,
                "rationale": "EPD spans 10 to 38 mm range",
            },
            # 3. Guardrail catches model picking endpoint '10' out of range '10 - 38 mm'
            {
                "status": "single_grounded_value",
                "source": "document",
                "value_raw": "10",
                "unit_raw": "mm",
                "page_number": 2,
                "evidence_excerpt": "Available board thickness: EcoMaxx 10 - 38 mm.",
                "confidence": 0.95,
                "rationale": "Picked minimum endpoint",
            },
            # 4. Guardrail rejects hallucinated value '22' not in document or ledger
            {
                "status": "single_grounded_value",
                "source": "document",
                "value_raw": "22",
                "unit_raw": "mm",
                "page_number": 2,
                "evidence_excerpt": "Nominal thickness: 22 mm",
                "confidence": 0.99,
                "rationale": "Hallucinated thickness",
            },
        ]
    )
    router = DecisionRouter(client)

    ok_out = router.find_missing_bridge_property(
        gap=gap_av,
        ledger_description="Raw particleboard",
        ledger_unit="4x8 ft sheet",
        parsed_doc=doc_single,
        document_id="doc-board",
        document_sha256="b" * 64,
        product_variant_id="var-1",
    )
    assert ok_out.accepted and ok_out.conversion_property is not None
    assert ok_out.conversion_property.value == Decimal("18")
    assert ok_out.conversion_property.unit_raw == "mm"
    assert ok_out.routing_meta["page_number"] == 2

    range_out = router.find_missing_bridge_property(
        gap=gap_av,
        ledger_description="Raw particleboard",
        ledger_unit="4x8 ft sheet",
        parsed_doc=doc_range,
        document_id="doc-board",
        document_sha256="b" * 64,
        product_variant_id="var-1",
    )
    assert not range_out.accepted and range_out.status == "range_or_multiple"
    assert "EcoMaxx 10 - 38 mm" in range_out.diagnostic
    assert "(p. 2)" in range_out.diagnostic

    endpoint_blocked = router.find_missing_bridge_property(
        gap=gap_av,
        ledger_description="Raw particleboard",
        ledger_unit="4x8 ft sheet",
        parsed_doc=doc_range,
        document_id="doc-board",
        document_sha256="b" * 64,
        product_variant_id="var-1",
    )
    assert not endpoint_blocked.accepted and endpoint_blocked.status == "range_or_multiple"

    hallucinated = router.find_missing_bridge_property(
        gap=gap_av,
        ledger_description="Raw particleboard",
        ledger_unit="4x8 ft sheet",
        parsed_doc=doc_range,
        document_id="doc-board",
        document_sha256="b" * 64,
        product_variant_id="var-1",
    )
    assert not hallucinated.accepted and hallucinated.status == "not_found"
