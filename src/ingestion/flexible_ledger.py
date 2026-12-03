"""Flexible procurement ledger ingestion supporting CSV, JSON, and XLSX with provenance."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .fingerprint import sha256_file

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "item_id": ("item_id", "ledger_row_id", "row_id", "line_id", "po_line", "id", "sku"),
    "description": (
        "description",
        "product_reference",
        "item_description",
        "product",
        "product_name",
        "material",
        "line_description",
        "name",
    ),
    "supplier": ("supplier", "supplier_name", "vendor", "supplier_id", "manufacturer"),
    "purchase_date": (
        "purchase_date",
        "purchase_year",
        "date",
        "order_date",
        "invoice_date",
        "acquisition_date",
    ),
    "quantity": ("quantity", "qty", "purchased_quantity", "volume", "amount_physical"),
    "unit": ("unit", "purchase_unit", "uom", "unit_of_measure", "physical_unit"),
    "unit_price": ("unit_price", "price_per_unit", "unit_cost"),
    "total_price": (
        "total_price",
        "spend_amount",
        "spend",
        "total_spend",
        "total_cost",
        "extended_price",
        "amount",
    ),
    "currency": ("currency", "curr", "currency_code"),
    "eeio_sector": ("eeio_sector", "sector", "naics", "eeio_code", "spend_category"),
    "linked_document_id": (
        "linked_document_id",
        "candidate_id",
        "document_id",
        "document_ids",
        "epd_id",
        "pcf_id",
        "epd_file",
        "document",
    ),
}


@dataclass(frozen=True)
class FlexibleLedgerResult:
    items: list[dict[str, Any]]
    warnings: list[str]
    detected_columns: list[str]
    column_mapping: dict[str, str | None]
    source_sha256: str


def _parse_decimal(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    text = str(raw).strip().replace(",", "").replace("$", "").replace("€", "").replace("£", "")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _read_raw_records(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    suffix = path.suffix.casefold()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = list(reader.fieldnames or [])
            return [dict(row) for row in reader], headers
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
            payload = payload["rows"]
        if not isinstance(payload, list):
            raise ValueError("Ledger JSON must be a list of row objects")
        headers = list(dict.fromkeys(k for row in payload if isinstance(row, dict) for k in row))
        return [dict(r) for r in payload if isinstance(r, dict)], headers
    if suffix in {".xlsx", ".xls"}:
        from openpyxl import load_workbook

        wb = load_workbook(path, data_only=True, read_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        first = next(rows_iter, None)
        if not first:
            return [], []
        headers = [
            str(cell).strip() if cell is not None else f"col_{i}" for i, cell in enumerate(first)
        ]
        records = []
        for row_vals in rows_iter:
            if not any(v is not None and str(v).strip() != "" for v in row_vals):
                continue
            records.append(
                {
                    headers[i]: ("" if i >= len(row_vals) or row_vals[i] is None else row_vals[i])
                    for i in range(len(headers))
                }
            )
        return records, headers
    raise ValueError(f"Unsupported ledger format: {suffix}. Use CSV, JSON, or XLSX.")


def detect_column_mapping(headers: list[str]) -> dict[str, str | None]:
    normalized = {h.strip().casefold().replace(" ", "_").replace("-", "_"): h for h in headers}
    mapping: dict[str, str | None] = {}
    for logical, aliases in FIELD_ALIASES.items():
        found: str | None = None
        for alias in aliases:
            if alias in normalized:
                found = normalized[alias]
                break
        mapping[logical] = found
    return mapping


def load_flexible_ledger(
    path: Path,
    *,
    column_overrides: dict[str, str | None] | None = None,
) -> FlexibleLedgerResult:
    """Load CSV, JSON, or XLSX procurement ledger with automatic alias detection & provenance."""
    source_sha = sha256_file(path)
    records, headers = _read_raw_records(path)
    mapping = detect_column_mapping(headers)
    if column_overrides:
        for logical, col in column_overrides.items():
            if logical in mapping:
                mapping[logical] = col or None

    items: list[dict[str, Any]] = []
    warnings: list[str] = []

    def _get(rec: dict[str, Any], logical: str) -> str | None:
        col = mapping.get(logical)
        if not col or col not in rec:
            return None
        val = rec[col]
        if val is None:
            return None
        text = str(val).strip()
        return text if text != "" else None

    for idx, rec in enumerate(records, start=1):
        item_id = _get(rec, "item_id") or f"row-{idx}"
        description = _get(rec, "description") or f"Unnamed item {idx}"
        qty = _parse_decimal(_get(rec, "quantity"))
        unit_price = _parse_decimal(_get(rec, "unit_price"))
        total_price = _parse_decimal(_get(rec, "total_price"))
        if total_price is None and qty is not None and unit_price is not None:
            total_price = qty * unit_price
        if qty is None and total_price is None:
            warnings.append(
                f"Row {idx} ({item_id}): missing both physical quantity and spend amount"
            )
        linked = _get(rec, "linked_document_id")
        if linked and ";" in linked:
            linked = linked.split(";", 1)[0].strip()
        items.append(
            {
                "item_id": item_id,
                "source_file": path.name,
                "row_number": idx,
                "description": description,
                "supplier": _get(rec, "supplier"),
                "purchase_date": _get(rec, "purchase_date"),
                "quantity": str(qty) if qty is not None else None,
                "unit": _get(rec, "unit"),
                "unit_price": str(unit_price) if unit_price is not None else None,
                "total_price": str(total_price) if total_price is not None else None,
                "currency": (_get(rec, "currency") or "USD").upper(),
                "eeio_sector": _get(rec, "eeio_sector"),
                "linked_document_id": linked,
                "raw": {str(k): "" if v is None else str(v) for k, v in rec.items()},
                "provenance": {
                    "source_file": str(path),
                    "source_sha256": source_sha,
                    "row_number": idx,
                    "column_mapping": mapping,
                    "derived_total_price": (
                        _get(rec, "total_price") is None and total_price is not None
                    ),
                },
            }
        )
    return FlexibleLedgerResult(
        items=items,
        warnings=warnings,
        detected_columns=headers,
        column_mapping=mapping,
        source_sha256=source_sha,
    )
