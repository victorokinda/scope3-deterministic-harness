from pathlib import Path

from src.ingestion.ledger import load_ledger


def test_ledger_rows_preserve_raw_values_and_report_row_errors(tmp_path: Path) -> None:
    path = tmp_path / "ledger.csv"
    path.write_text(
        "Ledger ID,Project,Description,Qty,Unit,Year\n"
        "r1,p,Steel,2.50,kg,2025\nr2,p,Bad,NaN,kg,2025\n",
        encoding="utf-8",
    )
    result = load_ledger(path, mapping_path=Path("specs/contracts/ledger_header_map.v1.json"))
    assert len(result.rows) == 1
    assert result.rows[0].quantity_raw == "2.50"
    assert result.rows[0].source_row_number == 2
    assert result.errors[0].row_number == 3


def test_duplicate_ledger_ids_are_row_addressable(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    path.write_text(
        '[{"ledger_row_id":"r","project_id":"p","description":"x","quantity":"1","purchase_unit":"kg","reporting_year":2025},{"ledger_row_id":"r","project_id":"p","description":"y","quantity":"1","purchase_unit":"kg","reporting_year":2025}]',
        encoding="utf-8",
    )
    result = load_ledger(path, mapping_path=Path("specs/contracts/ledger_header_map.v1.json"))
    assert len(result.rows) == 1
    assert result.errors[0].code == "LEDGER_DUPLICATE_ID"


def test_ledger_rejects_unrecognized_currency(tmp_path: Path) -> None:
    path = tmp_path / "currency.csv"
    path.write_text(
        "ledger_row_id,project_id,description,quantity,purchase_unit,reporting_year,currency\n"
        "r,p,Item,1,piece,2025,ZZZ\n",
        encoding="utf-8",
    )
    result = load_ledger(path, mapping_path=Path("specs/contracts/ledger_header_map.v1.json"))
    assert result.rows == ()
    assert "not a recognized ISO 4217" in result.errors[0].message
