"""Stable parser protocol and offline PDF layout adapters."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from importlib import import_module
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any, Protocol, cast

from ..exceptions import ContractError, ExceptionMetadata
from ..models.enums import ExceptionCode
from .coordinates import normalize_pdf_box


@dataclass(frozen=True)
class LayoutBlock:
    block_id: str
    kind: str
    text: str
    page_number: int
    bbox: tuple[str, str, str, str] | None = None
    confidence: str | None = None
    original_bbox: tuple[str, str, str, str] | None = None
    original_frame: str = "pymupdf_unrotated_pdf_points"


@dataclass(frozen=True)
class TableCell:
    cell_id: str
    text: str
    row_index: int
    column_index: int
    row_span: int = 1
    column_span: int = 1
    bbox: tuple[str, str, str, str] | None = None
    confidence: str | None = None
    original_bbox: tuple[str, str, str, str] | None = None
    original_frame: str = "pymupdf_unrotated_pdf_points"


@dataclass(frozen=True)
class LayoutTable:
    table_id: str
    page_number: int
    cells: tuple[TableCell, ...]
    header_rows: tuple[tuple[str, ...], ...] = ()
    bbox: tuple[str, str, str, str] | None = None
    confidence: str | None = None
    original_bbox: tuple[str, str, str, str] | None = None
    original_frame: str = "pymupdf_unrotated_pdf_points"


@dataclass(frozen=True)
class ParsedPage:
    page_number: int
    width: str
    height: str
    rotation: int
    blocks: tuple[LayoutBlock, ...]
    tables: tuple[LayoutTable, ...] = ()
    coordinate_space: str = "pdf_points_unrotated_top_left"
    original_frame: str = "pymupdf_unrotated_pdf_points"
    rotation_transform: tuple[str, ...] | None = ("1", "0", "0", "1", "0", "0")


@dataclass(frozen=True)
class ParsedDocument:
    document_id: str
    document_sha256: str
    parser_name: str
    parser_version: str
    configuration: dict[str, str]
    pages: tuple[ParsedPage, ...]
    metadata: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    derived_tables: tuple[LayoutTable, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return cast(
            dict[str, object],
            json.loads(
                json.dumps(asdict(self), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            ),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _docling_box(
    bbox: dict[str, object], width: Decimal, height: Decimal
) -> tuple[tuple[str, str, str, str] | None, tuple[str, str, str, str] | None, str]:
    keys = ("l", "t", "r", "b")
    if not all(key in bbox for key in keys):
        return None, None, "docling_bbox_incomplete"
    raw = cast(tuple[str, str, str, str], tuple(str(bbox[key]) for key in keys))
    origin = str(bbox.get("coord_origin", "")).upper()
    if origin == "BOTTOMLEFT":
        left, top, right, bottom = (Decimal(value) for value in raw)
        top_left = (left, height - top, right, height - bottom)
        frame = "docling_bottom_left_pdf_points"
    elif origin == "TOPLEFT":
        converted = tuple(Decimal(value) for value in raw)
        top_left = (converted[0], converted[1], converted[2], converted[3])
        frame = "docling_top_left_pdf_points"
    else:
        return None, raw, "docling_unverified_origin"
    try:
        normalized = normalize_pdf_box(top_left, width, height)
    except ContractError:
        return None, raw, frame
    canonical = cast(tuple[str, str, str, str], tuple(str(value) for value in normalized.bbox))
    return canonical, raw, frame


def _derive_table_continuations(
    pages: tuple[ParsedPage, ...],
) -> tuple[tuple[LayoutTable, ...], tuple[str, ...]]:
    from .tables import stitch_page_tables

    derived: list[LayoutTable] = []
    warnings: list[str] = []
    if any(
        cell.confidence is None and re.search(r"\d", cell.text)
        for page in pages
        for table in page.tables
        for cell in table.cells
    ):
        warnings.append("NUMERIC_CELL_CONFIDENCE_UNAVAILABLE")
    for first_page, second_page in zip(pages, pages[1:], strict=False):
        if not first_page.tables or not second_page.tables:
            continue
        first, second = first_page.tables[-1], second_page.tables[0]
        if first.bbox is not None and second.bbox is not None:
            first_bottom = Decimal(first.bbox[3])
            second_top = Decimal(second.bbox[1])
            if first_bottom < Decimal(first_page.height) * Decimal("0.65"):
                continue
            if second_top > Decimal(second_page.height) * Decimal("0.35"):
                continue
        result = stitch_page_tables(first, second)
        if result.warnings:
            warnings.extend(result.warnings)
        else:
            derived.extend(result.tables)
    return tuple(derived), tuple(dict.fromkeys(warnings))


def _docling_page_frame(
    number: int,
    blocks: dict[int, list[LayoutBlock]],
    tables: dict[int, list[LayoutTable]],
    height: Decimal,
) -> tuple[str, tuple[str, ...] | None]:
    frames = [
        block.original_frame
        for block in blocks.get(number, [])
        if block.original_frame.startswith("docling_")
    ]
    for table in tables.get(number, []):
        frames.append(table.original_frame)
        frames.extend(cell.original_frame for cell in table.cells)
    if not frames:
        return "docling_unverified_origin", None
    if all(frame == "docling_bottom_left_pdf_points" for frame in frames):
        return frames[0], ("1", "0", "0", "-1", "0", str(height))
    if all(frame == "docling_top_left_pdf_points" for frame in frames):
        return frames[0], ("1", "0", "0", "1", "0", "0")
    return "docling_mixed_or_unverified_frame", None


def _docling_parsed_page(
    number: int,
    metadata: dict[str, Any],
    size: tuple[Decimal, Decimal],
    blocks: dict[int, list[LayoutBlock]],
    tables: dict[int, list[LayoutTable]],
) -> ParsedPage:
    frame, transform = _docling_page_frame(number, blocks, tables, size[1])
    return ParsedPage(
        number,
        str(metadata.get("size", {}).get("width", "0")),
        str(metadata.get("size", {}).get("height", "0")),
        int(metadata.get("rotation", 0)),
        tuple(blocks.get(number, ())),
        tuple(tables.get(number, ())),
        "pdf_points_unrotated_top_left",
        frame,
        transform,
    )


class DocumentParser(Protocol):
    name: str
    version: str
    configuration: dict[str, str]

    def parse(self, path: Path, *, document_id: str, document_sha256: str) -> ParsedDocument: ...


def _parse_error(
    code: ExceptionCode, message: str, *ids: str, cause: BaseException | None = None
) -> ContractError:
    return ContractError(
        ExceptionMetadata(
            code, message, tuple(ids), False, "Review the source and parser diagnostics."
        ),
        cause=cause,
    )


def _safe_pdf_box(
    raw_box: tuple[Any, ...], width: Any, height: Any
) -> tuple[str, str, str, str] | None:
    """Clamp minor PDF bleed overshoots to page bounds and normalize safely."""
    try:
        w = float(width)
        h = float(height)
        x0 = max(0.0, min(float(raw_box[0]), w))
        y0 = max(0.0, min(float(raw_box[1]), h))
        x1 = max(0.0, min(float(raw_box[2]), w))
        y1 = max(0.0, min(float(raw_box[3]), h))
        if x1 <= x0 or y1 <= y0:
            return None
        normalized = normalize_pdf_box((x0, y0, x1, y1), width, height, rotation=0)
        return cast(tuple[str, str, str, str], tuple(str(v) for v in normalized.bbox))
    except Exception:
        return None


class PyMuPDFParser:
    """Native-text/layout parser; scanned pages explicitly require OCR fallback."""

    name = "pymupdf"
    version = "runtime"

    def __init__(self, *, minimum_native_chars: int = 8) -> None:
        self.minimum_native_chars = minimum_native_chars
        try:
            fitz = import_module("pymupdf")
        except ImportError as exc:
            raise _parse_error(
                ExceptionCode.PARSE_FAILED,
                "PyMuPDF is not installed; install the ingestion extra.",
                cause=exc,
            ) from exc
        self.version = str(getattr(fitz, "VersionBind", "unknown"))
        self.configuration = {
            "sort_text": "true",
            "minimum_native_chars": str(self.minimum_native_chars),
        }

    def parse(self, path: Path, *, document_id: str, document_sha256: str) -> ParsedDocument:
        try:
            fitz = import_module("pymupdf")
        except ImportError as exc:
            raise _parse_error(
                ExceptionCode.PARSE_FAILED,
                "PyMuPDF is not installed; install the ingestion extra.",
                document_id,
                cause=exc,
            ) from exc
        try:
            document: Any = cast(Any, fitz).open(path)
            if document.is_encrypted:
                raise _parse_error(
                    ExceptionCode.PARSE_ENCRYPTED_DOCUMENT,
                    "Encrypted PDFs are not supported without explicit decryption.",
                    document_id,
                )
            pages: list[ParsedPage] = []
            total_native_chars = 0
            for page_index, page in enumerate(cast(Any, document), start=1):
                raw = page.get_text("dict", sort=True)
                blocks: list[LayoutBlock] = []
                counter = 0
                for raw_block in raw.get("blocks", []):
                    if "lines" not in raw_block:
                        continue
                    lines = [
                        "".join(span.get("text", "") for span in line.get("spans", []))
                        for line in raw_block["lines"]
                    ]
                    value = "\n".join(line for line in lines if line).strip()
                    if not value:
                        continue
                    counter += 1
                    canonical_box = _safe_pdf_box(
                        tuple(raw_block["bbox"]),
                        page.mediabox.width,
                        page.mediabox.height,
                    )
                    blocks.append(
                        LayoutBlock(
                            f"p{page_index}-b{counter}",
                            "text",
                            value,
                            page_index,
                            canonical_box,
                            original_bbox=canonical_box,
                        )
                    )
                total_native_chars += len(" ".join(block.text for block in blocks).strip())
                tables: list[LayoutTable] = []
                finder = getattr(page, "find_tables", None)
                stream_bytes = 0
                try:
                    stream_bytes = sum(
                        len(document.xref_stream(xref) or b"") for xref in page.get_contents()
                    )
                except Exception:
                    stream_bytes = 0
                # Skip PyMuPDF find_tables on massive vector-art pages (>250 KB drawing stream)
                # where its O(N^2) line intersection scan can hang indefinitely.
                if callable(finder) and stream_bytes <= 250_000:
                    for table_index, found in enumerate(finder().tables, start=1):
                        rows = found.extract()
                        found_rows = getattr(found, "rows", None) or []
                        cells: list[TableCell] = []
                        for row_index, row in enumerate(rows):
                            row_cells = (
                                found_rows[row_index].cells
                                if row_index < len(found_rows)
                                and hasattr(found_rows[row_index], "cells")
                                else ()
                            )
                            for column_index, value in enumerate(row):
                                raw_cell = (
                                    row_cells[column_index]
                                    if column_index < len(row_cells)
                                    else None
                                )
                                cell_bbox = (
                                    _safe_pdf_box(
                                        tuple(raw_cell), page.mediabox.width, page.mediabox.height
                                    )
                                    if raw_cell
                                    else None
                                )
                                cells.append(
                                    TableCell(
                                        f"p{page_index}-t{table_index}-r{row_index}-c{column_index}",
                                        "" if value is None else str(value),
                                        row_index,
                                        column_index,
                                        bbox=cell_bbox,
                                        original_bbox=cell_bbox,
                                    )
                                )
                        header_rows = (
                            (tuple(str(value or "") for value in rows[0]),) if rows else ()
                        )
                        rect = getattr(found, "bbox", None)
                        table_bbox = (
                            _safe_pdf_box(tuple(rect), page.mediabox.width, page.mediabox.height)
                            if rect
                            else None
                        )
                        tables.append(
                            LayoutTable(
                                f"p{page_index}-t{table_index}",
                                page_index,
                                tuple(cells),
                                header_rows,
                                table_bbox,
                                original_bbox=table_bbox,
                            )
                        )
                pages.append(
                    ParsedPage(
                        page_index,
                        str(page.mediabox.width),
                        str(page.mediabox.height),
                        int(page.rotation),
                        tuple(blocks),
                        tuple(tables),
                    )
                )
            if total_native_chars < self.minimum_native_chars:
                raise _parse_error(
                    ExceptionCode.OCR_REQUIRED,
                    "Document has insufficient native text; configured OCR fallback is required.",
                    document_id,
                    "page:1",
                )
            metadata = {str(k): str(v) for k, v in (document.metadata or {}).items() if v}
            metadata["accuracy_status"] = "not_validated_against_real_reports"
            derived_tables, warnings = _derive_table_continuations(tuple(pages))
            return ParsedDocument(
                document_id,
                document_sha256,
                self.name,
                self.version,
                self.configuration,
                tuple(pages),
                metadata,
                warnings=warnings,
                derived_tables=derived_tables,
            )
        except ContractError:
            raise
        except Exception as exc:
            raise _parse_error(
                ExceptionCode.PARSE_FAILED,
                f"PyMuPDF could not parse {path.name}.",
                document_id,
                cause=exc,
            ) from exc


class DoclingParser:
    """Docling structured-layout adapter. Local processing only; no remote services."""

    name = "docling"

    def __init__(self, *, enable_ocr: bool = True) -> None:
        self.enable_ocr = enable_ocr
        try:
            self.version = package_version("docling")
        except PackageNotFoundError as exc:
            raise _parse_error(
                ExceptionCode.PARSE_FAILED,
                "Cannot determine the installed Docling version; install the docling extra.",
                cause=exc,
            ) from exc
        self.configuration = {
            "pipeline": "standard_pdf",
            "service_mode": "local",
            "ocr_enabled": str(self.enable_ocr).lower(),
        }

    def parse(self, path: Path, *, document_id: str, document_sha256: str) -> ParsedDocument:
        try:
            from docling.datamodel.base_models import InputFormat  # type: ignore[import-not-found]
            from docling.datamodel.pipeline_options import PdfPipelineOptions  # type: ignore[import-not-found]
            from docling.document_converter import (  # type: ignore[import-not-found]
                DocumentConverter,
                PdfFormatOption,
            )

            options = PdfPipelineOptions()
            options.do_ocr = self.enable_ocr
            converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
            )
            converted = converter.convert(path)
            payload = converted.document.export_to_dict()
            pages_by_number: dict[int, list[LayoutBlock]] = {}
            page_meta = payload.get("pages", {})
            page_sizes = {
                int(key): (
                    Decimal(str(value.get("size", {}).get("width", "0"))),
                    Decimal(str(value.get("size", {}).get("height", "0"))),
                )
                for key, value in page_meta.items()
            }
            for index, item in enumerate(payload.get("texts", [])):
                text = str(item.get("text", ""))
                if not text:
                    continue
                prov = (item.get("prov") or [{}])[0]
                page_no = int(prov.get("page_no", 1))
                bbox_dict = prov.get("bbox") or {}
                width, height = page_sizes.get(page_no, (Decimal(0), Decimal(0)))
                bbox, original_bbox, original_frame = _docling_box(bbox_dict, width, height)
                pages_by_number.setdefault(page_no, []).append(
                    LayoutBlock(
                        f"p{page_no}-b{index + 1}",
                        str(item.get("label", "text")),
                        text,
                        page_no,
                        bbox,
                        str(item.get("confidence", "")) or None,
                        original_bbox,
                        original_frame,
                    )
                )
            tables_by_page: dict[int, list[LayoutTable]] = {}
            for table_index, item in enumerate(payload.get("tables", []), start=1):
                prov = (item.get("prov") or [{}])[0]
                page_no = int(prov.get("page_no", 1))
                width, height = page_sizes.get(page_no, (Decimal(0), Decimal(0)))
                table_bbox, raw_table_bbox, table_frame = _docling_box(
                    prov.get("bbox") or {}, width, height
                )
                table_data = item.get("data") or {}
                raw_cells = table_data.get("table_cells", [])
                cells: list[TableCell] = []
                headers: dict[int, list[tuple[int, str]]] = {}
                for cell_index, cell in enumerate(raw_cells):
                    row_index = int(cell.get("start_row_offset_idx", 0))
                    column_index = int(cell.get("start_col_offset_idx", 0))
                    cell_bbox, cell_original, cell_frame = _docling_box(
                        cell.get("bbox") or {}, width, height
                    )
                    text = str(cell.get("text", ""))
                    cells.append(
                        TableCell(
                            f"docling-t{table_index}-c{cell_index + 1}",
                            text,
                            row_index,
                            column_index,
                            int(cell.get("row_span", 1)),
                            int(cell.get("col_span", 1)),
                            cell_bbox,
                            str(cell.get("confidence", "")) or None,
                            cell_original,
                            cell_frame,
                        )
                    )
                    if cell.get("column_header"):
                        headers.setdefault(row_index, []).append((column_index, text))
                header_rows = tuple(
                    tuple(value for _, value in sorted(headers[row])) for row in sorted(headers)
                )
                tables_by_page.setdefault(page_no, []).append(
                    LayoutTable(
                        f"docling-p{page_no}-t{table_index}",
                        page_no,
                        tuple(cells),
                        header_rows,
                        table_bbox,
                        str(item.get("confidence", "")) or None,
                        raw_table_bbox,
                        table_frame,
                    )
                )
            pages = tuple(
                _docling_parsed_page(
                    number, meta, page_sizes[number], pages_by_number, tables_by_page
                )
                for number, meta in sorted(((int(key), value) for key, value in page_meta.items()))
            )
            if not pages:
                raise _parse_error(
                    ExceptionCode.PARSE_FAILED, "Docling returned no page layout.", document_id
                )
            derived_tables, warnings = _derive_table_continuations(pages)
            return ParsedDocument(
                document_id,
                document_sha256,
                self.name,
                self.version,
                self.configuration,
                pages,
                {"accuracy_status": "not_validated_against_real_reports"},
                warnings,
                derived_tables,
            )
        except ContractError:
            raise
        except Exception as exc:
            raise _parse_error(
                ExceptionCode.PARSE_FAILED,
                f"Docling could not parse {path.name}.",
                document_id,
                cause=exc,
            ) from exc
