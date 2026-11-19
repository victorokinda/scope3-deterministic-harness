"""Safe readers for already captured HTML and XLSX sources (no fetching/execution)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from ..exceptions import ContractError, ExceptionMetadata
from ..models.enums import ExceptionCode
from .fingerprint import sha256_file


def _source_error(message: str, path: Path, cause: BaseException | None = None) -> ContractError:
    return ContractError(
        ExceptionMetadata(
            ExceptionCode.PARSE_FAILED,
            message,
            (str(path),),
            False,
            "Review the captured source or install the declared ingestion dependency.",
        ),
        cause=cause,
    )


@dataclass(frozen=True)
class HtmlTextSpan:
    text: str
    line_number: int
    column_offset: int


@dataclass(frozen=True)
class HtmlCapture:
    source_url: str
    retrieved_at: str
    content_sha256: str
    text: str
    text_spans: tuple[HtmlTextSpan, ...]
    tables: tuple[tuple[tuple[str, ...], ...], ...]


class _VisibleHtmlParser(HTMLParser):
    _NON_RENDERED = {"script", "style", "noscript", "template"}
    _VOID_TAGS = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.suppressed_tags: list[str] = []
        self.text_parts: list[str] = []
        self.text_spans: list[HtmlTextSpan] = []
        self.tables: list[list[list[str]]] = []
        self.current_table: list[list[str]] | None = None
        self.current_row: list[str] | None = None
        self.current_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.suppressed_tags:
            if tag not in self._VOID_TAGS:
                self.suppressed_tags.append(tag)
            return
        attributes = dict(attrs)
        style = (attributes.get("style") or "").replace(" ", "").casefold()
        aria_hidden = (attributes.get("aria-hidden") or "").casefold() == "true"
        if (
            tag in self._NON_RENDERED
            or "hidden" in attributes
            or aria_hidden
            or "display:none" in style
            or "visibility:hidden" in style
        ):
            if tag not in self._VOID_TAGS:
                self.suppressed_tags.append(tag)
            return
        if tag == "table":
            self.current_table = []
        elif tag == "tr" and self.current_table is not None:
            self.current_row = []
        elif tag in {"td", "th"} and self.current_row is not None:
            self.current_cell = []

    def handle_endtag(self, tag: str) -> None:
        if self.suppressed_tags:
            if tag in self.suppressed_tags:
                del self.suppressed_tags[self.suppressed_tags.index(tag) :]
            return
        if tag in {"td", "th"} and self.current_cell is not None and self.current_row is not None:
            self.current_row.append(" ".join("".join(self.current_cell).split()))
            self.current_cell = None
        elif tag == "tr" and self.current_row is not None and self.current_table is not None:
            self.current_table.append(self.current_row)
            self.current_row = None
        elif tag == "table" and self.current_table is not None:
            self.tables.append(self.current_table)
            self.current_table = None

    def handle_data(self, data: str) -> None:
        if self.suppressed_tags:
            return
        if data.strip():
            text = data.strip()
            self.text_parts.append(text)
            line_number, column_offset = self.getpos()
            self.text_spans.append(HtmlTextSpan(text, line_number, column_offset))
        if self.current_cell is not None:
            self.current_cell.append(data)


def read_captured_html(path: Path, *, source_url: str, retrieved_at: str) -> HtmlCapture:
    """Parse a local captured HTML file. This adapter never opens a URL."""
    parsed_url = urlsplit(source_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise _source_error("Captured HTML needs an absolute HTTP(S) source URL.", path)
    try:
        retrieved = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _source_error("HTML retrieval time must be ISO-8601 UTC.", path, exc) from exc
    offset = retrieved.utcoffset()
    if offset is None or offset.total_seconds() != 0:
        raise _source_error("HTML retrieval time must use UTC.", path)
    parser = _VisibleHtmlParser()
    try:
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
    except (OSError, UnicodeError, ValueError) as exc:
        raise _source_error("Captured HTML could not be decoded or parsed.", path, exc) from exc
    return HtmlCapture(
        source_url,
        retrieved_at,
        sha256_file(path),
        " ".join(parser.text_parts),
        tuple(parser.text_spans),
        tuple(tuple(tuple(row) for row in table) for table in parser.tables),
    )


@dataclass(frozen=True)
class WorkbookCell:
    sheet: str
    coordinate: str
    formula: str | None
    displayed_value: str | None
    number_format: str


@dataclass(frozen=True)
class WorkbookCapture:
    workbook_sha256: str
    cells: tuple[WorkbookCell, ...]


def read_xlsx(path: Path) -> WorkbookCapture:
    """Read formulas and cached display values without running workbook code/macros."""
    try:
        from openpyxl import load_workbook  # type: ignore[import-untyped]
    except ImportError as exc:
        raise _source_error(
            "XLSX support requires the ingestion extra (openpyxl).", path, exc
        ) from exc
    try:
        formula_book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        value_book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:
        raise _source_error(
            "Workbook could not be read as a supported XLSX source.", path, exc
        ) from exc
    result: list[WorkbookCell] = []
    try:
        for sheet_name in formula_book.sheetnames:
            formulas = formula_book[sheet_name]
            values = value_book[sheet_name]
            for row in formulas.iter_rows():
                for cell in row:
                    formula = (
                        str(cell.value)
                        if isinstance(cell.value, str) and cell.value.startswith("=")
                        else None
                    )
                    shown = values[cell.coordinate].value
                    result.append(
                        WorkbookCell(
                            sheet_name,
                            cell.coordinate,
                            formula,
                            None if shown is None else str(shown),
                            cell.number_format,
                        )
                    )
    finally:
        formula_book.close()
        value_book.close()
    return WorkbookCapture(sha256_file(path), tuple(result))
