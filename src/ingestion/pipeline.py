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
from .parsers import DoclingParser, LayoutTable, ParsedDocument, PyMuPDFParser, TableCell
from .sources import read_captured_html, read_xlsx

SUPPORTED_DOC_SUFFIXES = {
    ".pdf": "application/pdf",
    ".html": "text/html",
    ".htm": "text/html",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
CHART_CUES = re.compile(
    r"\b(pie\s*chart|bar\s*chart|chart|figure\s*\d|breakdown|lifecycle\s*stage|"
    r"life\s*cycle\s*detail|%\s*of\s*total|product\s*carbon\s*and\s*material\s*footprint|"
    r"carbon\s*footprint\s*breakdown)\b",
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

        client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=90.0)
        b64 = base64.b64encode(png_bytes).decode("ascii")
        prompt = (
            "Extract ALL pie charts, donut charts, and bar charts on this EPD/PCF/PER page as strict JSON: "
            '{"charts": [{"chart_type": "pie"|"bar"|"other", "title": str, "unit": str, '
            '"series": [{"label": str, "value": str, "percentage": str|null}]}]}. '
            "Look carefully for small or low-contrast pie charts with callout labels or legends "
            "(such as 'Life Cycle Detail by Component & Life Stage'). "
            "Do NOT calculate or sum values; transcribe every slice label and percentage/value visually shown. "
            'If truly no chart with numeric values/percentages is present, return {"charts": []}.'
        )
        msg_payload: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }
        ]
        try:
            response = client.chat.completions.create(
                model=self.model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=msg_payload,  # type: ignore[arg-type]
            )
        except Exception as exc:
            if "response_format" in str(exc).casefold() or "json_object" in str(exc).casefold():
                response = client.chat.completions.create(
                    model=self.model,
                    temperature=0,
                    messages=msg_payload,  # type: ignore[arg-type]
                )
            else:
                return {
                    "page_number": page_number,
                    "status": "vlm_error",
                    "model": self.model,
                    "charts": [],
                    "note": f"Chart VLM error: {exc}",
                }
        content = _strip_json_fences(response.choices[0].message.content or "{}")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            return {
                "page_number": page_number,
                "status": "vlm_parse_error",
                "model": self.model,
                "charts": [],
                "note": f"Chart VLM returned invalid JSON: {exc}",
            }
        return {
            "page_number": page_number,
            "status": "extracted",
            "model": self.model,
            "charts": parsed.get("charts", []),
        }


_GWP_TEXT_RE = re.compile(
    r"(gwp|global\s*warming|climate\s*change|calentamiento\s*global|"
    r"kg\s*co\s*2|co2\s*eq|co₂\s*eq)",
    re.IGNORECASE,
)
_NUMERIC_TOKEN_RE = re.compile(r"[+-]?\d+[.,]\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]\d+")
_IMAGE_RESULTS_CUE_RE = re.compile(
    r"(impatt|impact|result|risultat|gwp|climate|global\s*warming|table|tab\.|"
    r"environmental|ambient|lca|carbon|fossil|upstream|core)",
    re.IGNORECASE,
)


_STAGE_TEXT_RE = re.compile(r"\b(upstream|core|a1[\s\-–—]*a3|a1|a3|total)\b", re.IGNORECASE)
_SCI_NOTATION_RE = re.compile(r"[+-]?\d+[.,]\d+[eE][+-]?\d+")


def needs_vision_table_fallback(parsed: ParsedDocument) -> bool:
    """Return True when parsed text/tables lack any real GWP impact table (e.g. raster image tables)."""
    derived_by_page: dict[int, list[LayoutTable]] = {}
    for dt in parsed.derived_tables:
        derived_by_page.setdefault(int(dt.page_number), []).append(dt)

    for page in parsed.pages:
        page_tables = [*page.tables, *derived_by_page.get(page.page_number, [])]
        # 1. Any parsed table mentioning GWP/climate/fossil with >=2 numeric cells satisfies text extraction
        for tbl in page_tables:
            tbl_text = " ".join(c.text for c in tbl.cells)
            if (_GWP_TEXT_RE.search(tbl_text) or "fossil" in tbl_text.casefold()) and len(
                _NUMERIC_TOKEN_RE.findall(tbl_text)
            ) >= 2:
                return False
        # 2. Or a table-free text block layout containing GWP + stage + >=6 decimals (or >=3 sci-notation)
        text = "\n".join(b.text for b in page.blocks)
        if _GWP_TEXT_RE.search(text) and _STAGE_TEXT_RE.search(text):
            if (
                len(_SCI_NOTATION_RE.findall(text)) >= 3
                or len(_NUMERIC_TOKEN_RE.findall(text)) >= 8
            ):
                return False
    return True


def _strip_json_fences(raw_text: str) -> str:
    txt = raw_text.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    return txt.strip()


def transcribe_image_tables_with_vlm(
    pdf_path: Path,
    parsed: ParsedDocument,
    *,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    env_file: Path | str = ".env",
    max_pages: int = 3,
) -> tuple[LayoutTable, ...]:
    """Selective Option-E VLM fallback: transcribe embedded raster GWP tables into LayoutTables."""
    import pymupdf
    from openai import OpenAI

    from ..config import resolve_model_for_role

    profile = resolve_model_for_role("vision", model_id=model, endpoint=base_url, env_file=env_file)
    resolved_key = api_key or (
        profile.api_key.get_secret_value() if profile.api_key is not None else None
    )
    resolved_url = base_url if base_url is not None else profile.endpoint
    resolved_model = model or profile.model_id
    if not resolved_key:
        return ()

    candidates: list[tuple[int, int]] = []
    with pymupdf.open(pdf_path) as doc:
        for pno, page in enumerate(doc, start=1):
            if pno < 2:
                continue
            n_imgs = len(page.get_images(full=False))
            if n_imgs == 0:
                continue
            txt = page.get_text("text") or ""
            cues = len(_IMAGE_RESULTS_CUE_RE.findall(txt))
            low_text_bonus = 6 if len(txt.strip()) < 900 else (3 if len(txt.strip()) < 1500 else 0)
            score = cues * 4 + low_text_bonus + min(n_imgs, 4)
            if cues > 0 or len(txt.strip()) < 500:
                candidates.append((score, pno))

        if not candidates:
            return ()

        # For fully scanned PDFs (all pages near-zero text), prioritize mid/late pages (4..N) where EPD impact tables live
        if all(score <= 10 for score, _ in candidates) and len(candidates) > max_pages:
            scanned_pages = [pno for _, pno in candidates]
            late = [p for p in scanned_pages if p >= 4]
            early = [p for p in scanned_pages if p < 4]
            target_pages = (late + early)[:max_pages]
        else:
            target_pages = [pno for _, pno in sorted(candidates, reverse=True)[:max_pages]]
        client = OpenAI(api_key=resolved_key, base_url=resolved_url, timeout=90.0)
        prompt = (
            "Transcribe any Environmental Impact / LCA / GWP results table(s) shown in this EPD page image "
            "as strict JSON with schema: "
            '{"tables": [{"title": str, "headers": [str, ...], "rows": [[str, ...], ...]}]}. '
            "Preserve ALL numbers, scientific notation, decimal commas or dots, units, and stage column headers "
            "(Upstream, Core, Downstream, A1, A2, A3, A1-A3, Total) VERBATIM as printed. "
            "Do NOT sum, round, or convert any values. "
            'If this page contains no environmental impact or GWP table, return {"tables": []}.'
        )
        derived: list[LayoutTable] = []
        for pno in sorted(target_pages):
            pix = doc[pno - 1].get_pixmap(dpi=150)
            b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
            try:
                response = client.chat.completions.create(
                    model=resolved_model,
                    temperature=0,
                    response_format={"type": "json_object"},
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                                },
                            ],
                        }
                    ],
                )
                content = _strip_json_fences(response.choices[0].message.content or "{}")
                payload = json.loads(content)
            except Exception:
                continue
            for t_idx, tbl in enumerate(payload.get("tables", []), start=1):
                headers = [str(h) for h in (tbl.get("headers") or [])]
                rows = tbl.get("rows") or []
                if not rows and not headers:
                    continue
                all_rows: list[list[str]] = []
                if headers:
                    all_rows.append(headers)
                for r in rows:
                    if isinstance(r, list):
                        all_rows.append([str(c) for c in r])
                cells: list[TableCell] = []
                for r_idx, row_vals in enumerate(all_rows):
                    for c_idx, val in enumerate(row_vals):
                        cells.append(
                            TableCell(
                                cell_id=f"vlm-p{pno}-t{t_idx}-r{r_idx}-c{c_idx}",
                                text=val,
                                row_index=r_idx,
                                column_index=c_idx,
                            )
                        )
                if cells:
                    derived.append(
                        LayoutTable(
                            table_id=f"vlm-p{pno}-t{t_idx}",
                            page_number=pno,
                            cells=tuple(cells),
                            header_rows=(tuple(headers),) if headers else (),
                        )
                    )
        return tuple(derived)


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


def infer_document_category_with_margin(filename: str, text_sample: str) -> tuple[str, int]:
    """Return (heuristic_category, keyword_margin) so callers know when a fallback router is helpful."""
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
    margin = abs(it_hits - epd_hits)
    if it_hits > epd_hits:
        return "it_equipment_pcf", margin
    if epd_hits > 0:
        return "construction_epd", margin
    return "construction_epd", 0


def infer_document_category(filename: str, text_sample: str) -> str:
    category, _margin = infer_document_category_with_margin(filename, text_sample)
    return category


def chart_findings_to_derived_tables(
    chart_findings: list[dict[str, Any]],
) -> tuple[LayoutTable, ...]:
    """Convert extracted VLM chart findings into groundable LayoutTable records."""
    tables: list[LayoutTable] = []
    for finding in chart_findings:
        if finding.get("status") != "extracted":
            continue
        pno = int(finding.get("page_number") or 1)
        for c_idx, chart in enumerate(finding.get("charts") or [], start=1):
            if not isinstance(chart, dict):
                continue
            series = chart.get("series") or []
            if not series:
                continue
            title = str(chart.get("title") or f"Chart {c_idx}")
            unit = str(chart.get("unit") or "")
            headers = ("Chart", "Stage / Component", "Value", "Percentage")
            rows: list[tuple[str, str, str, str]] = [headers]
            for item in series:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("label") or "").strip()
                val = str(item.get("value") or "").strip()
                pct = str(item.get("percentage") or "").strip()
                if not label and not val and not pct:
                    continue
                val_with_unit = f"{val} {unit}".strip() if unit and unit not in val else val
                rows.append((title, label, val_with_unit, pct))
            if len(rows) <= 1:
                continue
            cells: list[TableCell] = []
            for r_idx, row_vals in enumerate(rows):
                for col_idx, cell_text in enumerate(row_vals):
                    cells.append(
                        TableCell(
                            cell_id=f"vlm-chart-p{pno}-t{c_idx}-r{r_idx}-c{col_idx}",
                            text=cell_text,
                            row_index=r_idx,
                            column_index=col_idx,
                        )
                    )
            tables.append(
                LayoutTable(
                    table_id=f"vlm-chart-p{pno}-t{c_idx}",
                    page_number=pno,
                    cells=tuple(cells),
                    header_rows=(headers,),
                )
            )
    return tuple(tables)


def detect_and_read_charts(
    pdf_path: Path,
    *,
    enable_vlm: bool = False,
    chart_reader: ChartReader | None = None,
    category: str | None = None,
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
            drawings_count = len(page.get_drawings())
            has_drawings = drawings_count > 25
            has_cue = bool(CHART_CUES.search(text))
            # IT equipment PCFs/PERs (e.g. Apple PER p.2, Dell/Lenovo p.1) frequently embed
            # vector pie charts with percentages alongside carbon footprint headings.
            is_it_visual_page = (
                category == "it_equipment_pcf"
                and idx <= 2
                and (has_images or drawings_count >= 10)
                and ("%" in text or "carbon" in text.casefold() or "ghg" in text.casefold())
            )
            if ((has_images or has_drawings) and has_cue) or is_it_visual_page:
                chart_pages.append(idx)
                if reader is not None:
                    pix = page.get_pixmap(dpi=200)
                    finding = reader.read_chart_page(
                        page_number=idx, png_bytes=pix.tobytes("png"), page_text=text
                    )
                    # If an IT PCF page explicitly mentions a pie/bar chart or lifecycle detail
                    # but the 200-DPI pass returned 0 charts, retry once at higher resolution (250 DPI).
                    if (
                        category == "it_equipment_pcf"
                        and finding.get("status") == "extracted"
                        and not (finding.get("charts") or [])
                        and has_cue
                    ):
                        hi_pix = page.get_pixmap(dpi=250)
                        retry_finding = reader.read_chart_page(
                            page_number=idx, png_bytes=hi_pix.tobytes("png"), page_text=text
                        )
                        if retry_finding.get("charts"):
                            finding = retry_finding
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


def enrich_cached_document_with_vlm(
    doc_row: dict[str, Any],
    db: HarnessDB,
    *,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    env_file: Path | str = ".env",
    chart_reader: ChartReader | None = None,
    table_transcriber: Any | None = None,
) -> dict[str, Any]:
    """Run chart VLM (IT PCFs) and/or raster-table VLM (image-table EPDs) on a cached SQLite PDF."""
    from ..pipeline.v2_runner import parsed_document_from_db

    source_path = Path(str(doc_row.get("source_path") or ""))
    if not source_path.is_file() or source_path.suffix.casefold() != ".pdf":
        return doc_row

    existing_cf = list(doc_row.get("chart_findings") or [])
    already_has_charts = any(
        c.get("status") == "extracted" and bool(c.get("charts")) for c in existing_cf
    )
    already_tried_vlm = any(c.get("status") == "extracted" for c in existing_cf)
    has_explicit_pie_cue = False
    if doc_row.get("category") == "it_equipment_pcf" and not already_has_charts:
        pages_raw = (doc_row.get("parsed") or {}).get("pages") or []
        p1_text = " ".join(
            b.get("text", "") for p in pages_raw[:2] for b in (p.get("blocks") or [])
        )
        has_explicit_pie_cue = bool(
            re.search(r"pie\s*chart|life\s*cycle\s*detail", p1_text, re.IGNORECASE)
        )
    already_retried_hi_dpi = bool((doc_row.get("provenance") or {}).get("chart_vlm_hi_dpi_retried"))
    needs_chart_vlm = (
        any(c.get("status") == "detected_not_extracted" for c in existing_cf)
        or (doc_row.get("category") == "it_equipment_pcf" and not already_tried_vlm)
        or (has_explicit_pie_cue and not already_has_charts and not already_retried_hi_dpi)
    )

    parsed_doc = parsed_document_from_db(doc_row)
    already_tried_table_vlm = bool(
        (doc_row.get("provenance") or {}).get("vision_table_vlm_enriched")
    )
    needs_table_vlm = (
        doc_row.get("category") != "it_equipment_pcf"
        and not already_tried_table_vlm
        and needs_vision_table_fallback(parsed_doc)
    )

    if not needs_chart_vlm and not needs_table_vlm:
        return doc_row

    parsed_payload = dict(doc_row.get("parsed") or {})
    existing_derived = list(parsed_payload.get("derived_tables", []))
    prov = dict(doc_row.get("provenance") or {})
    updated_findings = list(existing_cf)
    did_mutate = False

    if needs_chart_vlm:
        reader = chart_reader or OpenAIVisionChartReader(
            model=model, api_key=api_key, base_url=base_url, env_file=env_file
        )
        chart_pages, new_findings = detect_and_read_charts(
            source_path,
            enable_vlm=True,
            chart_reader=reader,
            category=str(doc_row.get("category") or ""),
        )
        if new_findings:
            vlm_tables = chart_findings_to_derived_tables(new_findings)
            existing_derived = [
                t
                for t in existing_derived
                if not str(t.get("table_id", "")).startswith("vlm-chart-")
            ]
            for tbl in vlm_tables:
                existing_derived.append(asdict(tbl))
            updated_findings = new_findings
            prov["chart_pages_detected"] = chart_pages
            prov["chart_vlm_enriched"] = True
            if has_explicit_pie_cue:
                prov["chart_vlm_hi_dpi_retried"] = True
            did_mutate = True

    if needs_table_vlm:
        if callable(table_transcriber):
            img_tables = tuple(table_transcriber(source_path, parsed_doc))
        else:
            img_tables = transcribe_image_tables_with_vlm(
                source_path,
                parsed_doc,
                model=model,
                api_key=api_key,
                base_url=base_url,
                env_file=env_file,
            )
        existing_derived = [
            t
            for t in existing_derived
            if not re.match(r"^vlm-p\d+-t\d+$", str(t.get("table_id", "")))
        ]
        for tbl in img_tables:
            existing_derived.append(asdict(tbl))
        prov["vision_table_vlm_enriched"] = True
        prov["vision_table_pages"] = sorted({int(t.page_number) for t in img_tables})
        prov["vision_table_count"] = len(img_tables)
        did_mutate = True

    if not did_mutate:
        return doc_row

    parsed_payload["derived_tables"] = existing_derived
    updated = db.update_document_vlm(
        doc_row["document_id"],
        parsed=parsed_payload,
        chart_findings=updated_findings,
        provenance=prov,
    )
    return updated or doc_row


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
        if enable_chart_vlm and suffix == ".pdf":
            existing = enrich_cached_document_with_vlm(existing, db, chart_reader=chart_reader)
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
        detected_category = category_override or infer_document_category(path.name, text_sample)
        chart_pages, chart_findings = detect_and_read_charts(
            path,
            enable_vlm=enable_chart_vlm,
            chart_reader=chart_reader,
            category=detected_category,
        )
        if enable_chart_vlm and chart_findings:
            vlm_tables = chart_findings_to_derived_tables(chart_findings)
            if vlm_tables:
                parsed_payload.setdefault("derived_tables", [])
                parsed_payload["derived_tables"].extend(asdict(tbl) for tbl in vlm_tables)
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
