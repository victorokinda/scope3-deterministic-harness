import json
from dataclasses import asdict
from pathlib import Path

from jsonschema import Draft202012Validator
from src.exceptions import ContractError
from src.ingestion.cache import ParseCache, build_parse_artifact
from src.ingestion.fingerprint import sha256_file
from src.ingestion.ledger import load_ledger
from src.ingestion.parsers import (
    DocumentParser,
    LayoutTable,
    PyMuPDFParser,
    TableCell,
    _docling_box,
)
from src.ingestion.registry import DocumentRegistryStore
from src.ingestion.sources import read_captured_html, read_xlsx
from src.ingestion.tables import stitch_page_tables
from src.models.enums import ExceptionCode
from src.models.ingestion import PageSpanBox


def test_cache_keys_parser_and_ocr_config(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path / "cache")
    digest = "a" * 64
    one = cache.cache_key(digest, "parser", "1", "{}", "ocr-a")
    two = cache.cache_key(digest, "parser", "2", "{}", "ocr-a")
    three = cache.cache_key(digest, "parser", "1", "{}", "ocr-b")
    assert len({one, two, three}) == 3


def test_parser_protocol_and_synthetic_pdf(tmp_path: Path) -> None:
    fixture = Path("tests/fixtures/synthetic/clean_epd.pdf")
    assert sha256_file(fixture)
    parser: DocumentParser = PyMuPDFParser()
    parsed = parser.parse(
        fixture, document_id="synthetic-doc", document_sha256=sha256_file(fixture)
    )
    assert parsed.pages
    assert parsed.pages[0].blocks[0].text == "SYNTHETIC TEST REPORT"
    assert parsed.parser_version != "runtime"
    assert parsed.pages[0].blocks[0].original_bbox == parsed.pages[0].blocks[0].bbox
    artifact = build_parse_artifact(
        parsed,
        "a" * 64,
        ocr_configuration={"ocr_enabled": "false"},
    )
    schema = json.loads(Path("specs/contracts/ParsedDocument.schema.json").read_text())
    Draft202012Validator(schema).validate(artifact)
    assert parsed.metadata["accuracy_status"] == "not_validated_against_real_reports"


def test_scanned_pdf_requires_explicit_ocr_fallback() -> None:
    parser = PyMuPDFParser()
    try:
        parser.parse(
            Path("tests/fixtures/synthetic/scanned_layout.pdf"),
            document_id="scan",
            document_sha256="b" * 64,
        )
    except ContractError as exc:
        assert exc.metadata.code == ExceptionCode.OCR_REQUIRED
    else:
        raise AssertionError("a scan without native text must not be silently accepted")


def test_table_stitch_requires_repeated_header_and_matching_columns() -> None:
    first = LayoutTable(
        "t1",
        1,
        (TableCell("a", "Module", 0, 0), TableCell("b", "Value", 0, 1)),
        (("Module", "Value"),),
    )
    repeated = LayoutTable(
        "t2",
        2,
        (TableCell("c", "Module", 0, 0), TableCell("d", "Value", 0, 1)),
        (("Module", "Value"),),
    )
    ambiguous = LayoutTable("t3", 2, (TableCell("e", "A1", 0, 0),), ())
    assert len(stitch_page_tables(first, repeated).tables) == 1
    assert stitch_page_tables(first, ambiguous).warnings == ("TABLE_CONTINUATION_AMBIGUOUS",)


def test_captured_html_drops_script_and_keeps_table_and_source_identity(tmp_path: Path) -> None:
    html = tmp_path / "captured.html"
    html.write_text(
        "<h1>Report</h1><script>secret()</script><div hidden>hidden text</div>"
        '<p style="display:none">styled hidden text</p>'
        "<table><tr><th>Unit</th></tr><tr><td>kg</td></tr></table>",
        encoding="utf-8",
    )
    capture = read_captured_html(
        html, source_url="https://supplier.invalid/report", retrieved_at="2026-11-18T00:00:00Z"
    )
    assert "secret" not in capture.text
    assert "hidden text" not in capture.text
    assert "styled hidden text" not in capture.text
    assert capture.tables == ((("Unit",), ("kg",)),)
    assert capture.content_sha256 == sha256_file(html)
    assert capture.text_spans[0].line_number == 1
    html_schema = json.loads(Path("specs/contracts/HtmlCapture.schema.json").read_text())
    Draft202012Validator(html_schema).validate(json.loads(json.dumps(asdict(capture))))


def test_xlsx_reader_records_formula_and_cached_value_without_execution(tmp_path: Path) -> None:
    from openpyxl import Workbook

    workbook_path = tmp_path / "source.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Evidence"
    sheet["A1"] = "quantity"
    sheet["B1"] = 2
    sheet["C1"] = "=B1*3"
    workbook.save(workbook_path)
    capture = read_xlsx(workbook_path)
    formula = next(cell for cell in capture.cells if cell.coordinate == "C1")
    assert capture.workbook_sha256 == sha256_file(workbook_path)
    assert formula.formula == "=B1*3"
    assert formula.displayed_value is None
    workbook_schema = json.loads(Path("specs/contracts/WorkbookCapture.schema.json").read_text())
    Draft202012Validator(workbook_schema).validate(json.loads(json.dumps(asdict(capture))))


def test_registry_reuses_hash_identity_and_records_duplicate_intake(tmp_path: Path) -> None:
    source = Path("tests/fixtures/synthetic/clean_epd.pdf")
    registry = DocumentRegistryStore(tmp_path / "registry")
    first, created = registry.register(
        source,
        media_type="application/pdf",
        parser_name="pymupdf",
        parser_version="1.0",
    )
    second, duplicate_created = registry.register(
        source,
        media_type="application/pdf",
        parser_name="pymupdf",
        parser_version="1.0",
    )
    assert created is True
    assert duplicate_created is False
    assert second.document_id == first.document_id
    assert second.sha256 == first.sha256
    registry_schema = json.loads(Path("specs/contracts/DocumentRegistry.schema.json").read_text())
    Draft202012Validator(registry_schema).validate(first.model_dump(mode="json"))


def test_docling_bottom_left_coordinates_convert_and_keep_original_frame() -> None:
    from decimal import Decimal

    canonical, original, frame = _docling_box(
        {"l": 10, "t": 190, "r": 30, "b": 170, "coord_origin": "BOTTOMLEFT"},
        Decimal(100),
        Decimal(200),
    )
    assert canonical == ("10", "10", "30", "30")
    assert original == ("10", "190", "30", "170")
    assert frame == "docling_bottom_left_pdf_points"


def test_phase2_contract_schemas_are_valid_json_schemas() -> None:
    paths = (
        Path("specs/contracts/DocumentRegistry.schema.json"),
        Path("specs/contracts/PageSpanBox.schema.json"),
        Path("specs/contracts/ProcurementRow.schema.json"),
        Path("specs/contracts/ParseArtifact.schema.json"),
        Path("specs/contracts/ParsedDocument.schema.json"),
        Path("specs/contracts/HtmlCapture.schema.json"),
        Path("specs/contracts/WorkbookCapture.schema.json"),
        Path("specs/contracts/LedgerHeaderMap.schema.json"),
    )
    for path in paths:
        Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
    header_map = json.loads(
        Path("specs/contracts/ledger_header_map.v1.json").read_text(encoding="utf-8")
    )
    header_schema = json.loads(
        Path("specs/contracts/LedgerHeaderMap.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator(header_schema).validate(header_map)
    ledger = load_ledger(
        Path("tests/fixtures/synthetic/ledger.csv"),
        mapping_path=Path("specs/contracts/ledger_header_map.v1.json"),
    )
    row_schema = json.loads(Path("specs/contracts/ProcurementRow.schema.json").read_text())
    Draft202012Validator(row_schema).validate(ledger.rows[0].model_dump(mode="json"))
    page_box = PageSpanBox(
        document_id="synthetic",
        page_number=1,
        page_width="612",
        page_height="792",
        bbox=("1", "2", "3", "4"),
        original_bbox=("1", "2", "3", "4"),
        original_rotation=90,
        rotation_transform=("1", "0", "0", "1", "0", "0"),
    )
    coordinate_schema = json.loads(Path("specs/contracts/PageSpanBox.schema.json").read_text())
    Draft202012Validator(coordinate_schema).validate(page_box.model_dump(mode="json"))
