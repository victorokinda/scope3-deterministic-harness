"""Command line entry point for version and contract checks."""

import importlib
import json
from dataclasses import asdict, replace
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Annotated

import typer

from .calculator.engine import calculate_line
from .calculator.results import canonical_hash
from .contracts import build_json_schemas, validate_contract_bundle
from .evaluation.cli_commands import corpus_app, migration_app, plan_app, split_app
from .exceptions import ContractError
from .ingestion.cache import ParseCache, build_parse_artifact
from .ingestion.ledger import load_ledger
from .ingestion.parsers import (
    DoclingParser,
    DocumentParser,
    LayoutBlock,
    ParsedDocument,
    ParsedPage,
    PyMuPDFParser,
)
from .ingestion.registry import DocumentRegistryStore
from .ingestion.sources import read_captured_html, read_xlsx
from .lineage.manifest import RunStore, write_manifest
from .lineage.verify import verify_file, verify_manifest
from .models.calculation import ActivityInput, SelectedMetric, ValidatedCalculationInput
from .models.config import ModelConfig
from .models.enums import CalculationMethod, DocumentCategory, ScopeCategory
from .pipeline.runner import DefaultServices, RunInput, run_case

app = typer.Typer(no_args_is_help=True, invoke_without_command=True)
contracts_app = typer.Typer(no_args_is_help=True, invoke_without_command=True)
calc_app = typer.Typer(no_args_is_help=True)
ingest_app = typer.Typer(no_args_is_help=True)
extract_app = typer.Typer(no_args_is_help=True)
evaluation_app = typer.Typer(no_args_is_help=True)
evaluation_app.add_typer(corpus_app, name="corpus")
evaluation_app.add_typer(plan_app, name="plan")
evaluation_app.add_typer(split_app, name="split")
evaluation_app.add_typer(migration_app, name="project")
app.add_typer(contracts_app, name="contracts")
app.add_typer(calc_app, name="calc")
app.add_typer(ingest_app, name="ingest")
app.add_typer(extract_app, name="extract")
app.add_typer(evaluation_app, name="evaluate")
VERSION = "0.1.0"
MAX_DOCUMENT_BYTES = 100 * 1024 * 1024


@evaluation_app.callback(invoke_without_command=True)
def evaluate_command(
    ctx: typer.Context,
    config: str | None = typer.Option(None, "--config", help="A, B, C, or D"),
    offline: bool = typer.Option(False, "--offline"),
    split: str = typer.Option("synthetic", "--split"),
) -> None:
    """Evaluate an explicitly selected ablation on a registered dataset split."""
    if ctx.invoked_subcommand is not None:
        return
    if config is None:
        typer.echo("--config is required for the synthetic evaluation command", err=True)
        raise typer.Exit(code=2)
    if not offline:
        typer.echo("evaluation requires --offline; remote calls are disabled", err=True)
        raise typer.Exit(code=2)
    try:
        from .evaluation.dataset import load_dataset
        from .evaluation.runner import evaluate

        result = evaluate(config, load_dataset(split))
    except (ValueError, OSError) as exc:
        typer.echo(f"evaluation refused: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, sort_keys=True))


@evaluation_app.command("run")
def evaluation_run(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
    split: Annotated[str, typer.Option("--split")] = "development",
    tiers: Annotated[
        list[str] | None, typer.Option("--tier", help="Repeat for each explicitly selected tier")
    ] = None,
    skills: Annotated[
        list[str] | None, typer.Option("--skill", help="Repeat for each selected extraction skill")
    ] = None,
    mode: Annotated[str, typer.Option("--mode", help="primary or ablation")] = "primary",
    ablation: Annotated[str | None, typer.Option("--ablation")] = None,
    final_intent: Annotated[
        bool, typer.Option("--final-intent", help="Explicit one-time held-out scoring intent")
    ] = False,
) -> None:
    """Run a project evaluation after validating split, tiers, skills, and authorization."""
    from .evaluation.project_runner import execute_project_evaluation

    tiers = tiers or []
    skills = skills or []
    selected_mode = (
        "Primary comparison (all three tiers)"
        if mode == "primary"
        else "A–D architecture ablation"
        if mode == "ablation"
        else ""
    )
    if not selected_mode:
        typer.echo("--mode must be primary or ablation", err=True)
        raise typer.Exit(code=2)
    try:
        result = execute_project_evaluation(
            project,
            mode=selected_mode,
            split=split,
            selected_tiers=tiers,
            skills=skills,
            ablation=ablation,
            final_intent=final_intent,
        )
        run_records = []
        for run_dir in result["run_dirs"]:
            manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
            run_records.append(
                {
                    "run_id": manifest["run_id"],
                    "status": manifest["status"],
                    "artifact_path": str(run_dir),
                }
            )
        comparison = result.get("comparison", {})
        comparison_manifest = comparison.get("manifest")
        comparison_id = None
        if comparison_manifest is not None:
            comparison_id = json.loads(comparison_manifest.read_text(encoding="utf-8")).get(
                "comparison_id"
            )
        payload = {
            "status": "complete"
            if run_records and all(item["status"] == "complete" for item in run_records)
            else "failed",
            "runs": run_records,
            "comparison_id": comparison_id,
            "artifact_paths": [item["artifact_path"] for item in run_records]
            + [str(path) for path in comparison.values()],
        }
        typer.echo(json.dumps(payload, sort_keys=True))
        if payload["status"] != "complete":
            raise typer.Exit(code=1)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        typer.echo(f"evaluation run refused or failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@evaluation_app.command("list")
def evaluation_list(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
) -> None:
    """List immutable project runs and their current status."""
    run_root = project / "runs"
    records = []
    if run_root.is_dir():
        for manifest_path in sorted(run_root.glob("*/run_manifest.json")):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                typer.echo(f"invalid run manifest {manifest_path}: {exc}", err=True)
                raise typer.Exit(code=2) from exc
            records.append(
                {
                    "run_id": manifest.get("run_id", manifest_path.parent.name),
                    "status": manifest.get("status", "unknown"),
                    "tier_id": manifest.get("tier_id", "NA"),
                    "split": manifest.get("split", "NA"),
                    "artifact_path": str(manifest_path.parent),
                }
            )
    typer.echo(json.dumps({"status": "complete", "runs": records}, sort_keys=True))


@evaluation_app.command("report")
def evaluation_report(
    run_id: str,
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
) -> None:
    """Regenerate a source-free report from an immutable saved run."""
    from .evaluation.reporting import generate_run_reports

    run_dir = project / "runs" / run_id
    if not (run_dir / "run_manifest.json").is_file():
        typer.echo(f"saved run not found: {run_id}", err=True)
        raise typer.Exit(code=2)
    try:
        paths = generate_run_reports(run_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        typer.echo(f"report generation failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        json.dumps(
            {
                "status": "complete",
                "run_id": run_id,
                "artifacts": {k: str(v) for k, v in paths.items()},
            },
            sort_keys=True,
        )
    )


@evaluation_app.command("verify")
def evaluation_verify(
    run_id: str,
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
) -> None:
    """Verify saved run artifact references and local source replay availability."""
    from .evaluation.reporting import verify_run_artifacts

    run_dir = project / "runs" / run_id
    if not (run_dir / "run_manifest.json").is_file():
        typer.echo(f"saved run not found: {run_id}", err=True)
        raise typer.Exit(code=2)
    try:
        payload = verify_run_artifacts(run_dir)
        payload["status"] = (
            "complete"
            if payload.get("artifact_integrity") in {"verified", "not_applicable"}
            and payload.get("manifest_integrity") == "verified"
            and payload.get("cache_integrity") in {"verified", "not_applicable"}
            else "failed"
        )
        typer.echo(json.dumps(payload, sort_keys=True))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        typer.echo(f"verification failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@evaluation_app.command("compare")
def evaluation_compare(
    run_ids: Annotated[list[str], typer.Argument()],
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
    iteration: Annotated[
        bool,
        typer.Option("--iteration", help="Allow skill changes for a controlled iteration pair"),
    ] = False,
) -> None:
    """Create an immutable comparison manifest for exact saved run IDs."""
    from uuid import uuid4

    from .evaluation.reporting import generate_comparison

    if not run_ids:
        typer.echo("at least one run ID is required", err=True)
        raise typer.Exit(code=2)
    run_dirs = [project / "runs" / run_id for run_id in run_ids]
    missing = [
        run_id
        for run_id, path in zip(run_ids, run_dirs, strict=True)
        if not (path / "run_manifest.json").is_file()
    ]
    if missing:
        typer.echo(f"saved runs not found: {', '.join(missing)}", err=True)
        raise typer.Exit(code=2)
    comparison_id = str(uuid4())
    try:
        paths = generate_comparison(
            project / "comparisons" / comparison_id, run_dirs, iteration=iteration
        )
        comparison_manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        typer.echo(f"comparison failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        json.dumps(
            {
                "status": "partial"
                if comparison_manifest.get("paired_metrics_status") == "partial"
                else "complete",
                "comparison_id": comparison_id,
                "artifacts": {k: str(v) for k, v in paths.items()},
            },
            sort_keys=True,
        )
    )


@app.command("ui-smoke")
def ui_smoke() -> None:
    """Launch the workbench in Streamlit's in-process headless test runner."""
    from .ui.components import filter_cases
    from .ui.queue import ReviewStore

    try:
        app_test_api = importlib.import_module("streamlit.testing.v1")
    except ImportError:
        typer.echo("UI smoke requires the optional ui dependency extra.", err=True)
        raise typer.Exit(code=2) from None

    if filter_cases([]) != []:
        raise typer.Exit(code=1)
    ui_path = (Path(__file__).parent / "ui" / "app.py").resolve()
    app_test = app_test_api.AppTest.from_file(str(ui_path)).run(timeout=20)
    if app_test.exception:
        typer.echo(f"UI headless launch failed: {app_test.exception[0].message}", err=True)
        raise typer.Exit(code=1)
    _ = ReviewStore().events()
    typer.echo("UI headless launch passed.")


@extract_app.command("fixture")
def extract_fixture(
    fixture_id: str,
    offline: bool = typer.Option(False, "--offline"),
) -> None:
    """Run a versioned local extraction fixture through schema and grounding gates."""
    if not offline:
        typer.echo("fixture execution requires --offline", err=True)
        raise typer.Exit(code=2)
    if fixture_id != "clean-a1-a3":
        typer.echo(f"Unknown extraction fixture: {fixture_id}", err=True)
        raise typer.Exit(code=2)
    from .extraction.client import MockExtractionClient, extract
    from .extraction.profiles import ExtractionProfile
    from .extraction.skills import select_skill

    excerpt = "GWP-total A1-A3 1.25 kg CO2e/m2"
    document = ParsedDocument(
        document_id="synthetic-clean-a1-a3",
        document_sha256="a" * 64,
        parser_name="fixture",
        parser_version="1.0.0",
        configuration={},
        pages=(
            ParsedPage(1, "612", "792", 0, (LayoutBlock("fixture-block-1", "text", excerpt, 1),)),
        ),
        metadata={"fixture_status": "synthetic"},
    )
    profile = ExtractionProfile(
        profile_id="fixture-construction",
        version="1.0.0",
        purpose="offline contract smoke fixture",
        requested_fields=("lifecycle_values",),
    )
    payload = {
        "lifecycle_values": [
            {
                "value_id": "fixture-value-1",
                "indicator_raw": "GWP-total",
                "indicator_canonical": "GWP-total",
                "module_raw": "A1-A3",
                "module_canonical": "A1-A3",
                "value_raw": "1.25",
                "value": "1.25",
                "unit_raw": "kg CO2e/m2",
                "unit_canonical": "kg_CO2e/m^2",
                "product_variant_id": "fixture-variant",
                "scenario_id": "reported",
                "citation_ids": ["fixture-citation-1"],
                "mapping_status": "mapped",
                "epistemic_status": "reported",
            }
        ],
        "citations": [
            {
                "citation_id": "fixture-citation-1",
                "document_id": document.document_id,
                "document_sha256": document.document_sha256,
                "source_artifact_id": "fixture-parse-1",
                "page_number": 1,
                "element_id": "fixture-block-1",
                "text_excerpt": excerpt,
            }
        ],
        "validation_status": "synthetic_fixture_validated",
        "composite_confidence": "1",
    }
    config = ModelConfig(provider="mock", model_id="fixture", model_version="1.0.0", seed=None)
    result = extract(
        document,
        profile,
        select_skill(DocumentCategory.CONSTRUCTION_EPD),
        config,
        client=MockExtractionClient(payload),
    )
    typer.echo(
        f"fixture={fixture_id} extraction={result.extraction_id} "
        f"claims={len(result.lifecycle_values)} synthetic=true"
    )


@app.command("validate-case")
def validate_case(fixture: Path) -> None:
    """Validate a local JSON case fixture and report score, gates, and route."""
    from .triage.router import route_case
    from .verification.judge import judge_extraction
    from .verification.validators import ValidationContext

    if not fixture.is_file():
        typer.echo(f"Case fixture does not exist: {fixture}", err=True)
        raise typer.Exit(code=2)
    try:
        payload = json.loads(fixture.read_text(encoding="utf-8"))
        extraction = payload["extraction"]
        facts = payload.get("validation_facts", {})
        if not isinstance(extraction, dict) or not isinstance(facts, dict):
            raise ValueError("fixture extraction and validation_facts must be objects")
        judge_result = judge_extraction(
            extraction,
            context=ValidationContext(
                facts={str(key): value is True for key, value in facts.items()},
                required_fields=tuple(payload.get("required_fields", ())),
            ),
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        typer.echo(f"Invalid case fixture: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    decision = route_case(judge_result.rubric, judge_result.validation)
    typer.echo(f"case={payload.get('case_id', fixture.stem)}")
    typer.echo(f"rubric_version={judge_result.rubric.rubric_version}")
    typer.echo(
        "theta="
        + str(judge_result.rubric.theta)
        + " "
        + json.dumps(
            {key: str(value) for key, value in judge_result.rubric.component_scores.items()},
            sort_keys=True,
        )
    )
    for check in judge_result.validation.checks:
        typer.echo(
            f"gate={check.check_id} passed={str(check.passed).lower()} "
            f"hard={str(check.hard_gate).lower()}"
        )
    for criterion in judge_result.criteria:
        typer.echo(f"criterion={criterion.criterion_id} status={criterion.status}")
    typer.echo(f"retries=0 final_state={decision.state}")
    typer.echo(f"calculation_allowed={str(decision.calculation_allowed).lower()}")


def _cache_capture(
    cache: ParseCache,
    *,
    document_sha256: str,
    parser_name: str,
    parser_version: str,
    configuration: dict[str, str],
    capture: dict[str, object],
) -> tuple[dict[str, object], bool]:
    ocr_configuration: dict[str, str] = {}
    key = cache.cache_key(
        document_sha256, parser_name, parser_version, configuration, ocr_configuration
    )
    existing = cache.get(key)
    if existing is not None:
        return existing, True
    artifact: dict[str, object] = {
        "schema_version": "1.0.0",
        "artifact_id": key,
        "document_sha256": document_sha256,
        "parser_name": parser_name,
        "parser_version": parser_version,
        "configuration": configuration,
        "configuration_sha256": sha256(
            json.dumps(
                {"configuration": configuration, "ocr_configuration": ocr_configuration},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest(),
        "created_at": datetime.now(UTC).isoformat(),
        "capture": capture,
    }
    artifact["artifact_sha256"] = sha256(
        json.dumps(artifact, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()
    cache.put(key, artifact)
    return artifact, False


@app.callback()
def root(
    ctx: typer.Context,
    version: Annotated[bool, typer.Option("--version", is_eager=True)] = False,
) -> None:
    if version:
        typer.echo(VERSION)
        raise typer.Exit()


@contracts_app.command("validate")
def validate(
    schema_dir: Annotated[
        Path,
        typer.Option("--schema-dir", exists=True, file_okay=False),
    ] = Path("specs/contracts"),
) -> None:
    report = validate_contract_bundle(schema_dir)
    if report.valid:
        typer.echo(f"Validated {len(report.checked_schemas)} contract schemas.")
        return
    for error in report.errors:
        typer.echo(error, err=True)
    raise typer.Exit(code=2)


@contracts_app.command("build")
def build(
    schema_dir: Annotated[Path, typer.Option("--schema-dir", file_okay=False)] = Path(
        "specs/contracts"
    ),
) -> None:
    paths = build_json_schemas(schema_dir)
    typer.echo(f"Generated {len(paths)} contract schemas in {schema_dir}.")


@calc_app.command("fixture")
def calc_fixture(fixture_id: str) -> None:
    """Run the bundled synthetic clean A1-A3 calculation entirely offline."""
    if fixture_id not in {"clean-a1-a3", "clean_combined_cradle_to_gate"}:
        typer.echo(f"Unknown calculator fixture: {fixture_id}", err=True)
        raise typer.Exit(code=2)
    activity = ActivityInput(
        ledger_row_id="synthetic-line-1",
        quantity_raw="1",
        quantity=Decimal("1"),
        purchase_unit_raw="piece",
        purchase_unit_canonical="piece",
        product_variant_id="synthetic-variant",
        document_id="synthetic-document",
        selected_metric=SelectedMetric(
            value_id="synthetic-a1-a3",
            source_document_sha256="0" * 64,
            source_value=Decimal("1.25"),
            source_unit="kg CO2e/piece",
            canonical_unit="kg_CO2e/piece",
            indicator_raw="GWP-total",
            indicator_canonical="GWP-total",
            boundary_raw="A1-A3",
            boundary_canonical="A1-A3",
            scenario_id="synthetic-scenario",
            product_id="synthetic-product",
            product_variant_id="synthetic-variant",
            citation_ids=("synthetic-citation",),
            selection_event_id="synthetic-selection-event",
        ),
        scope_category=ScopeCategory.CATEGORY_1,
        scope_category_event_id="synthetic-category-event",
        calculation_method=CalculationMethod.SUPPLIER_SPECIFIC,
        calculation_method_event_id="synthetic-method-event",
        reporting_year=2025,
        method_rationale="synthetic smoke fixture",
        method_policy_version="1",
        factor_id="synthetic-factor",
        factor_boundary_status="cradle_to_gate",
        factor_assurance_status="unknown",
        included_module_ids=("A1-A3",),
        inclusion_event_ids=("synthetic-inclusion-event",),
    )
    result = calculate_line(activity)
    typer.echo(
        f"fixture={fixture_id} line={result.ledger_row_id} "
        f"kg_CO2e={result.total_kg_co2e} synthetic=true"
    )


@ingest_app.command("document")
def ingest_document(
    path: Path,
    parser: str = typer.Option("pymupdf", help="PDF parser: pymupdf or docling."),
    category: str = typer.Option("unknown"),
    source_url: str | None = typer.Option(
        None, help="Canonical URL for a previously captured HTML file."
    ),
    retrieved_at: str | None = typer.Option(
        None, help="UTC retrieval timestamp for captured HTML."
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    if not path.is_file():
        typer.echo(f"Input file does not exist: {path}", err=True)
        raise typer.Exit(code=2)
    if path.stat().st_size > MAX_DOCUMENT_BYTES:
        typer.echo(f"Input exceeds the {MAX_DOCUMENT_BYTES}-byte ingestion limit.", err=True)
        raise typer.Exit(code=2)
    media = {
        ".pdf": "application/pdf",
        ".html": "text/html",
        ".htm": "text/html",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }.get(path.suffix.casefold())
    if media is None:
        typer.echo("Unsupported document format.", err=True)
        raise typer.Exit(code=2)
    try:
        document_category = DocumentCategory(category)
    except ValueError as exc:
        typer.echo(f"Unsupported document category: {category}", err=True)
        raise typer.Exit(code=2) from exc
    if media == "text/html" and (not source_url or not retrieved_at):
        typer.echo(
            "Captured HTML needs --source-url and --retrieved-at. Network fetching is disabled.",
            err=True,
        )
        raise typer.Exit(code=2)
    artifact_root = Path("data/parsed_cache")
    store = DocumentRegistryStore(Path("data/document_registry"))
    selected_parser: DocumentParser | None = None
    parser_name, parser_version = "captured-source-adapter", "1"
    if media == "application/pdf":
        if parser not in {"pymupdf", "docling"}:
            typer.echo("parser must be pymupdf or docling", err=True)
            raise typer.Exit(code=2)
        try:
            selected_parser = PyMuPDFParser() if parser == "pymupdf" else DoclingParser()
        except ContractError as exc:
            typer.echo(
                json.dumps(exc.as_dict(), sort_keys=True) if json_output else exc.metadata.message,
                err=True,
            )
            raise typer.Exit(code=3) from exc
        parser_name = str(selected_parser.name)
        parser_version = str(selected_parser.version)
    try:
        registry, is_new = store.register(
            path,
            media_type=media,
            document_category=document_category.value,
            source_uri=source_url,
            upload_actor="local_cli",
            parser_name=parser_name,
            parser_version=parser_version,
        )
        source_path = store.source_path(registry)
        digest = registry.sha256
        if media == "application/pdf":
            assert selected_parser is not None
            config = selected_parser.configuration
            ocr_configuration = {"ocr_enabled": str(parser == "docling").lower()}
            key = ParseCache.cache_key(
                digest,
                parser_name,
                parser_version,
                config,
                ocr_configuration,
            )
            cache = ParseCache(artifact_root)
            artifact = cache.get(key)
            cache_hit = artifact is not None
            if artifact is None:
                parsed = selected_parser.parse(
                    source_path, document_id=registry.document_id, document_sha256=digest
                )
                artifact = build_parse_artifact(parsed, key, ocr_configuration=ocr_configuration)
                cache.put(key, artifact)
            payload = {
                "document": registry.model_dump(mode="json"),
                "parse_artifact": artifact,
                "duplicate_document": not is_new,
                "cache_hit": cache_hit,
            }
        elif media == "text/html":
            assert source_url is not None and retrieved_at is not None
            captured = read_captured_html(
                source_path, source_url=source_url, retrieved_at=retrieved_at
            )
            cache = ParseCache(artifact_root)
            artifact, cache_hit = _cache_capture(
                cache,
                document_sha256=digest,
                parser_name="captured-html",
                parser_version="1.0.0",
                configuration={"source_url": source_url, "retrieved_at": retrieved_at},
                capture=asdict(captured),
            )
            payload = {
                "document": registry.model_dump(mode="json"),
                "parse_artifact": artifact,
                "duplicate_document": not is_new,
                "cache_hit": cache_hit,
            }
        else:
            captured_xlsx = read_xlsx(source_path)
            cache = ParseCache(artifact_root)
            artifact, cache_hit = _cache_capture(
                cache,
                document_sha256=digest,
                parser_name="captured-xlsx",
                parser_version="1.0.0",
                configuration={"mode": "read_only_formula_and_cached_values"},
                capture=asdict(captured_xlsx),
            )
            payload = {
                "document": registry.model_dump(mode="json"),
                "parse_artifact": artifact,
                "duplicate_document": not is_new,
                "cache_hit": cache_hit,
            }
    except ContractError as exc:
        typer.echo(
            json.dumps(exc.as_dict(), sort_keys=True) if json_output else exc.metadata.message,
            err=True,
        )
        raise typer.Exit(code=4) from exc
    if json_output:
        typer.echo(json.dumps(payload, sort_keys=True, ensure_ascii=False))
    else:
        typer.echo(f"document_id={registry.document_id} sha256={digest} duplicate={not is_new}")


@ingest_app.command("ledger")
def ingest_ledger(
    path: Path,
    mapping: Annotated[
        Path,
        typer.Option(exists=True, dir_okay=False),
    ] = Path("specs/contracts/ledger_header_map.v1.json"),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    try:
        result = load_ledger(path, mapping_path=mapping)
    except ContractError as exc:
        typer.echo(
            json.dumps(exc.as_dict(), sort_keys=True) if json_output else exc.metadata.message,
            err=True,
        )
        raise typer.Exit(code=3) from exc
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    payload = {
        "mapping_id": result.mapping_id,
        "mapping_version": result.mapping_version,
        "rows": [row.model_dump(mode="json") for row in result.rows],
        "errors": [error.__dict__ for error in result.errors],
    }
    typer.echo(
        json.dumps(payload, sort_keys=True, ensure_ascii=False)
        if json_output
        else (
            f"rows={len(result.rows)} errors={len(result.errors)} "
            f"mapping={result.mapping_id}@{result.mapping_version}"
        )
    )
    if result.errors:
        raise typer.Exit(code=1)


@app.command("inspect")
def inspect_artifact(
    path: Path | None = None, json_output: bool = typer.Option(False, "--json")
) -> None:
    if path is None:
        artifacts = sorted(Path("data/parsed_cache").glob("*.json"))
        summary = {"artifact_paths": [str(item) for item in artifacts], "count": len(artifacts)}
        typer.echo(
            json.dumps(summary, sort_keys=True)
            if json_output
            else f"cached_parse_artifacts={len(artifacts)}"
        )
        return
    if not path.is_file():
        typer.echo(f"Artifact does not exist: {path}", err=True)
        raise typer.Exit(code=2)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        typer.echo(f"Artifact is not readable JSON: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2)
        if json_output
        else (
            f"artifact={path} "
            f"keys={','.join(sorted(payload)) if isinstance(payload, dict) else 'non-object'}"
        )
    )


@app.command("run")
def pipeline_run(
    offline: Annotated[bool, typer.Option("--offline")] = False,
    case: Annotated[str, typer.Option("--case")] = ...,  # type: ignore[assignment]
    run_id: Annotated[str, typer.Option("--run-id")] = ...,  # type: ignore[assignment]
    output: Annotated[Path, typer.Option("--output")] = ...,  # type: ignore[assignment]
) -> None:
    """Run the bundled deterministic case offline."""
    if not offline:
        typer.echo("pipeline run requires --offline", err=True)
        raise typer.Exit(code=2)
    try:
        store = RunStore()

        def persist(identifier: str, data: dict[str, object]) -> None:
            store.save(identifier, data)

        services = replace(DefaultServices(), persist=persist)
        result = run_case(_pipeline_fixture(case, run_id), services)
        write_manifest(output, result.manifest)
    except FileExistsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    except (ValueError, KeyError, OSError) as exc:
        typer.echo(f"pipeline run failed: {type(exc).__name__}: {exc}", err=True)
        raise typer.Exit(code=3) from exc
    typer.echo(f"run_id={run_id} state={result.state.value} output={output}")
    if result.state.value != "CALCULATED":
        raise typer.Exit(code=1)


@app.command("verify")
def pipeline_verify(manifest: Path) -> None:
    errors = verify_file(manifest)
    if errors:
        for error in errors:
            typer.echo(error, err=True)
        raise typer.Exit(code=1)
    typer.echo("manifest verified")


@app.command("replay")
def pipeline_replay(run_id: str) -> None:
    from .calculator.engine import calculate_project

    try:
        manifest = RunStore().load(run_id)
    except (OSError, ValueError) as exc:
        typer.echo(f"run unavailable: {type(exc).__name__}", err=True)
        raise typer.Exit(code=2) from exc
    errors = verify_manifest(manifest)
    if errors:
        typer.echo("run manifest failed verification", err=True)
        raise typer.Exit(code=1)
    if not manifest.get("handover"):
        typer.echo("stored handover unavailable", err=True)
        raise typer.Exit(code=3)
    try:
        handover = ValidatedCalculationInput.model_validate(manifest["handover"])
        result = calculate_project(handover)
    except Exception as exc:
        typer.echo(f"replay failed: {type(exc).__name__}: {exc}", err=True)
        raise typer.Exit(code=3) from exc
    typer.echo(
        f"run_id={run_id} handover_hash={manifest['handoverHash']} "
        f"result_hash={canonical_hash(result)}"
    )


def _pipeline_fixture(case_id: str, run_id: str) -> RunInput:
    from .models.calculation import ActivityInput, SelectedMetric

    if case_id not in {"clean-a1-a3", "missing-evidence"}:
        raise ValueError(f"unknown pipeline case: {case_id}")
    digest = "a" * 64
    extraction = {
        "extraction_id": "fixture-extraction",
        "document_id": "synthetic-clean-a1-a3",
        "document_sha256": digest,
        "citations": [
            {
                "citation_id": "fixture-citation",
                "document_id": "synthetic-clean-a1-a3",
                "document_sha256": digest,
            }
        ],
        "lifecycle_values": [
            {"value_raw": "1.25", "value": "1.25", "citation_ids": ["fixture-citation"]}
        ],
    }
    facts = {
        name: True
        for name in (
            "declared_unit",
            "product_variant",
            "method_indicator_boundary",
            "lifecycle_completeness",
            "scenario_selection",
            "factor_data_quality",
            "hybrid_component_overlap",
            "category_policy",
            "acquisition_year",
            "spend_normalization",
            "dimensional_plausibility",
            "lineage_resolution",
            "table_cell_linkage",
            "distinction",
        )
    }
    if case_id == "missing-evidence":
        facts["lineage_resolution"] = False
    metric = SelectedMetric(
        value_id="fixture-value",
        source_document_sha256=digest,
        source_value=Decimal("1.25"),
        source_unit="kg CO2e/piece",
        canonical_unit="kg_CO2e/piece",
        indicator_raw="GWP-total",
        indicator_canonical="GWP-total",
        boundary_raw="A1-A3",
        boundary_canonical="A1-A3",
        scenario_id="reported",
        product_id="fixture-product",
        product_variant_id="fixture-variant",
        citation_ids=("fixture-citation",),
        selection_event_id="event-selection",
    )
    activity = ActivityInput(
        ledger_row_id="fixture-line",
        quantity_raw="1",
        quantity=Decimal("1"),
        purchase_unit_raw="piece",
        purchase_unit_canonical="piece",
        product_variant_id="fixture-variant",
        selected_metric=metric,
        scope_category=ScopeCategory.CATEGORY_1,
        scope_category_event_id="event-category",
        calculation_method=CalculationMethod.SUPPLIER_SPECIFIC,
        calculation_method_event_id="event-method",
        reporting_year=2025,
        method_rationale="synthetic fixture",
        method_policy_version="1",
        factor_boundary_status="cradle_to_gate",
        factor_assurance_status="unknown",
        included_module_ids=("A1-A3",),
        inclusion_event_ids=("event-inclusion",),
    )
    handover = ValidatedCalculationInput(
        handover_id=f"handover-{run_id}",
        project_id="clean-project",
        activities=(activity,),
        requested_aggregation_id="aggregate-clean",
        aggregation_decision_event_id="event-aggregate",
        skill_versions=("construction_epd@1.0.0",),
        schema_version="1.1.0",
        validator_version="1.0.0",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    return RunInput(
        case_id=case_id,
        project_id="clean-project",
        run_id=run_id,
        extraction=extraction,
        handover=handover,
        source_hashes=(digest,),
        facts=facts,
    )


if __name__ == "__main__":
    app()
