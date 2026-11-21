"""Explicit commands for immutable corpus, plan, and project migrations."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

import typer

from ..models.evaluation import AnalysisPlan, PlanAmendment
from ..ui.workspace import _assert_outside_git, load_project, save_project
from .plans import freeze_analysis_plan
from .project import freeze_corpus_manifest

corpus_app = typer.Typer(no_args_is_help=True)
plan_app = typer.Typer(no_args_is_help=True)
split_app = typer.Typer(no_args_is_help=True)
migration_app = typer.Typer(no_args_is_help=True)


@corpus_app.command("freeze")
def corpus_freeze(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
) -> None:
    """Create or reuse an immutable source-free snapshot of corpus inputs."""
    try:
        payload = load_project(project)
        path, manifest = freeze_corpus_manifest(project, payload)
        payload["corpus_manifest_path"] = str(path.relative_to(project))
        save_project(
            project,
            payload,
            event_type="corpus_manifest_frozen",
            summary={"data_version": manifest.data_version},
        )
        typer.echo(
            json.dumps(
                {
                    "status": "complete",
                    "data_version": manifest.data_version,
                    "manifest_path": str(path),
                },
                sort_keys=True,
            )
        )
    except (OSError, ValueError, KeyError) as exc:
        typer.echo(f"corpus freeze failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


def _freeze_arguments(
    project: Path,
    split: str,
    mode: str,
    tiers: list[str],
    skills: list[str],
    metrics: list[str],
    *,
    reason: str | None = None,
    prior_hash: str | None = None,
) -> tuple[dict[str, Any], Path, AnalysisPlan, str]:
    payload = load_project(project)
    path, plan, digest = freeze_analysis_plan(
        project,
        payload,
        split=split,
        mode=mode,
        tiers=tiers,
        skills=skills,
        metrics=metrics,
        reason=reason,
        prior_plan_sha256=prior_hash,
    )
    return payload, path, plan, digest


@plan_app.command("freeze")
def plan_freeze(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
    split: Annotated[str, typer.Option("--split")],
    mode: Annotated[str, typer.Option("--mode", help="primary or ablation")],
    tiers: Annotated[list[str], typer.Option("--tier", help="Repeat for each explicit tier")],
    skills: Annotated[list[str], typer.Option("--skill", help="Repeat for each skill")],
    metrics: Annotated[list[str], typer.Option("--metric", help="Repeat for each metric")],
) -> None:
    """Freeze an immutable plan pinning corpus, tiers, skills, and analysis choices."""
    try:
        payload, path, plan, digest = _freeze_arguments(
            project, split, mode, tiers, skills, metrics
        )
        save_project(
            project,
            payload,
            event_type="analysis_plan_frozen",
            summary={"analysis_plan_sha256": digest, "split": split},
        )
        typer.echo(
            json.dumps(
                {
                    "status": "complete",
                    "plan_id": plan.plan_id,
                    "analysis_plan_sha256": digest,
                    "artifact_path": str(path),
                },
                sort_keys=True,
            )
        )
    except (OSError, ValueError, KeyError) as exc:
        typer.echo(f"analysis plan freeze failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@plan_app.command("amend")
def plan_amend(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
    split: Annotated[str, typer.Option("--split")],
    mode: Annotated[str, typer.Option("--mode", help="primary or ablation")],
    tiers: Annotated[list[str], typer.Option("--tier", help="Repeat for each explicit tier")],
    skills: Annotated[list[str], typer.Option("--skill", help="Repeat for each skill")],
    metrics: Annotated[list[str], typer.Option("--metric", help="Repeat for each metric")],
    reason: Annotated[str, typer.Option("--reason")],
) -> None:
    """Amend a consumed plan after a new corpus and split version are frozen."""
    try:
        prior_project = load_project(project)
        prior_hash = prior_project.get("analysis_plan_sha256")
        prior_path = prior_project.get("analysis_plan_path")
        if not prior_hash or not prior_path:
            raise ValueError("no frozen analysis plan exists to amend")
        prior = json.loads((project / prior_path).read_text(encoding="utf-8"))
        payload, path, plan, digest = _freeze_arguments(
            project,
            split,
            mode,
            tiers,
            skills,
            metrics,
            reason=reason,
            prior_hash=str(prior_hash),
        )
        corpus_path = project / payload["active_corpus_manifest"]
        amendment = PlanAmendment(
            amendment_id=str(uuid4()),
            prior_plan_sha256=str(prior_hash),
            new_plan_sha256=digest,
            prior_corpus_sha256=str(prior["corpus_manifest_sha256"]),
            new_corpus_sha256=sha256(corpus_path.read_bytes()).hexdigest(),
            prior_split_sha256=str(prior["split_manifest_sha256"]),
            new_split_sha256=str(plan.split_manifest_sha256),
            reason=reason,
            created_at=datetime.now(UTC),
        )
        amendment_path = project / "plans" / f"amendment-{amendment.amendment_id}.json"
        amendment_path.write_text(
            json.dumps(amendment.model_dump(mode="json"), sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        payload["last_plan_amendment_path"] = str(amendment_path.relative_to(project))
        save_project(
            project,
            payload,
            event_type="analysis_plan_amended",
            summary={"amendment_id": amendment.amendment_id, "reason": reason},
        )
        typer.echo(
            json.dumps(
                {
                    "status": "complete",
                    "plan_id": plan.plan_id,
                    "analysis_plan_sha256": digest,
                    "amendment_id": amendment.amendment_id,
                    "artifact_path": str(amendment_path),
                },
                sort_keys=True,
            )
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        typer.echo(f"analysis plan amendment failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@split_app.command("amend")
def split_amend(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
    assignments_file: Annotated[Path, typer.Option("--assignments", exists=True, dir_okay=False)],
    reason: Annotated[str, typer.Option("--reason")],
) -> None:
    """Create a new immutable split version with a documented amendment reason."""
    try:
        payload = load_project(project)
        assignments = json.loads(assignments_file.read_text(encoding="utf-8"))
        if isinstance(assignments, dict):
            assignments = assignments.get("assignments")
        if not isinstance(assignments, list) or not assignments:
            raise ValueError("assignments file must contain a non-empty assignment list")
        families: dict[str, set[str]] = {}
        case_ids = set()
        for item in assignments:
            if not isinstance(item, dict) or not all(
                item.get(field) for field in ("case_id", "family_id", "split")
            ):
                raise ValueError("each split assignment needs case_id, family_id, and split")
            if item["split"] not in {"development", "validation", "held_out_test"}:
                raise ValueError("amended splits may contain development/validation/held_out_test")
            if item["case_id"] in case_ids:
                raise ValueError("split assignment case IDs must be unique")
            case_ids.add(item["case_id"])
            families.setdefault(str(item["family_id"]), set()).add(str(item["split"]))
        if any(len(value) > 1 for value in families.values()):
            raise ValueError("a family cannot cross split boundaries")
        prior_hash = payload.get("split_manifest_sha256")
        split_payload = {
            "version": "2",
            "supersedes_split_sha256": prior_hash,
            "amendment_reason": reason,
            "assignments": sorted(assignments, key=lambda item: item["case_id"]),
        }
        body = json.dumps(split_payload, sort_keys=True, separators=(",", ":")).encode()
        digest = sha256(body).hexdigest()
        path = project / "splits" / f"{digest}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.read_bytes() != body:
            raise ValueError("split artifacts are immutable")
        if not path.exists():
            path.write_bytes(body)
        payload["split_assignments"] = assignments
        payload["split_frozen"] = True
        payload["split_manifest_sha256"] = digest
        payload["split_manifest_path"] = str(path.relative_to(project))
        payload.setdefault("split_amendments", []).append(
            {"prior_split_sha256": prior_hash, "new_split_sha256": digest, "reason": reason}
        )
        save_project(
            project,
            payload,
            event_type="family_split_amended",
            summary={"split_manifest_sha256": digest, "reason": reason},
        )
        typer.echo(
            json.dumps(
                {"status": "complete", "split_sha256": digest, "artifact_path": str(path)},
                sort_keys=True,
            )
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        typer.echo(f"split amendment failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@migration_app.command("migrate")
def migrate(
    project: Annotated[Path, typer.Option("--project", exists=True, file_okay=False)],
    output: Annotated[Path, typer.Option("--output")],
) -> None:
    """Copy a project workspace forward to the current contract version."""
    try:
        paths = migrate_project_copy(project, output)
        typer.echo(json.dumps({"status": "complete", **paths}, sort_keys=True))
    except (OSError, ValueError, KeyError) as exc:
        typer.echo(f"project migration failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


def migrate_project_copy(source: Path, destination: Path) -> dict[str, str]:
    """Copy a 0.2.0 workspace, upgrade its project metadata, and preserve source bytes."""
    source = source.expanduser().resolve()
    destination = _assert_outside_git(destination)
    if destination == source or source in destination.parents:
        raise ValueError("migration output cannot be the source workspace or a child of it")
    if destination.exists():
        raise ValueError("migration destination already exists")
    old = load_project(source)
    if old.get("contract_version") != "0.2.0":
        raise ValueError("only project contract 0.2.0 requires this migration")
    shutil.copytree(source, destination)
    upgraded = load_project(destination)
    upgraded["contract_version"] = "0.2.1"
    upgraded["workspace_uri"] = str(destination)
    upgraded["retention_policy"]["workspace_uri"] = str(destination)
    upgraded["migration_history"] = [
        {
            "from": "0.2.0",
            "to": "0.2.1",
            "legacy_project_sha256": sha256((source / "project.json").read_bytes()).hexdigest(),
            "migrated_at": datetime.now(UTC).isoformat(),
            "unmapped_fields": [],
        }
    ]
    manifest_path, _ = freeze_corpus_manifest(destination, upgraded)
    upgraded["corpus_manifest_path"] = str(manifest_path.relative_to(destination))
    save_project(
        destination,
        upgraded,
        event_type="project_contract_migrated",
        summary={"from": "0.2.0", "to": "0.2.1"},
    )
    return {"project": str(destination / "project.json"), "corpus_manifest": str(manifest_path)}
