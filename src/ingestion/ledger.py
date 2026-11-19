"""Versioned CSV/JSON procurement ledger loader with row-level diagnostics."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from ..exceptions import ContractError, ExceptionMetadata
from ..models.enums import ExceptionCode
from ..models.ingestion import LedgerRow
from .fingerprint import sha256_file


@dataclass(frozen=True)
class LedgerRowError:
    row_number: int
    code: str
    message: str


@dataclass(frozen=True)
class LedgerLoadResult:
    rows: tuple[LedgerRow, ...]
    errors: tuple[LedgerRowError, ...]
    mapping_id: str
    mapping_version: str


def _read_mapping(path: Path) -> tuple[dict[str, tuple[str, ...]], str, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    version = payload.get("version")
    if (
        payload.get("format") != "logical-field-to-header-aliases"
        or not isinstance(version, str)
        or not re.fullmatch(r"\d+\.\d+\.\d+", version)
        or not isinstance(payload.get("mapping_id"), str)
        or not payload["mapping_id"].strip()
    ):
        raise ValueError("unsupported or unversioned ledger header map")
    fields = payload.get("fields")
    if not isinstance(fields, dict) or not fields:
        raise ValueError("ledger header map must define fields")
    allowed_fields = {
        "ledger_row_id",
        "project_id",
        "supplier_id",
        "description",
        "quantity",
        "purchase_unit",
        "purchase_date",
        "acquisition_date",
        "reporting_year",
        "currency",
        "spend_amount",
        "accounting_classification",
        "accounting_policy_reference",
        "document_ids",
    }
    if set(fields) - allowed_fields:
        unknown = sorted(set(fields) - allowed_fields)
        raise ValueError(f"unknown logical fields in header map: {unknown}")
    if any(
        not isinstance(values, list)
        or not values
        or any(not isinstance(alias, str) or not alias for alias in values)
        for values in fields.values()
    ):
        raise ValueError("every mapped field needs a nonempty list of string header aliases")
    aliases = {str(key): tuple(str(alias) for alias in values) for key, values in fields.items()}
    all_aliases = [alias for names in aliases.values() for alias in names]
    if len(all_aliases) != len(set(all_aliases)):
        raise ValueError("ledger header aliases must belong to exactly one logical field")
    return aliases, str(payload["mapping_id"]), str(payload["version"])


def _date_value(value: str, field: str) -> str | None:
    if value == "":
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO date") from exc


def _normalize_record(
    record: dict[str, Any], aliases: dict[str, tuple[str, ...]]
) -> tuple[dict[str, str], dict[str, str]]:
    raw = {str(k): "" if v is None else str(v) for k, v in record.items()}
    normalized: dict[str, str] = {}
    for logical, names in aliases.items():
        present = [name for name in names if name in record]
        if len(present) > 1:
            raise ValueError(f"multiple source columns map to {logical}: {present}")
        if present:
            normalized[logical] = (
                "" if record[present[0]] is None else str(record[present[0]]).strip()
            )
    return normalized, raw


def load_ledger(path: Path, *, mapping_path: Path) -> LedgerLoadResult:
    aliases, mapping_id, mapping_version = _read_mapping(mapping_path)
    source_sha256 = sha256_file(path)
    suffix = path.suffix.casefold()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            records = list(csv.DictReader(source))
        first_data_row = 2
    elif suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise ValueError("ledger JSON must be an array of objects")
        records = payload
        first_data_row = 1
    else:
        raise ContractError(
            ExceptionMetadata(
                ExceptionCode.PARSE_UNSUPPORTED_FORMAT,
                "Ledger format must be CSV or JSON.",
                (str(path),),
                False,
                "Export the ledger as UTF-8 CSV or a JSON array of objects.",
            )
        )
    rows: list[LedgerRow] = []
    errors: list[LedgerRowError] = []
    seen: set[str] = set()
    required = (
        "ledger_row_id",
        "project_id",
        "description",
        "quantity",
        "purchase_unit",
        "reporting_year",
    )
    for index, record in enumerate(records):
        row_number = first_data_row + index
        try:
            values, raw = _normalize_record(record, aliases)
            missing = [field for field in required if not values.get(field)]
            if missing:
                raise ValueError(f"missing required fields: {', '.join(missing)}")
            row_id = values["ledger_row_id"]
            if row_id in seen:
                errors.append(
                    LedgerRowError(
                        row_number,
                        ExceptionCode.LEDGER_DUPLICATE_ID.value,
                        f"duplicate ledger_row_id {row_id}",
                    )
                )
                continue
            quantity_raw = values["quantity"]
            quantity = Decimal(quantity_raw)
            if not quantity.is_finite():
                raise ValueError("quantity must be finite")
            if not values["purchase_unit"]:
                raise ValueError("purchase_unit must be a nonempty string")
            if not re.fullmatch(r"\d{4}", values["reporting_year"]):
                raise ValueError("reporting_year must be a four-digit year")
            reporting_year = int(values["reporting_year"])
            if not 1900 <= reporting_year <= 9999:
                raise ValueError("reporting_year must be between 1900 and 9999")
            currency = values.get("currency") or None
            if currency is not None and not re.fullmatch(r"[A-Z]{3}", currency):
                raise ValueError("currency must be an uppercase ISO 4217 code")
            if currency is not None:
                try:
                    import pycountry
                except ImportError as exc:
                    raise ValueError(
                        "ISO currency validation requires pycountry; install project dependencies"
                    ) from exc
                if pycountry.currencies.get(alpha_3=currency) is None:
                    raise ValueError(f"currency is not a recognized ISO 4217 code: {currency}")
            spend_raw = values.get("spend_amount") or None
            if spend_raw is not None:
                spend = Decimal(spend_raw)
                if not spend.is_finite():
                    raise ValueError("spend_amount must be finite")
            document_ids = tuple(
                value.strip()
                for value in values.get("document_ids", "").split(",")
                if value.strip()
            )
            ledger = LedgerRow(
                ledger_row_id=row_id,
                project_id=values["project_id"],
                supplier_id=values.get("supplier_id") or None,
                description=values["description"],
                quantity_raw=quantity_raw,
                quantity=quantity,
                purchase_unit_raw=values["purchase_unit"],
                purchase_date=_date_value(values.get("purchase_date", ""), "purchase_date"),
                acquisition_date=_date_value(
                    values.get("acquisition_date", ""), "acquisition_date"
                ),
                reporting_year=reporting_year,
                currency=currency,
                spend_amount_raw=spend_raw,
                accounting_classification=values.get("accounting_classification") or None,
                accounting_policy_reference=values.get("accounting_policy_reference") or None,
                document_ids=document_ids,
                source_file=str(path),
                source_file_sha256=source_sha256,
                source_row_number=row_number,
                source_citation_id=f"ledger:{source_sha256}:row:{row_number}",
                raw_values=raw,
            )
            rows.append(ledger)
            seen.add(row_id)
        except (ValueError, InvalidOperation) as exc:
            errors.append(
                LedgerRowError(row_number, ExceptionCode.LEDGER_ROW_INVALID.value, str(exc))
            )
    if sha256_file(path) != source_sha256:
        raise ContractError(
            ExceptionMetadata(
                ExceptionCode.SOURCE_CHANGED,
                "Ledger bytes changed while being loaded.",
                (str(path),),
                True,
                "Retry import from a stable ledger file.",
            )
        )
    return LedgerLoadResult(tuple(rows), tuple(errors), mapping_id, mapping_version)
