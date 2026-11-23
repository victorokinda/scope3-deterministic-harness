"""Tests for Watershed-Climate/PCFBench Task 7 fetcher, leakage guard, CLI, and Tab 1 UI."""

from __future__ import annotations

import json
from pathlib import Path

from src.cli import app
from src.evaluation.pcfbench import (
    PCFBENCH_TASK7_URL,
    extract_pdf_url_from_environdec_html,
    fetch_pcfbench_task7,
    load_fetch_manifest,
    map_category_to_skill,
    public_case_view,
)
from streamlit.testing.v1 import AppTest
from typer.testing import CliRunner

SAMPLE_ROWS = [
    {
        "id": "aaa111112222333344445555",
        "input": {
            "source_url": "https://environdec.com/library/epd11159",
            "product_name": "Laminated Coated Windshield",
            "description": "Automotive coated glass",
            "quantity_unit": "kilogram",
        },
        "expected_output": {"kgco2e": 1.75},
        "metadata": {"product_category": "Vehicles & transport equipment"},
    },
    {
        "id": "bbb111112222333344445555",
        "input": {
            "source_url": "https://environdec.com/library/epd7871",
            "product_name": "PET resin",
            "description": "PET pellets",
            "quantity_unit": "kilogram",
        },
        "expected_output": {"kgco2e": 2.363},
        "metadata": {"product_category": "Paper and plastic products"},
    },
    {
        "id": "ccc111112222333344445555",
        "input": {
            "source_url": "https://environdec.com/library/epd5451",
            "product_name": "Beef tomato",
            "description": "Hydroponic tomato",
            "quantity_unit": "kilogram",
        },
        "expected_output": {"kgco2e": 0.201},
        "metadata": {"product_category": "Food & beverages"},
    },
]

FAKE_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n" + (b"0" * 120)


def _mock_http(url: str, _timeout: float) -> tuple[bytes, str]:
    if url == PCFBENCH_TASK7_URL:
        payload = "\n".join(json.dumps(r) for r in SAMPLE_ROWS).encode("utf-8")
        return payload, "text/plain"
    if "epd11159" in url:
        html = (
            '<html><a href="https://api.prod.environdec.com/api/v1/EPDLibrary/Files/EPDs/'
            'f49a9713-6905-4dbd-be9e-08dbca6d93f2/Documents">Download</a></html>'
        )
        return html.encode("utf-8"), "text/html"
    if "epd7871" in url:
        return b"<html>No PDF link available on archived page</html>", "text/html"
    if "epd5451" in url:
        html = (
            '<html><script>{"doc":"https:\\/\\/api.prod.environdec.com\\/api\\/v1\\/EPDLibrary'
            '\\/Files\\/EPDs\\/835b714f-9a5a-4064-f64f-08d9d71f1b23\\/Documents"}</script></html>'
        )
        return html.encode("utf-8"), "text/html"
    if "EPDLibrary/Files/EPDs/" in url:
        return FAKE_PDF, "application/pdf"
    raise RuntimeError(f"Unexpected URL: {url}")


def test_environdec_html_url_extraction_and_category_mapping() -> None:
    escaped = (
        '{"url":"https:\\/\\/api.prod.environdec.com\\/api\\/v1\\/EPDLibrary\\/Files\\/EPDs\\/'
        'f49a9713-6905-4dbd-be9e-08dbca6d93f2\\/Documents"}'
    )
    assert extract_pdf_url_from_environdec_html(escaped) == (
        "https://api.prod.environdec.com/api/v1/EPDLibrary/Files/EPDs/"
        "f49a9713-6905-4dbd-be9e-08dbca6d93f2/Documents"
    )
    assert map_category_to_skill("Food & beverages") == "food_beverages"
    assert map_category_to_skill("Vehicles & transport equipment") == "general_epd"


def test_fetch_pcfbench_is_resumable_and_strips_expected_output_in_public_view(
    tmp_path: Path,
) -> None:
    messages: list[str] = []
    first = fetch_pcfbench_task7(
        tmp_path / "pcf",
        http_get=_mock_http,
        on_progress=lambda msg, _pct: messages.append(msg),
    )
    assert first.total_rows == 3
    assert first.downloaded == 2
    assert first.cached == 0
    assert first.unavailable == 1
    assert first.errors == 0
    assert messages

    # Second run reuses downloaded PDFs without hitting network for them
    second = fetch_pcfbench_task7(tmp_path / "pcf", http_get=_mock_http)
    assert second.downloaded == 0
    assert second.cached == 2
    assert second.unavailable == 1

    manifest = load_fetch_manifest(tmp_path / "pcf")
    assert manifest is not None
    assert len(manifest["items"]) == 3
    for item in manifest["items"]:
        view = public_case_view(item)
        assert "expected_output" not in view
        assert "kgco2e" not in json.dumps(view)


def test_cli_pcfbench_help_and_tab1_optimization_ui(tmp_path: Path) -> None:
    res = CliRunner().invoke(app, ["pcfbench", "--help"])
    assert res.exit_code == 0
    assert "fetch" in res.stdout

    at = AppTest.from_file(str(Path("src/ui/app.py").resolve()), default_timeout=15)
    at.session_state["db_path"] = str(tmp_path / "ui.db")
    at.session_state["run_mode"] = "optimization"
    at.session_state["pcfbench_dir"] = str(tmp_path / "pcf")
    at.run()
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "Evaluation & optimization (PCFBench Task 7)" in md
