"""Watershed-Climate/PCFBench Task 7 (EPD processing) fetcher and leakage-safe manifest helpers."""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PCFBENCH_TASK7_URL = (
    "https://huggingface.co/datasets/Watershed-Climate/PCFBench/raw/main/task7_epd.jsonl"
)
DEFAULT_PCFBENCH_DIR = Path.home() / ".local" / "share" / "scope3-harness" / "pcfbench"

ENVIRONDEC_DOC_RE = re.compile(
    r"https://api\.prod\.environdec\.com/api/v1/EPDLibrary/Files/EPDs/[0-9a-fA-F-]+/Documents"
)
GENERIC_PDF_RE = re.compile(r"https://[^\"'\s<>\\]+\.pdf(?:\?[^\"'\s<>\\]*)?", re.IGNORECASE)

# Maps PCFBench metadata.product_category -> per-family skill_id (1-2 item categories fall back to general_epd)
CATEGORY_TO_SKILL: dict[str, str] = {
    "Construction products": "construction_epd",
    "Metal, mineral, plastic & glass products": "metal_mineral_plastic_glass",
    "Food & beverages": "food_beverages",
    "Chemical products": "chemical",
    "Paper and plastic products": "paper_plastic",
    "Textiles, footwear & apparel": "textiles",
    "Vehicles & transport equipment": "general_epd",
    "Machinery & equipment": "general_epd",
}

ProgressCallback = Callable[[str, float], None]
HttpGetter = Callable[[str, float], tuple[bytes, str]]


def _default_http_get(url: str, timeout: float = 20.0) -> tuple[bytes, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Scope3DeterministicHarness/2.1)",
            "Accept": "*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), str(resp.headers.get("Content-Type", ""))


def map_category_to_skill(product_category: str | None) -> str:
    """Resolve a PCFBench product_category to its family skill_id (falling back to general_epd)."""
    if not product_category:
        return "general_epd"
    return CATEGORY_TO_SKILL.get(product_category.strip(), "general_epd")


def extract_pdf_url_from_environdec_html(html: str) -> str | None:
    """Extract the direct Environdec PDF document URL from a library landing page."""
    cleaned = html.replace("\\/", "/").replace("\\u002F", "/")
    match = ENVIRONDEC_DOC_RE.search(cleaned)
    if match:
        return match.group(0)
    pdf_match = GENERIC_PDF_RE.search(cleaned)
    if pdf_match:
        return pdf_match.group(0)
    return None


def _epd_code_from_url(url: str, fallback_id: str) -> str:
    slug = url.rstrip("/").rsplit("/", 1)[-1].strip()
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", slug)
    return safe or fallback_id


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def public_case_view(record: dict[str, Any]) -> dict[str, Any]:
    """Return ONLY model-safe input fields; NEVER exposes expected_output to any LLM or prompt."""
    return {
        "id": record["id"],
        "epd_code": record.get("epd_code"),
        "source_url": record.get("source_url"),
        "product_name": record.get("product_name"),
        "description": record.get("description"),
        "quantity_unit": record.get("quantity_unit"),
        "product_category": record.get("product_category"),
        "family_skill": record.get("family_skill"),
        "pdf_path": record.get("pdf_path"),
    }


@dataclass(frozen=True)
class FetchSummary:
    output_dir: Path
    jsonl_path: Path
    manifest_path: Path
    total_rows: int
    downloaded: int
    cached: int
    unavailable: int
    errors: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_dir": str(self.output_dir),
            "jsonl_path": str(self.jsonl_path),
            "manifest_path": str(self.manifest_path),
            "total_rows": self.total_rows,
            "downloaded": self.downloaded,
            "cached": self.cached,
            "unavailable": self.unavailable,
            "errors": self.errors,
            "ready_pdfs": self.downloaded + self.cached,
        }


def fetch_pcfbench_task7(
    output_dir: Path | str = DEFAULT_PCFBENCH_DIR,
    *,
    limit: int | None = None,
    force_jsonl: bool = False,
    http_get: HttpGetter | None = None,
    on_progress: ProgressCallback | None = None,
) -> FetchSummary:
    """Download task7_epd.jsonl from HuggingFace and fetch all available Environdec EPD PDFs."""
    getter = http_get or _default_http_get
    root = Path(output_dir).expanduser().resolve()
    pdf_dir = root / "pdfs"
    root.mkdir(parents=True, exist_ok=True)
    pdf_dir.mkdir(parents=True, exist_ok=True)

    jsonl_path = root / "task7_epd.jsonl"
    manifest_path = root / "fetch_manifest.json"

    def emit(msg: str, pct: float) -> None:
        if on_progress:
            on_progress(msg, min(max(pct, 0.0), 1.0))

    if force_jsonl or not jsonl_path.is_file():
        emit("Downloading task7_epd.jsonl from Watershed-Climate/PCFBench...", 0.02)
        raw_jsonl, _ = getter(PCFBENCH_TASK7_URL, 30.0)
        jsonl_path.write_bytes(raw_jsonl)
    else:
        emit("Reusing cached task7_epd.jsonl...", 0.02)

    rows = [
        json.loads(line)
        for line in jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if limit is not None and limit > 0:
        rows = rows[:limit]

    # Preserve prior manifest entries for resumability when running with --limit or retries
    prior_by_id: dict[str, dict[str, Any]] = {}
    if manifest_path.is_file():
        try:
            prior = json.loads(manifest_path.read_text(encoding="utf-8"))
            for item in prior.get("items", []):
                prior_by_id[str(item["id"])] = item
        except Exception:
            prior_by_id = {}

    downloaded = 0
    cached = 0
    unavailable = 0
    errors = 0
    total = max(len(rows), 1)
    records: list[dict[str, Any]] = []

    for idx, row in enumerate(rows, start=1):
        pct = 0.05 + 0.93 * (idx / total)
        rec_id = str(row["id"])
        inp = row.get("input", {})
        meta = row.get("metadata", {})
        expected = row.get("expected_output", {})
        source_url = str(inp.get("source_url") or "").strip()
        epd_code = _epd_code_from_url(source_url, rec_id[:8])
        product_category = str(meta.get("product_category") or "Unknown")
        family_skill = map_category_to_skill(product_category)
        pdf_path = pdf_dir / f"{epd_code}_{rec_id[:8]}.pdf"

        base_record: dict[str, Any] = {
            "id": rec_id,
            "epd_code": epd_code,
            "source_url": source_url,
            "product_name": inp.get("product_name"),
            "description": inp.get("description"),
            "quantity_unit": inp.get("quantity_unit") or "kilogram",
            "product_category": product_category,
            "family_skill": family_skill,
            "expected_output": expected,
            "pdf_url": None,
            "pdf_path": None,
            "sha256": None,
            "status": "pending",
            "error": None,
        }

        # Resumable cache check: valid PDF already on disk
        if (
            pdf_path.is_file()
            and pdf_path.stat().st_size > 100
            and pdf_path.read_bytes()[:4] == b"%PDF"
        ):
            pdf_bytes = pdf_path.read_bytes()
            base_record["pdf_path"] = str(pdf_path)
            base_record["sha256"] = _sha256_bytes(pdf_bytes)
            base_record["pdf_url"] = prior_by_id.get(rec_id, {}).get("pdf_url")
            base_record["status"] = "cached"
            cached += 1
            emit(f"[{idx}/{len(rows)}] Cached {epd_code}", pct)
            records.append(base_record)
            continue

        if not source_url:
            base_record["status"] = "unavailable"
            base_record["error"] = "Missing source_url"
            unavailable += 1
            records.append(base_record)
            continue

        emit(f"[{idx}/{len(rows)}] Fetching {epd_code} ({product_category})...", pct)
        try:
            page_bytes, content_type = getter(source_url, 20.0)
            if page_bytes[:4] == b"%PDF" or "application/pdf" in content_type.casefold():
                pdf_bytes = page_bytes
                pdf_url = source_url
            else:
                html = page_bytes.decode("utf-8", errors="ignore")
                pdf_url = extract_pdf_url_from_environdec_html(html)
                if not pdf_url:
                    base_record["status"] = "unavailable"
                    base_record["error"] = "No PDF download link found on landing page"
                    unavailable += 1
                    records.append(base_record)
                    continue
                pdf_bytes, _ = getter(pdf_url, 30.0)

            if pdf_bytes[:4] != b"%PDF":
                base_record["pdf_url"] = pdf_url
                base_record["status"] = "unavailable"
                base_record["error"] = "Downloaded response was not a valid PDF"
                unavailable += 1
                records.append(base_record)
                continue

            pdf_path.write_bytes(pdf_bytes)
            base_record["pdf_url"] = pdf_url
            base_record["pdf_path"] = str(pdf_path)
            base_record["sha256"] = _sha256_bytes(pdf_bytes)
            base_record["status"] = "downloaded"
            downloaded += 1
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            base_record["status"] = "error"
            base_record["error"] = str(exc)
            errors += 1
        except Exception as exc:
            base_record["status"] = "error"
            base_record["error"] = str(exc)
            errors += 1

        records.append(base_record)

    manifest_payload = {
        "dataset": "Watershed-Climate/PCFBench",
        "task": "task7_epd",
        "source_jsonl_url": PCFBENCH_TASK7_URL,
        "updated_at": datetime.now(UTC).isoformat(),
        "summary": {
            "total_rows": len(records),
            "downloaded": downloaded,
            "cached": cached,
            "ready_pdfs": downloaded + cached,
            "unavailable": unavailable,
            "errors": errors,
        },
        "items": records,
    }
    manifest_path.write_text(
        json.dumps(manifest_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    emit(
        f"Done: {downloaded} downloaded, {cached} cached, {unavailable} unavailable, {errors} error(s).",
        1.0,
    )
    return FetchSummary(
        output_dir=root,
        jsonl_path=jsonl_path,
        manifest_path=manifest_path,
        total_rows=len(records),
        downloaded=downloaded,
        cached=cached,
        unavailable=unavailable,
        errors=errors,
    )


def load_fetch_manifest(pcfbench_dir: Path | str = DEFAULT_PCFBENCH_DIR) -> dict[str, Any] | None:
    path = Path(pcfbench_dir).expanduser() / "fetch_manifest.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
