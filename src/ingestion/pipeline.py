"""Versioned DB-backed document ingestion (Docling / PyMuPDF / HTML / XLSX) + chart VLM fallback."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol
from uuid import NAMESPACE_URL, uuid5

from ..store.db import HarnessDB
from .fingerprint import sha256_file
from .parsers import DoclingParser, ParsedDocument, PyMuPDFParser
from .sources import read_captured_html, read_xlsx

SUPPORTED_DOC_SUFFIXES = {
    ".pdf": "application/pdf",
    ".html": "text/html",
    ".htm": "text/html",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
CHART_CUES = re.compile(
    r"\b(pie\s*chart|bar\s*chart|chart|figure\s*\d|breakdown|lifecycle\s*stage|%\s*of\s*total)\b",
    re.IGNORECASE,
)


class ChartReader(Protocol):
    def read_chart_page(
        self, *, page_number: int, png_bytes: bytes, page_text: str
    ) -> dict[str, Any]: ...


class OpenAIVisionChartReader:
    """Multimodal VLM reader triggered ONLY on PDF pages with detected charts/figures."""

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        env_file: Path | str = ".env",
    ) -> None:
        from ..config import resolve_model_for_role

        profile = resolve_model_for_role(
            "vision", model_id=model, endpoint=base_url, env_file=env_file
        )
        self.model = model or profile.model_id
        self.api_key = api_key or (
            profile.api_key.get_secret_value() if profile.api_key is not None else None
        )
        self.base_url = base_url if base_url is not None else profile.endpoint

    def read_chart_page(
        self, *, page_number: int, png_bytes: bytes, page_text: str
    ) -> dict[str, Any]:
        if not self.api_key:
            return {
                "page_number": page_number,
                "status": "skipped_no_api_key",
                "charts": [],
                "note": "Chart/figure detected on page; configure a vision API key or review in HITL.",
            }
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        b64 = base64.b64encode(png_bytes).decode("ascii")
        prompt = (
            "Extract all pie charts and bar charts on this EPD/PCF/PER page as strict JSON with keys: "
            "{'charts': [{'chart_type': 'pie'|'bar'|'other', 'title': str, 'unit': str, "
            "'series': [{'label': str, 'value': str, 'percentage': str|null}]}]}. "
            "Do NOT calculate or sum values; transcribe only what is visually shown."
        )
        response = client.chat.completions.create(
            model=self.model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    ],
                }
            ],
        )
        content = response.choices[0].message.content or "{}"
        parsed = json.loads(content)
        return {
            "page_number": page_number,
            "status": "extracted",
            "model": self.model,
            "charts": parsed.get("charts", []),
        }


@dataclass(frozen=True)
class IngestOutcome:
    document_id: str
    filename: str
    sha256: str
    category: str
    parser_name: str
    cached: bool
    page_count: int
    table_count: int
    chart_pages: tuple[int, ...]
    error: str | None = None


def infer_document_category(filename: str, text_sample: str) -> str:
    combined = f"{filename} {text_sample[:3000]}".casefold()
    it_terms = (
        "pcf",
        "product carbon footprint",
        "product environmental report",
        "-per.pdf",
        "apple",
        "macbook",
        "dell",
        "inspiron",
        "latitude",
        "lenovo",
        "thinkpad",
        "thinksystem",
        "thinkcentre",
        "ideapad",
        "ideacentre",
        "hp ",
        "cisco",
        "server",
        "laptop",
        "monitor",
        "workstation",
        "storage",
        "switch",
        "paia",
    )
    epd_terms = (
        "en 15804",
        "iso 14025",
        "epd",
        "environmental product declaration",
        "a1-a3",
        "concrete",
        "steel",
        "cement",
        "insulation",
        "rebar",
    )
    it_hits = sum(1 for t in it_terms if t in combined)
    epd_hits = sum(1 for t in epd_terms if t in combined)
    if it_hits > epd_hits:
        return "it_equipment_pcf"
    if epd_hits > 0:
        return "construction_epd"
    return "construction_epd"


def detect_and_read_charts(
    pdf_path: Path,
    *,
    enable_vlm: bool = False,
    chart_reader: ChartReader | None = None,
) -> tuple[list[int], list[dict[str, Any]]]:
    """Detect pages with embedded chart visuals/cues; invoke VLM only on those pages when enabled."""
    import pymupdf

    chart_pages: list[int] = []
    findings: list[dict[str, Any]] = []
    reader = chart_reader or (OpenAIVisionChartReader() if enable_vlm else None)

    with pymupdf.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            has_images = len(page.get_images(full=False)) > 0
            has_drawings = len(page.get_drawings()) > 25
            has_cue = bool(CHART_CUES.search(text))
            if (has_images or has_drawings) and has_cue:
                chart_pages.append(idx)
                if reader is not None:
                    pix = page.get_pixmap(dpi=150)
                    finding = reader.read_chart_page(
                        page_number=idx, png_bytes=pix.tobytes("png"), page_text=text
                    )
                    findings.append(finding)
                else:
                    findings.append(
                        {
                            "page_number": idx,
                            "status": "detected_not_extracted",
                            "charts": [],
                            "note": "Chart cues detected; enable Chart VLM fallback or verify in HITL.",
                        }
                    )
    return chart_pages, findings


def ingest_file_to_db(
    path: Path,
    db: HarnessDB,
    *,
    parser_choice: str = "pymupdf",
    category_override: str | None = None,
    enable_chart_vlm: bool = False,
    chart_reader: ChartReader | None = None,
) -> IngestOutcome:
    """Ingest one EPD/PCF/PER document into SQLite; skip re-parsing on SHA-256 + parser hit."""
    suffix = path.suffix.casefold()
    if suffix not in SUPPORTED_DOC_SUFFIXES:
        return IngestOutcome(
            document_id="",
            filename=path.name,
            sha256="",
            category="unknown",
            parser_name=parser_choice,
            cached=False,
            page_count=0,
            table_count=0,
            chart_pages=(),
            error=f"Unsupported file type: {suffix}",
        )

    digest = sha256_file(path)
    doc_id = str(uuid5(NAMESPACE_URL, f"scope3-doc:{digest}"))
    media_type = SUPPORTED_DOC_SUFFIXES[suffix]

    # Fast single-row cache check in SQLite before touching heavy parsers
    existing = db.find_cached_document(digest, parser_choice if suffix == ".pdf" else None)
    if existing is not None:
        parsed = existing["parsed"]
        pages = parsed.get("pages", [])
        tables = sum(len(p.get("tables", [])) for p in pages)
        c_pages = tuple(
            int(c["page_number"]) for c in existing.get("chart_findings", []) if "page_number" in c
        )
        return IngestOutcome(
            document_id=existing["document_id"],
            filename=existing["filename"],
            sha256=digest,
            category=existing["category"],
            parser_name=existing["parser_name"],
            cached=True,
            page_count=len(pages),
            table_count=tables,
            chart_pages=c_pages,
        )

    chart_pages: list[int] = []
    chart_findings: list[dict[str, Any]] = []
    text_sample = ""

    if suffix == ".pdf":
        parser_name = parser_choice
        if parser_choice == "docling":
            try:
                parsed_doc: ParsedDocument = DoclingParser().parse(
                    path, document_id=doc_id, document_sha256=digest
                )
            except Exception:
                # Graceful fallback to PyMuPDF if Docling fails on a specific file
                parsed_doc = PyMuPDFParser().parse(path, document_id=doc_id, document_sha256=digest)
                parser_name = "pymupdf_fallback"
        else:
            parsed_doc = PyMuPDFParser().parse(path, document_id=doc_id, document_sha256=digest)
        parsed_payload = parsed_doc.to_dict()
        parser_version = parsed_doc.parser_version
        text_sample = " ".join(b.text for p in parsed_doc.pages[:3] for b in p.blocks)
        chart_pages, chart_findings = detect_and_read_charts(
            path, enable_vlm=enable_chart_vlm, chart_reader=chart_reader
        )
    elif suffix in {".html", ".htm"}:
        capture = read_captured_html(path, source_url=f"file://{path.resolve()}")
        parsed_payload = {"capture": asdict(capture), "pages": []}
        parser_name = "html_capture"
        parser_version = "1.0"
        text_sample = capture.text[:3000]
    else:
        wb = read_xlsx(path)
        parsed_payload = {"capture": asdict(wb), "pages": []}
        parser_name = "openpyxl_capture"
        parser_version = "1.0"
        text_sample = " ".join(str(c.displayed_value or "") for c in wb.cells[:200])

    category = category_override or infer_document_category(path.name, text_sample)
    provenance = {
        "source_path": str(path.resolve()),
        "sha256": digest,
        "parser_name": parser_name,
        "parser_version": parser_version,
        "chart_pages_detected": chart_pages,
    }
    saved, created = db.upsert_document(
        document_id=doc_id,
        sha256=digest,
        filename=path.name,
        source_path=str(path.resolve()),
        media_type=media_type,
        category=category,
        parser_name=parser_name,
        parser_version=parser_version,
        parsed=parsed_payload,
        chart_findings=chart_findings,
        provenance=provenance,
    )
    pages = saved["parsed"].get("pages", [])
    tables = sum(len(p.get("tables", [])) for p in pages)
    return IngestOutcome(
        document_id=saved["document_id"],
        filename=saved["filename"],
        sha256=digest,
        category=saved["category"],
        parser_name=saved["parser_name"],
        cached=not created,
        page_count=len(pages),
        table_count=tables,
        chart_pages=tuple(chart_pages),
    )


def ingest_folder_to_db(
    folder: Path,
    db: HarnessDB,
    *,
    parser_choice: str = "pymupdf",
    enable_chart_vlm: bool = False,
    chart_reader: ChartReader | None = None,
) -> list[IngestOutcome]:
    """Recursively ingest all supported EPD/PCF/PER files from a folder into SQLite."""
    if not folder.is_dir():
        raise FileNotFoundError(f"Folder not found: {folder}")
    outcomes: list[IngestOutcome] = []
    for path in sorted(folder.rglob("*"), key=lambda p: p.as_posix().casefold()):
        if not path.is_file() or path.suffix.casefold() not in SUPPORTED_DOC_SUFFIXES:
            continue
        try:
            outcomes.append(
                ingest_file_to_db(
                    path,
                    db,
                    parser_choice=parser_choice,
                    enable_chart_vlm=enable_chart_vlm,
                    chart_reader=chart_reader,
                )
            )
        except Exception as exc:
            outcomes.append(
                IngestOutcome(
                    document_id="",
                    filename=path.name,
                    sha256="",
                    category="unknown",
                    parser_name=parser_choice,
                    cached=False,
                    page_count=0,
                    table_count=0,
                    chart_pages=(),
                    error=str(exc),
                )
            )
    return outcomes
