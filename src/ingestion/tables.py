"""Conservative cross-page table continuation checks."""

from dataclasses import dataclass

from ..exceptions import ContractError, ExceptionMetadata
from ..models.enums import ExceptionCode
from .parsers import LayoutTable


@dataclass(frozen=True)
class TableStitchResult:
    tables: tuple[LayoutTable, ...]
    warnings: tuple[str, ...] = ()


def _column_count(table: LayoutTable) -> int:
    return max((cell.column_index + cell.column_span for cell in table.cells), default=0)


def _header_signature(table: LayoutTable) -> tuple[str, ...]:
    return tuple(
        " ".join(cell.strip().casefold().split()) for row in table.header_rows for cell in row
    )


def stitch_page_tables(first: LayoutTable, second: LayoutTable) -> TableStitchResult:
    same_cols = _column_count(first) > 0 and _column_count(first) == _column_count(second)
    first_header, second_header = _header_signature(first), _header_signature(second)
    repeat_header = bool(first_header and second_header and first_header == second_header)
    if not same_cols or not repeat_header:
        warning = "TABLE_CONTINUATION_AMBIGUOUS"
        return TableStitchResult((first, second), (warning,))
    # A same-column continuation is represented as one table with stable source cell IDs.
    stitched = LayoutTable(
        f"{first.table_id}+{second.table_id}",
        first.page_number,
        first.cells + second.cells,
        first.header_rows,
        first.bbox,
        min((v for v in (first.confidence, second.confidence) if v is not None), default=None),
    )
    return TableStitchResult((stitched,))


def require_unambiguous_stitch(first: LayoutTable, second: LayoutTable) -> LayoutTable:
    result = stitch_page_tables(first, second)
    if result.warnings:
        raise ContractError(
            ExceptionMetadata(
                ExceptionCode.TABLE_CONTINUATION_AMBIGUOUS,
                "Cross-page table headers or column structure do not establish a continuation.",
                (first.table_id, second.table_id),
                False,
                "Review the tables; retain them separately unless continuation is evidenced.",
            )
        )
    return result.tables[0]
