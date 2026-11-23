"""Lean Scope 3 v2 CLI covering ingestion, default/optimize/capstone runs, and UI launch."""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

from . import __version__
from .calculator.engine import calculate_project
from .evaluation.modes import evaluate_skill_against_ground_truth, run_capstone_benchmark
from .evaluation.pcfbench import DEFAULT_PCFBENCH_DIR, fetch_pcfbench_task7
from .ingestion.flexible_ledger import load_flexible_ledger
from .ingestion.pipeline import ingest_folder_to_db
from .models.calculation import ValidatedCalculationInput
from .pipeline.v2_runner import RunConfig, run_v2_pipeline
from .store.db import DEFAULT_DB_PATH, HarnessDB

app = typer.Typer(help="Scope 3 Deterministic Divide Harness (v2 lean PoC)")
pcfbench_app = typer.Typer(help="Watershed-Climate/PCFBench Task 7 (EPD) dataset & evaluation")
app.add_typer(pcfbench_app, name="pcfbench")


@app.callback(invoke_without_command=True)
def main(
    version: Annotated[
        bool, typer.Option("--version", is_eager=True, help="Print harness version and exit.")
    ] = False,
) -> None:
    if version:
        typer.echo(__version__)
        raise typer.Exit(0)


@app.command("ingest-docs")
def ingest_docs(
    folder: Annotated[Path, typer.Argument(help="Folder of EPD/PCF/PER documents.")],
    db_path: Annotated[Path, typer.Option("--db", help="SQLite DB path.")] = DEFAULT_DB_PATH,
    parser: Annotated[str, typer.Option("--parser", help="pymupdf or docling")] = "pymupdf",
    chart_vlm: Annotated[
        bool, typer.Option("--chart-vlm", help="Enable VLM chart fallback.")
    ] = False,
) -> None:
    """Ingest a folder of documents into the versioned SQLite store."""
    db = HarnessDB(db_path)
    outcomes = ingest_folder_to_db(folder, db, parser_choice=parser, enable_chart_vlm=chart_vlm)
    cached = sum(1 for o in outcomes if o.cached)
    errors = sum(1 for o in outcomes if o.error)
    typer.echo(
        json.dumps(
            {
                "ingested": len(outcomes) - cached - errors,
                "cached_skipped": cached,
                "errors": errors,
                "documents": [
                    {
                        "document_id": o.document_id,
                        "filename": o.filename,
                        "category": o.category,
                        "cached": o.cached,
                        "pages": o.page_count,
                        "tables": o.table_count,
                        "chart_pages": list(o.chart_pages),
                        "error": o.error,
                    }
                    for o in outcomes
                ],
            },
            indent=2,
        )
    )


@app.command("ingest-ledger")
def ingest_ledger(
    ledger_file: Annotated[Path, typer.Argument(help="CSV, JSON, or XLSX procurement ledger.")],
    db_path: Annotated[Path, typer.Option("--db", help="SQLite DB path.")] = DEFAULT_DB_PATH,
    project_id: Annotated[str, typer.Option("--project", help="Project ID.")] = "default",
    candidate_register: Annotated[
        Path | None,
        typer.Option(
            "--register",
            help="Optional candidate_register.csv mapping candidate_id -> PDF filename.",
        ),
    ] = None,
) -> None:
    """Load a procurement ledger into SQLite (optionally resolving candidate_id via register)."""
    import csv as _csv

    db = HarnessDB(db_path)
    result = load_flexible_ledger(ledger_file)

    reg_path = candidate_register
    if reg_path is None:
        sibling = ledger_file.resolve().parent.parent / "candidates" / "candidate_register.csv"
        if sibling.is_file():
            reg_path = sibling
    cand_to_file: dict[str, str] = {}
    if reg_path is not None and reg_path.is_file():
        with reg_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in _csv.DictReader(handle):
                cid = (row.get("candidate_id") or "").strip()
                raw_path = (
                    row.get("storage_uri")
                    or row.get("local_file_path")
                    or row.get("file_path")
                    or row.get("filename")
                    or ""
                ).strip()
                if cid and raw_path:
                    cand_to_file[cid] = Path(raw_path).name

    linked_resolved = 0
    for item in result.items:
        lid = item.get("linked_document_id")
        if lid and lid in cand_to_file:
            doc = db.get_document(cand_to_file[lid])
            item["linked_document_id"] = doc["document_id"] if doc else cand_to_file[lid]
            linked_resolved += 1

    count = db.replace_ledger_items(project_id, result.items)
    typer.echo(
        json.dumps(
            {
                "rows_loaded": count,
                "linked_resolved": linked_resolved,
                "column_mapping": result.column_mapping,
                "warnings": result.warnings,
            },
            indent=2,
        )
    )


@app.command("run")
def run_pipeline_cmd(
    db_path: Annotated[Path, typer.Option("--db", help="SQLite DB path.")] = DEFAULT_DB_PATH,
    project_id: Annotated[str, typer.Option("--project", help="Project ID.")] = "default",
    mode: Annotated[str, typer.Option("--mode", help="default or capstone")] = "default",
    provider: Annotated[
        str, typer.Option("--provider", help="offline, openai, openai-compatible, local")
    ] = "offline",
    model_id: Annotated[
        str, typer.Option("--model", help="Pinned model ID.")
    ] = "offline-heuristic",
    model_version: Annotated[
        str, typer.Option("--model-version", help="Pinned model version.")
    ] = "1.0",
    api_key_env: Annotated[
        str, typer.Option("--api-key-env", help="Env var holding API key.")
    ] = "OPENAI_API_KEY",
    skill: Annotated[
        Path | None, typer.Option("--skill", help="Optional override skill JSON.")
    ] = None,
) -> None:
    """Execute KIE -> Provenance Judge -> Deterministic Calculators over the SQLite ledger."""
    db = HarnessDB(db_path)
    summary = run_v2_pipeline(
        db,
        RunConfig(
            project_id=project_id,
            mode=mode,
            model_provider=provider,
            model_id=model_id,
            model_version=model_version,
            api_key_env=api_key_env,
            skill_path=skill,
        ),
        on_event=lambda msg, _pct, _stage: typer.echo(msg, err=True),
    )
    typer.echo(json.dumps(summary, indent=2))


@app.command("optimize")
def optimize_cmd(
    skill: Annotated[Path, typer.Option("--skill", help="Skill JSON file to evaluate.")] = Path(
        "src/skills/construction_epd.v1.json"
    ),
    db_path: Annotated[Path, typer.Option("--db", help="SQLite DB path.")] = DEFAULT_DB_PATH,
    provider: Annotated[str, typer.Option("--provider", help="Model provider.")] = "offline",
    model_id: Annotated[str, typer.Option("--model", help="Model ID.")] = "offline-heuristic",
    model_version: Annotated[str, typer.Option("--model-version", help="Model version.")] = "1.0",
    target_f1: Annotated[str, typer.Option("--target-f1", help="Target F1 threshold.")] = "0.95",
) -> None:
    """CLI-first Optimization mode for agent-driven KIE skill iteration against ground truth."""
    db = HarnessDB(db_path)
    report = evaluate_skill_against_ground_truth(
        db,
        skill_path=skill,
        model_provider=provider,
        model_id=model_id,
        model_version=model_version,
        target_f1=Decimal(target_f1),
    )
    typer.echo(json.dumps(report, indent=2))
    if not report["target_met"]:
        raise typer.Exit(1)


@app.command("capstone")
def capstone_cmd(
    output_dir: Annotated[
        Path, typer.Option("--output-dir", help="Directory for Capstone artifacts.")
    ] = Path("data/capstone_exports"),
    db_path: Annotated[Path, typer.Option("--db", help="SQLite DB path.")] = DEFAULT_DB_PATH,
    project_id: Annotated[str, typer.Option("--project", help="Project ID.")] = "default",
    offline: Annotated[bool, typer.Option("--offline", help="Use offline mock tiers.")] = True,
) -> None:
    """Run Capstone multi-tier benchmark and generate Method/Results/Discussion artifacts."""
    db = HarnessDB(db_path)
    tiers = (
        [
            {
                "tier": "frontier",
                "provider": "offline",
                "model_id": "offline-frontier",
                "model_version": "1.0",
            },
            {
                "tier": "mid",
                "provider": "offline",
                "model_id": "offline-mid",
                "model_version": "1.0",
            },
            {
                "tier": "budget",
                "provider": "offline",
                "model_id": "offline-budget",
                "model_version": "1.0",
            },
        ]
        if offline
        else [
            {
                "tier": "frontier",
                "provider": "openai",
                "model_id": "gpt-4o",
                "model_version": "2024-08-06",
            },
            {
                "tier": "mid",
                "provider": "openai",
                "model_id": "gpt-4o-mini",
                "model_version": "2024-07-18",
            },
            {
                "tier": "budget",
                "provider": "openai",
                "model_id": "gpt-4.1-nano",
                "model_version": "2025-04-14",
            },
        ]
    )
    result = run_capstone_benchmark(db, tiers=tiers, output_dir=output_dir, project_id=project_id)
    typer.echo(json.dumps(result["artifacts"], indent=2))


@app.command("calc")
def calc_fixture(
    fixture_path: Annotated[Path, typer.Argument(help="Path to ValidatedCalculationInput JSON.")],
) -> None:
    """Run the deterministic calculator directly on a ValidatedCalculationInput JSON file."""
    handover = ValidatedCalculationInput.model_validate_json(
        fixture_path.read_text(encoding="utf-8")
    )
    result = calculate_project(handover)
    typer.echo(result.model_dump_json(indent=2))


@app.command("validate-case")
def validate_case_cmd(
    fixture_path: Annotated[Path, typer.Argument(help="Path to an extraction JSON fixture.")],
) -> None:
    """Validate and route a single extraction JSON fixture offline."""
    from .triage.router import route_case
    from .verification.judge import judge_extraction
    from .verification.validators import ValidationContext

    raw = json.loads(fixture_path.read_text(encoding="utf-8"))
    extraction = raw.get("extraction", raw)
    context = ValidationContext(
        facts=raw.get("validation_facts", {}),
        required_fields=tuple(raw.get("required_fields", ())),
    )
    judged = judge_extraction(extraction, context=context)
    routed = route_case(judged.rubric, judged.validation)
    typer.echo(
        f"state={routed.state} theta={judged.rubric.theta} "
        f"calculation_allowed={'true' if routed.calculation_allowed else 'false'}"
    )


@app.command("verify")
def verify_manifest_cmd(
    manifest_path: Annotated[Path, typer.Argument(help="Path to a lineage RunManifest JSON.")],
) -> None:
    """Verify hash integrity of a lineage RunManifest JSON file."""
    from .lineage.verify import verify_manifest

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    issues = verify_manifest(payload)
    if issues:
        for issue in issues:
            typer.echo(issue, err=True)
        raise typer.Exit(1)
    typer.echo("manifest verified")


@pcfbench_app.command("fetch")
def pcfbench_fetch_cmd(
    output_dir: Annotated[
        Path,
        typer.Option("--output-dir", help="Destination folder for task7_epd.jsonl and EPD PDFs."),
    ] = DEFAULT_PCFBENCH_DIR,
    limit: Annotated[
        int | None, typer.Option("--limit", help="Optional limit on number of EPDs to fetch.")
    ] = None,
    force_jsonl: Annotated[
        bool, typer.Option("--force-jsonl", help="Re-download task7_epd.jsonl even if cached.")
    ] = False,
) -> None:
    """Download Watershed-Climate/PCFBench task7_epd.jsonl and fetch Environdec EPD PDFs."""
    summary = fetch_pcfbench_task7(
        output_dir,
        limit=limit,
        force_jsonl=force_jsonl,
        on_progress=lambda msg, _pct: typer.echo(msg, err=True),
    )
    typer.echo(json.dumps(summary.to_dict(), indent=2))


@app.command("ui")
def launch_ui() -> None:
    """Launch the config-driven 6-tab Streamlit wizard."""
    app_path = Path(__file__).resolve().parent / "ui" / "app.py"
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(app_path)], check=True)


@app.command("ui-smoke")
def ui_smoke() -> None:
    """Headless AppTest smoke check for the v2 Streamlit wizard."""
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parent / "ui" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=10).run()
    if at.exception:
        raise typer.Exit(1)
    typer.echo("ui-smoke: passed")
