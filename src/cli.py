"""Command line entry point for version and contract checks."""

from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

from .calculator.engine import calculate_line
from .contracts import build_json_schemas, validate_contract_bundle
from .models.calculation import ActivityInput, SelectedMetric
from .models.enums import CalculationMethod, ScopeCategory

app = typer.Typer(no_args_is_help=True, invoke_without_command=True)
contracts_app = typer.Typer(no_args_is_help=True, invoke_without_command=True)
calc_app = typer.Typer(no_args_is_help=True)
app.add_typer(contracts_app, name="contracts")
app.add_typer(calc_app, name="calc")
VERSION = "0.1.0"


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


if __name__ == "__main__":
    app()
