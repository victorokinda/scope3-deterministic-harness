"""Streamlit auditor workbench. Runs entirely against local captured artifacts."""

import importlib
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from src.evaluation.project_runner import execute_project_evaluation
from src.evaluation.reporting import generate_run_reports, verify_run_artifacts
from src.ingestion.fingerprint import sha256_file
from src.models.evaluation import TierProfile
from src.ui.workspace import (
    DOCUMENT_MEDIA,
    REPOSITORY_ROOT,
    append_annotation,
    append_event,
    create_project,
    default_workspace_path,
    import_ledger,
    ingest_document,
    load_project,
    purge_source,
    save_project,
)

SUPPORTED_DOCUMENT_SUFFIXES = set(DOCUMENT_MEDIA)
SUPPORTED_LEDGER_SUFFIXES = {".csv", ".json"}


def inventory_folder(folder: Path) -> list[dict[str, str]]:
    """List local names and types only; this selector never reads source bytes."""
    if not folder.is_dir():
        return []
    rows = []
    for path in sorted(folder.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if path.is_file():
            relative_path = path.relative_to(folder).as_posix()
            rows.append(
                {
                    "name": relative_path,
                    "status": "selected_supported"
                    if path.suffix.lower() in SUPPORTED_DOCUMENT_SUFFIXES
                    else "unsupported",
                    "type": path.suffix.lower() or "no extension",
                }
            )
    return rows


def _load_ledger_rows(root: Path, project: dict[str, Any]) -> dict[str, Any] | None:
    ledger = project.get("ledger")
    if not isinstance(ledger, dict) or not ledger.get("data_path"):
        return None
    path = root / str(ledger["data_path"])
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _annotation_history(root: Path, case_id: str) -> list[dict[str, Any]]:
    from hashlib import sha256

    case_key = sha256(case_id.encode("utf-8")).hexdigest()[:24]
    directory = root / "annotations" / "records" / case_key
    records = [json.loads(path.read_text(encoding="utf-8")) for path in directory.glob("*.json")]
    return sorted(records, key=lambda record: int(record["passes"][0]["pass_number"]))


def _pick_local_directory(initial_dir: Path | None = None) -> str | None:
    """Open a native folder dialog on the machine running the Streamlit server."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise RuntimeError(
            "The native folder picker is unavailable. Enter the server-local path in the field."
        ) from exc

    try:
        window = tk.Tk()
        window.withdraw()
        window.attributes("-topmost", True)
        try:
            chosen = filedialog.askdirectory(
                initialdir=str(initial_dir) if initial_dir and initial_dir.is_dir() else None,
                mustexist=True,
                title="Choose a local folder",
            )
        finally:
            window.destroy()
    except tk.TclError as exc:
        raise RuntimeError(
            "The native folder picker needs a desktop session on the machine running Streamlit. "
            "Enter the server-local path in the field instead."
        ) from exc
    return chosen or None


def _pick_local_file(initial_dir: Path | None = None) -> str | None:
    """Open a native file dialog on the machine running the Streamlit server."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise RuntimeError(
            "The native file picker is unavailable. Enter the server-local path in the field."
        ) from exc
    try:
        window = tk.Tk()
        window.withdraw()
        window.attributes("-topmost", True)
        try:
            chosen = filedialog.askopenfilename(
                initialdir=str(initial_dir) if initial_dir and initial_dir.is_dir() else None,
                filetypes=[("Ledger files", "*.csv *.json"), ("All files", "*.*")],
                title="Choose a CSV or JSON ledger",
            )
        finally:
            window.destroy()
    except tk.TclError as exc:
        raise RuntimeError(
            "The native file picker needs a desktop session on the machine running Streamlit. "
            "Enter the server-local path in the field instead."
        ) from exc
    return chosen or None


def _workspace_input_layout(root: Path) -> tuple[Path, Path]:
    """Resolve conventional input folders without confusing them with app storage."""
    raw_documents = root / "raw_documents"
    if raw_documents.is_dir():
        document_folder = raw_documents
    elif any(
        path.is_file() and path.suffix.casefold() in SUPPORTED_DOCUMENT_SUFFIXES
        for path in root.iterdir()
    ):
        document_folder = root
    else:
        document_folder = raw_documents

    ledger_folder = root / "ledger"
    return document_folder, ledger_folder if ledger_folder.is_dir() else root


def _find_workspace_ledgers(folder: Path) -> list[Path]:
    """Find likely input ledgers while skipping project-generated ledger artifacts."""
    if not folder.is_dir():
        return []
    found = []
    for path in folder.rglob("*"):
        if not path.is_file() or path.suffix.casefold() not in SUPPORTED_LEDGER_SUFFIXES:
            continue
        relative_parts = path.relative_to(folder).parts
        if any(part.casefold() in {"rows", "source"} for part in relative_parts[:-1]):
            continue
        found.append(path.resolve())
    return sorted(found, key=lambda path: path.as_posix().casefold())


def _write_profile_form(st: Any, root: Path, project: dict[str, Any], tier: str) -> None:
    prior = project.get("tiers", {}).get(tier, {})
    st.markdown(f"#### {tier}")
    with st.form(f"profile-{tier}"):
        provider = st.selectbox(
            f"Provider for {tier}",
            ["", "openai", "openai-compatible", "local", "mock"],
            index=["", "openai", "openai-compatible", "local", "mock"].index(
                prior.get("provider", "")
            ),
            key=f"provider-{tier}",
        )
        model_id = st.text_input(
            "Exact model ID", value=prior.get("model_id", ""), key=f"id-{tier}"
        )
        model_version = st.text_input(
            "Pinned model version/digest",
            value=prior.get("model_version", ""),
            key=f"version-{tier}",
        )
        runtime_version = st.text_input(
            "Pinned runtime version",
            value=prior.get("runtime_version", ""),
            key=f"runtime-version-{tier}",
        )
        endpoint = st.text_input(
            "Endpoint URL (optional for OpenAI; required for compatible/local)",
            value=prior.get("endpoint", ""),
            key=f"endpoint-{tier}",
        )
        key_env = st.text_input(
            "API key environment variable name (name only; value is never stored)",
            value=prior.get("api_key_env", f"SCOPE3_TIER_{tier.upper()}_API_KEY"),
            key=f"key-env-{tier}",
        )
        seed_text = st.text_input(
            "Seed (leave blank when unsupported)",
            value=str(prior.get("controls_configured", {}).get("seed") or ""),
            key=f"seed-{tier}",
        )
        controls_supported = st.multiselect(
            "Controls this exact provider/model/runtime supports",
            ["temperature", "seed", "structured_output"],
            default=list(prior.get("controls_supported", [])),
            key=f"supported-controls-{tier}",
        )
        use_cost = st.checkbox(
            "Record dated cost schedule", value=bool(prior.get("cost_schedule")), key=f"cost-{tier}"
        )
        cost_cols = st.columns(4)
        prior_cost = prior.get("cost_schedule") or {}
        cost_date = cost_cols[0].text_input(
            "Price effective date (YYYY-MM-DD)",
            value=str(prior_cost.get("effective_date", "")),
            key=f"cost-date-{tier}",
        )
        currency = cost_cols[1].text_input(
            "Currency", value=prior_cost.get("currency", "USD"), key=f"currency-{tier}"
        )
        input_rate = cost_cols[2].text_input(
            "Input price / 1M tokens",
            value=str(prior_cost.get("input_per_million") or ""),
            key=f"input-cost-{tier}",
        )
        output_rate = cost_cols[3].text_input(
            "Output price / 1M tokens",
            value=str(prior_cost.get("output_per_million") or ""),
            key=f"output-cost-{tier}",
        )
        cost_source = st.text_input(
            "Price source reference",
            value=prior_cost.get("source_reference", ""),
            key=f"price-source-{tier}",
        )
        cost_hash = st.text_input(
            "Price source SHA-256",
            value=prior_cost.get("source_sha256", ""),
            key=f"price-hash-{tier}",
        )
        submitted = st.form_submit_button(f"Save {tier} profile")
    if not submitted:
        return
    try:
        if provider not in {"openai", "openai-compatible", "local", "mock"}:
            raise ValueError("select an explicit provider")
        if provider in {"openai-compatible", "local"} and not endpoint.strip():
            raise ValueError(f"{provider} requires an explicit endpoint URL")
        if provider in {"openai", "openai-compatible"}:
            import re

            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key_env.strip()):
                raise ValueError("enter an environment-variable name, never a credential value")
        if endpoint.strip():
            from urllib.parse import urlsplit

            parsed_endpoint = urlsplit(endpoint.strip())
            if (
                not parsed_endpoint.scheme
                or not parsed_endpoint.netloc
                or parsed_endpoint.username
                or parsed_endpoint.password
                or parsed_endpoint.query
                or parsed_endpoint.fragment
            ):
                raise ValueError(
                    "endpoint must be a URL without embedded credentials, query, or fragment"
                )
        profile = {
            "tier_id": tier,
            "display_name": tier.replace("_", " ").title(),
            "provider": provider,
            "model_id": model_id,
            "model_version": model_version,
            "runtime_name": "instructor-openai-compatible"
            if provider in {"openai", "openai-compatible", "local"}
            else "explicit-mock",
            "runtime_version": runtime_version,
            "endpoint_class": "remote" if provider in {"openai", "openai-compatible"} else provider,
            "explicit_classification": True,
            "controls_supported": controls_supported,
            "controls_configured": {},
            "api_key_env": key_env.strip() if provider in {"openai", "openai-compatible"} else None,
            "endpoint": endpoint.strip() or None,
        }
        if provider != "mock" and not {"temperature", "structured_output"}.issubset(
            controls_supported
        ):
            raise ValueError("this adapter requires temperature and structured output support")
        if "temperature" in controls_supported:
            profile["controls_configured"]["temperature"] = "0"
        if seed_text.strip():
            if "seed" not in controls_supported:
                raise ValueError("a seed value requires seed support to be declared")
            profile["controls_configured"]["seed"] = int(seed_text)
        if "structured_output" in controls_supported:
            profile["controls_configured"]["structured_output"] = True
        if use_cost:
            from datetime import date
            from decimal import Decimal

            if not cost_date or not cost_source or len(cost_hash) != 64:
                raise ValueError(
                    "cost schedule requires effective date, source reference, and SHA-256"
                )
            profile["cost_schedule"] = {
                "source_reference": cost_source,
                "source_sha256": cost_hash,
                "effective_date": date.fromisoformat(cost_date).isoformat(),
                "currency": currency,
                "input_per_million": str(Decimal(input_rate)) if input_rate else None,
                "output_per_million": str(Decimal(output_rate)) if output_rate else None,
            }
        TierProfile.model_validate(
            {key: value for key, value in profile.items() if key not in {"api_key_env", "endpoint"}}
        )
        project.setdefault("tiers", {})[tier] = profile
        save_project(
            root,
            project,
            event_type="tier_profile_saved",
            summary={"tier_id": tier, "provider": provider, "model_id": model_id},
        )
        st.success(f"Saved {tier} profile. Credential value was not read or stored.")
    except (ValueError, ValidationError) as exc:
        st.error(f"Profile not saved: {exc}")


def main() -> None:
    """Render the local project workflow; side effects require explicit button actions."""
    try:
        st = importlib.import_module("streamlit")
    except ImportError as exc:
        raise RuntimeError("Install the optional ui extra to launch the workbench") from exc
    st.set_page_config(page_title="Scope 3 Auditor Workbench", layout="wide")
    st.title("Scope 3 Auditor Workbench")
    st.caption("Local-only project workflow · synthetic fixtures are not benchmark evidence")
    st.info(
        "Paths are local to this machine. Source bytes are excluded from exports by default. "
        "Local reviewer/annotator IDs are attribution, not authenticated identity."
    )
    default_path = str(default_workspace_path())
    with st.sidebar:
        st.subheader("Project")
        st.session_state.setdefault("project_path", default_path)
        if st.button("Choose workspace folder", icon=":material/folder_open:"):
            try:
                chosen = _pick_local_directory(Path(st.session_state["project_path"]))
                if chosen:
                    st.session_state["project_path"] = chosen
            except RuntimeError as exc:
                st.error(str(exc))
        root_text = st.text_input("Workspace directory", key="project_path")
        root = Path(root_text).expanduser().resolve()
        project_name = st.text_input("Project name", value=root.name)
        if st.button("Create or open project"):
            try:
                st.session_state["project_path"] = str(root)
                create_project(root, project_name)
                st.success("Project workspace ready.")
                st.rerun()
            except OSError as exc:
                st.error(f"Workspace blocked: {type(exc).__name__}")
    project = None
    try:
        project = load_project(root)
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    if project is None:
        st.warning("Create or open a local project to begin. No workspace is created on render.")
        return
    project_id = str(project["project_id"])
    if st.session_state.get("input_layout_workspace") != str(root):
        default_documents, default_ledger = _workspace_input_layout(root)
        st.session_state["document_folder"] = str(default_documents)
        candidates = _find_workspace_ledgers(default_ledger)
        st.session_state["ledger_file"] = str(candidates[0]) if len(candidates) == 1 else ""
        st.session_state["input_layout_workspace"] = str(root)
        st.session_state["ledger_folder"] = str(default_ledger)
    tab_project, tab_intake, tab_annotation, tab_evaluation, tab_review, tab_results = st.tabs(
        [
            "Project setup",
            "Intake, parse, pair",
            "Gold annotation",
            "Evaluation",
            "Review and calculation",
            "Results and exports",
        ]
    )
    with tab_project:
        st.subheader(project["name"])
        st.caption(f"Project ID: `{project_id}` · workspace: `{root}`")
        with st.form("project-settings"):
            owner_id = st.text_input(
                "Project owner / first annotator ID",
                value=project.get("annotators", {}).get("owner_id", ""),
            )
            additional = st.text_input(
                "Additional annotator IDs (comma separated)",
                value=", ".join(project.get("annotators", {}).get("additional_ids", [])),
            )
            delay_days = st.number_input(
                "Second-pass delay in days (pass is started manually)",
                min_value=0,
                value=int(project.get("annotation_delay_days") or 0),
            )
            taxonomy_version = st.text_input(
                "Complexity taxonomy version",
                value=project.get("complexity_taxonomy_version") or "",
                disabled=bool(project.get("split_frozen")),
                help="Set after document discovery and freeze before final sample/split selection.",
            )
            complexity_classes = st.text_input(
                "Complexity classes (comma separated)",
                value=", ".join(project.get("complexity_classes", [])),
                disabled=bool(project.get("split_frozen")),
                help="Project-defined classes; record only after corpus discovery.",
            )
            retention_days = st.number_input(
                "Fixed retention days (0 means retain while replayable + owner disposition)",
                min_value=0,
                value=int(project.get("retention_policy", {}).get("retention_days") or 0),
            )
            external_enabled = st.checkbox(
                "Authorize external provider processing",
                value=bool(project.get("external_processing", {}).get("enabled", False)),
            )
            external_actor = st.text_input(
                "Local authorizer ID",
                value=project.get("external_processing", {}).get("authorized_by", ""),
            )
            external_scope = st.text_input(
                "Authorization scope", value=project.get("external_processing", {}).get("scope", "")
            )
            settings_save = st.form_submit_button("Save project settings")
        if settings_save:
            if external_enabled and (not external_actor.strip() or not external_scope.strip()):
                st.error("External authorization requires a local authorizer ID and scope.")
            else:
                classes = [item.strip() for item in complexity_classes.split(",") if item.strip()]
                if classes and not taxonomy_version.strip():
                    st.error("Complexity classes require a taxonomy version.")
                    st.stop()
                project["annotators"] = {
                    "owner_id": owner_id.strip(),
                    "additional_ids": [v.strip() for v in additional.split(",") if v.strip()],
                }
                project["annotation_delay_days"] = int(delay_days)
                project["complexity_taxonomy_version"] = taxonomy_version.strip() or None
                project["complexity_classes"] = list(dict.fromkeys(classes))
                project["retention_policy"]["retention_days"] = int(retention_days) or None
                project["external_processing"] = {"enabled": external_enabled}
                if external_enabled:
                    from datetime import UTC, datetime

                    project["external_processing"].update(
                        {
                            "authorized_by": external_actor.strip(),
                            "authorized_at": datetime.now(UTC).isoformat(),
                            "scope": external_scope.strip(),
                        }
                    )
                save_project(
                    root,
                    project,
                    event_type="project_settings_saved",
                    summary={
                        "external_processing_enabled": external_enabled,
                        "retention_days": int(retention_days) or None,
                    },
                )
                st.success("Settings saved.")
        docs = project.get("documents", [])
        ledger = project.get("ledger")
        paired = project.get("pairing")
        ann_count = len(list((root / "annotations" / "records").glob("*/*.json")))
        run_count = len(list((root / "runs").glob("*/run_manifest.json")))
        for label, ready, blocker in [
            ("Project", True, ""),
            ("Document intake and parse", bool(docs), "No registered documents"),
            (
                "Ledger validation and pairing",
                bool(ledger and paired),
                "Import a ledger and pair rows",
            ),
            ("Gold annotation", ann_count > 0, "No annotation passes saved"),
            ("Evaluation", run_count > 0, "Configure profiles, split, and launch explicitly"),
            (
                "Review and calculation",
                False,
                "Requires a model prediction and approved validated handover",
            ),
            ("Results and exports", run_count > 0, "No saved runs"),
        ]:
            st.write(
                f"**{label}:** {'ready' if ready else 'blocked / not run'}"
                + (f" · {blocker}" if blocker else "")
            )
        st.markdown(
            "**Source retention**: retain while replayable; owner disposition before purge. "
            "Exports exclude source bytes and raw ledger rows."
        )
        purge_candidates = [doc for doc in docs if not doc.get("source_purged")]
        if purge_candidates:
            st.subheader("Owner disposition and source purge")
            st.caption(
                "Purge removes registered source bytes and parsed text. Linked runs remain "
                "immutable and source replay becomes unavailable. This local owner ID is not "
                "authenticated identity."
            )
            purge_doc = st.selectbox(
                "Source to purge after disposition",
                purge_candidates,
                format_func=lambda item: (
                    f"{item.get('original_filename')} · {item.get('sha256', '')[:12]}"
                ),
            )
            disposition_owner = st.text_input("Configured owner ID for disposition")
            disposition_text = st.text_area("Written owner disposition / purge rationale")
            purge_confirmation = st.text_input('Type "PURGE" to confirm source removal')
            if st.button("Record disposition and purge source"):
                try:
                    result = purge_source(
                        root,
                        project,
                        document_id=str(purge_doc["document_id"]),
                        owner_id=disposition_owner,
                        disposition=disposition_text,
                        confirmation=purge_confirmation,
                    )
                    st.success(
                        "Owner disposition recorded. Source bytes removed: "
                        f"{result['source_bytes_removed']}; parsed evidence removed: "
                        f"{result['parsed_evidence_removed']}."
                    )
                    st.rerun()
                except ValueError as exc:
                    st.error(f"Source purge blocked: {exc}")
    with tab_intake:
        st.subheader("Document folder selection and inventory")
        st.caption("Detected workspace inputs: documents and ledger are selected independently.")
        if st.button("Choose document folder", icon=":material/folder_open:"):
            try:
                chosen = _pick_local_directory(Path(st.session_state["document_folder"]))
                if chosen:
                    st.session_state["document_folder"] = chosen
            except RuntimeError as exc:
                st.error(str(exc))
        source_text = st.text_input("Local document folder", key="document_folder")
        source_folder = Path(source_text).expanduser().resolve() if source_text.strip() else None
        inventory = inventory_folder(source_folder) if source_folder else []
        existing = {
            doc.get("source_reference", doc.get("original_filename"))
            for doc in project.get("documents", [])
        }
        rows = []
        complexity_options = ["unclassified", *project.get("complexity_classes", [])]
        for entry in inventory:
            supported = entry["status"] == "selected_supported"
            already = entry["name"] in existing
            rows.append(
                {
                    "select": supported and not already,
                    "filename": entry["name"],
                    "format": entry["type"],
                    "complexity_class": "unclassified",
                    "status": "already registered" if already else entry["status"],
                    "category": "unknown",
                    "evidence_class": "unclassified",
                    "rights_status": "unknown",
                    "access_basis": "owner_provided",
                    "evaluation_eligible": False,
                    "source_reference": entry["name"],
                    "terms_reference": "",
                    "terms_sha256": "",
                    "restrictions": "",
                    "source_url": "",
                    "retrieved_at": "",
                }
            )
        if rows:
            edited = st.data_editor(
                rows,
                width="stretch",
                hide_index=True,
                num_rows="fixed",
                column_config={
                    "select": st.column_config.CheckboxColumn("Import", default=False),
                    "category": st.column_config.SelectboxColumn(
                        "Category", options=["unknown", "construction_epd", "it_equipment_pcf"]
                    ),
                    "complexity_class": st.column_config.SelectboxColumn(
                        "Complexity class", options=complexity_options
                    ),
                    "evidence_class": st.column_config.SelectboxColumn(
                        "Evidence class", options=["unclassified", "real", "synthetic"]
                    ),
                    "rights_status": st.column_config.SelectboxColumn(
                        "Rights/terms status",
                        options=["unknown", "open", "restricted", "unresolved", "not_applicable"],
                    ),
                    "access_basis": st.column_config.SelectboxColumn(
                        "Access basis",
                        options=[
                            "owner_provided",
                            "publicly_accessible",
                            "licensed",
                            "contractual",
                            "other_authorized",
                        ],
                    ),
                },
                key="document-inventory",
            )
        else:
            edited = []
            st.info("Enter a readable local directory. Unsupported files remain visible.")
        parser_name = st.selectbox("PDF parser", ["pymupdf", "docling"], index=0)
        if st.button("Register and parse selected sources", disabled=not edited):
            count = 0
            for row in edited:
                if not row["select"] or row["status"] == "already registered":
                    continue
                try:
                    record = ingest_document(
                        root,
                        source_folder / row["filename"],
                        category=row["category"],
                        rights_status=row["rights_status"],
                        access_basis=row["access_basis"],
                        evaluation_eligible=bool(row["evaluation_eligible"]),
                        restrictions=row["restrictions"],
                        source_reference=row["source_reference"],
                        authorization_id=f"local-project-{project_id}",
                        terms_reference=row["terms_reference"],
                        terms_sha256=row["terms_sha256"],
                        source_url=row["source_url"],
                        retrieved_at=row["retrieved_at"],
                        parser_name=parser_name,
                    )
                    record["evidence_class"] = row["evidence_class"]
                    record["complexity_class"] = (
                        None
                        if row["complexity_class"] == "unclassified"
                        else row["complexity_class"]
                    )
                    project["documents"].append(record)
                    from src.models.evaluation import SourceRightsRecord

                    project.setdefault("source_rights", []).append(
                        SourceRightsRecord.model_validate(record["rights_record"]).model_dump(
                            mode="json"
                        )
                    )
                    append_event(
                        root,
                        "document_ingested",
                        {
                            "document_id": record["document_id"],
                            "sha256": record["sha256"],
                            "parse_status": record["parse_status"],
                            "rights_status": record["rights_status"],
                            "evidence_class": row["evidence_class"],
                        },
                    )
                    count += 1
                except Exception as exc:
                    append_event(
                        root,
                        "document_intake_failed",
                        {"filename": row["filename"], "error_type": type(exc).__name__},
                    )
                    st.error(f"{row['filename']}: {type(exc).__name__} — import/parse failed")
            if count:
                save_project(
                    root,
                    project,
                    event_type="document_inventory_updated",
                    summary={"registered_count": count},
                )
                st.success(f"Registered {count} source(s); parse failures remain in the inventory.")
                st.rerun()
        st.subheader("Registered document and parse status")
        st.dataframe(
            [
                {
                    "filename": d.get("original_filename"),
                    "category": d.get("category"),
                    "evidence class": d.get("evidence_class", "unknown"),
                    "source hash": d.get("sha256"),
                    "parse": d.get("parse_status"),
                    "failure/blocker": d.get("parse_error") or "—",
                    "rights": d.get("rights_status"),
                    "eligible": d.get("evaluation_eligible"),
                }
                for d in project.get("documents", [])
            ],
            width="stretch",
            hide_index=True,
        )
        for doc in project.get("documents", []):
            with st.expander(
                f"Source evidence · {doc.get('original_filename')} · {doc.get('sha256', '')[:12]}"
            ):
                st.write({key: value for key, value in doc.items() if key not in {"raw_values"}})
                if doc.get("parse_artifact"):
                    parse_path = root / doc["parse_artifact"]
                    if parse_path.is_file():
                        parse_obj = json.loads(parse_path.read_text(encoding="utf-8"))
                        st.json(parse_obj)
        st.subheader("Ledger selection and row validation")
        ledger_folder = Path(st.session_state["ledger_folder"])
        st.caption(f"Ledger folder: `{ledger_folder}`")
        if st.button("Choose ledger file", icon=":material/description:"):
            try:
                chosen = _pick_local_file(ledger_folder)
                if chosen:
                    st.session_state["ledger_file"] = chosen
                    st.session_state["detected-ledger-choice"] = chosen
            except RuntimeError as exc:
                st.error(str(exc))
        detected_ledgers = _find_workspace_ledgers(ledger_folder)
        if len(detected_ledgers) > 1:
            ledger_options = [""] + [str(path) for path in detected_ledgers]
            current_ledger = st.session_state.get("ledger_file", "")
            if current_ledger not in ledger_options:
                current_ledger = ""
            selected_ledger = st.selectbox(
                "Detected workspace ledgers",
                ledger_options,
                index=ledger_options.index(current_ledger),
                key="detected-ledger-choice",
            )
            if selected_ledger:
                st.session_state["ledger_file"] = selected_ledger
        ledger_text = st.text_input("Ledger file path (CSV or JSON)", key="ledger_file")
        ledger_path = Path(ledger_text).expanduser() if ledger_text.strip() else None
        st.caption(
            "SPEC_01 ledgers: UTF-8 CSV or JSON array. Header maps use exact, versioned aliases."
        )
        ledger_data: dict[str, Any] | None
        ledger_evidence_class = st.selectbox(
            "Ledger evidence class", ["unclassified", "real", "synthetic"], index=0
        )
        if st.button(
            "Import and validate ledger",
            disabled=not ledger_path or not ledger_path.is_file(),
        ):
            try:
                imported_ledger = import_ledger(
                    root,
                    ledger_path,
                    REPOSITORY_ROOT / "specs/contracts/ledger_header_map.v1.json",
                )
                data_path = root / "ledger" / "rows" / f"{imported_ledger['source_sha256']}.json"
                project["ledger"] = {
                    key: imported_ledger[key]
                    for key in (
                        "source_filename",
                        "source_sha256",
                        "source_reference",
                        "mapping_id",
                        "mapping_version",
                        "imported_at",
                        "status",
                    )
                }
                project["ledger"]["data_path"] = str(data_path.relative_to(root))
                project["ledger"]["evidence_class"] = ledger_evidence_class
                project.setdefault("ledger_imports", []).append(
                    {
                        key: imported_ledger[key]
                        for key in (
                            "source_filename",
                            "source_sha256",
                            "source_reference",
                            "mapping_id",
                            "mapping_version",
                            "imported_at",
                            "status",
                        )
                    }
                )
                save_project(
                    root,
                    project,
                    event_type="ledger_imported",
                    summary={
                        "source_sha256": imported_ledger["source_sha256"],
                        "row_count": len(imported_ledger["rows"]),
                        "error_count": len(imported_ledger["errors"]),
                    },
                )
                st.success(
                    f"Validated {len(imported_ledger['rows'])} rows; "
                    f"{len(imported_ledger['errors'])} row errors remain visible."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Ledger import failed: {type(exc).__name__}: {exc}")
        ledger_data = _load_ledger_rows(root, project)
        if ledger_data:
            st.write(
                f"Ledger `{ledger_data['source_filename']}` · {ledger_data['status']} · "
                f"hash `{ledger_data['source_sha256']}`"
            )
            st.dataframe(
                [
                    {
                        "row": row["source_row_number"],
                        "row ID": row["ledger_row_id"],
                        "description": row["description"],
                        "quantity": row["quantity_raw"],
                        "unit": row["purchase_unit_raw"],
                        "document IDs": ", ".join(row["document_ids"]),
                    }
                    for row in ledger_data["rows"]
                ],
                width="stretch",
                hide_index=True,
            )
            if ledger_data["errors"]:
                st.error("Invalid rows are not hidden.")
                st.dataframe(ledger_data["errors"], width="stretch", hide_index=True)
            docs_ready = [d for d in project["documents"] if d.get("parse_status") == "parsed"]
            st.subheader("Document-to-row pairing")
            pair_rows = []
            doc_ids = [d["document_id"] for d in docs_ready]
            prior_pairs = {}
            if project.get("pairing"):
                prior_pair_path = root / project["pairing"]["path"]
                if prior_pair_path.is_file():
                    prior_pairs = {
                        item["ledger_row_id"]: item.get("document_id") or ""
                        for item in json.loads(prior_pair_path.read_text(encoding="utf-8"))["pairs"]
                    }
            for row in ledger_data["rows"]:
                source_doc_ids = [value for value in row["document_ids"] if value in doc_ids]
                default_doc = prior_pairs.get(row["ledger_row_id"], "")
                if not default_doc and len(source_doc_ids) == 1:
                    default_doc = source_doc_ids[0]
                pair_rows.append(
                    {
                        "ledger_row_id": row["ledger_row_id"],
                        "selected_document_id": default_doc,
                        "state": "needs explicit pairing",
                    }
                )
            if pair_rows:
                paired_rows = st.data_editor(
                    pair_rows,
                    width="stretch",
                    hide_index=True,
                    num_rows="fixed",
                    column_config={
                        "selected_document_id": st.column_config.SelectboxColumn(
                            "Document ID", options=[""] + doc_ids, required=False
                        )
                    },
                    key="pairing-grid",
                )
                if st.button("Validate and save pairings"):
                    by_row = {row["ledger_row_id"]: row for row in ledger_data["rows"]}
                    pairs = [
                        {
                            "ledger_row_id": item["ledger_row_id"],
                            "document_id": item["selected_document_id"] or None,
                            "state": "paired"
                            if item["selected_document_id"] in doc_ids
                            else "blocked",
                            "reason": ""
                            if item["selected_document_id"] in doc_ids
                            else "No explicit document pairing",
                        }
                        for item in paired_rows
                    ]
                    missing = [pair["ledger_row_id"] for pair in pairs if not pair["document_id"]]
                    pair_version = len(project.get("ledger_imports", []))
                    pairing_path = root / "pairings" / f"pairing-v{pair_version}.json"
                    if pairing_path.exists():
                        pairing_path = (
                            root / "pairings" / f"pairing-v{pair_version}-{uuid4().hex[:8]}.json"
                        )
                    payload = {
                        "version": pair_version,
                        "created_at": __import__("datetime")
                        .datetime.now(__import__("datetime").UTC)
                        .isoformat(),
                        "ledger_sha256": project["ledger"]["source_sha256"],
                        "pairs": pairs,
                        "row_count": len(by_row),
                        "blocked_count": len(missing),
                    }
                    pairing_path.write_text(
                        json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8"
                    )
                    project["pairing"] = {
                        "path": str(pairing_path.relative_to(root)),
                        "version": pair_version,
                        "blocked_count": len(missing),
                    }
                    save_project(
                        root,
                        project,
                        event_type="pairings_saved",
                        summary={
                            "pairing_version": pair_version,
                            "row_count": len(pairs),
                            "blocked_count": len(missing),
                        },
                    )
                    st.success(
                        f"Saved pairing version {pair_version}; "
                        f"{len(missing)} row(s) remain blocked."
                    )
                    st.rerun()
            if project.get("pairing"):
                pairing_path = root / project["pairing"]["path"]
                if pairing_path.is_file():
                    st.dataframe(
                        json.loads(pairing_path.read_text(encoding="utf-8"))["pairs"],
                        width="stretch",
                        hide_index=True,
                    )
    with tab_annotation:
        st.subheader("Gold annotations · separate immutable passes")
        ledger_data = _load_ledger_rows(root, project)
        pairing_payload = (
            json.loads((root / project["pairing"]["path"]).read_text(encoding="utf-8"))
            if project.get("pairing") and (root / project["pairing"]["path"]).is_file()
            else None
        )
        documents = {d["document_id"]: d for d in project.get("documents", [])}
        rows_by_id = {r["ledger_row_id"]: r for r in (ledger_data or {}).get("rows", [])}
        cases = []
        for item in (pairing_payload or {}).get("pairs", []):
            if item.get("document_id") in documents and item["ledger_row_id"] in rows_by_id:
                cases.append(
                    {
                        "case_id": item["ledger_row_id"],
                        "ledger_row_id": item["ledger_row_id"],
                        "document_id": item["document_id"],
                    }
                )
        if project.get("split_frozen"):
            held_out_cases = {
                item["case_id"]
                for item in project.get("split_assignments", [])
                if item.get("split") == "held_out_test"
            }
            cases = [case for case in cases if case["case_id"] not in held_out_cases]
            if held_out_cases:
                st.info(
                    "Held-out labels are shielded from annotation iteration after split freeze."
                )
        if not cases:
            st.info("Pair a valid ledger row to a parsed source before annotating.")
        else:
            selected_case = st.selectbox(
                "Case / paired row",
                cases,
                format_func=lambda case: (
                    f"{case['ledger_row_id']} · "
                    f"{documents[case['document_id']]['original_filename']}"
                ),
            )
            case_id = selected_case["case_id"]
            doc = documents[selected_case["document_id"]]
            history = _annotation_history(root, case_id)
            st.write(f"Source evidence: `{doc['original_filename']}` · SHA-256 `{doc['sha256']}`")
            if doc.get("parse_artifact"):
                parse_file = root / doc["parse_artifact"]
                if parse_file.is_file():
                    parse_data = json.loads(parse_file.read_text(encoding="utf-8"))
                    with st.expander("Source citations and parse evidence"):
                        st.json(parse_data.get("pages", parse_data.get("capture", {})))
            st.markdown(
                "**Model predictions:** not part of gold labels. "
                "**Operational HITL corrections:** separate event log."
            )
            pass_count = max(
                (int(record["passes"][0]["pass_number"]) for record in history), default=0
            )
            if pass_count == 0:
                pass_kind = "owner_first"
            elif pass_count == 1:
                pass_kind = "delayed_second"
                st.info("Second pass is manually started; no background scheduling occurs.")
            else:
                pass_kind = "additional"
            annotators = project.get("annotators", {})
            owner = annotators.get("owner_id", "")
            additional_ids = list(annotators.get("additional_ids", []))
            choices = (
                [owner]
                if pass_count == 0
                else [value for value in additional_ids if value != owner]
            )
            choices = list(dict.fromkeys(value for value in choices if value)) or [""]
            annotator = st.selectbox(
                "Annotator ID (local attribution only)",
                choices,
                help=(
                    "Pass one is assigned to the owner. The delayed second pass uses a "
                    "configured additional annotator."
                ),
            )
            if pass_kind == "delayed_second":
                from datetime import UTC, datetime, timedelta

                first_completed = datetime.fromisoformat(history[0]["passes"][0]["completed_at"])
                earliest_second = first_completed + timedelta(
                    days=int(project.get("annotation_delay_days") or 0)
                )
                if datetime.now(UTC) < earliest_second:
                    st.info(
                        "Manual second pass is not available before "
                        f"{earliest_second.isoformat()} based on the configured delay."
                    )
                    start_second = False
                else:
                    start_second = st.checkbox("Start delayed second pass manually")
            else:
                start_second = True
            label_template: dict[str, Any] = {
                "identity": {"status": "unknown", "claims": []},
                "product_variants": [],
                "declared_units": [],
                "conversion_properties": [],
                "lifecycle_values": [],
                "citations": [],
                "scenario": {"status": "unknown", "claims": []},
                "requires_review": None,
                "abstain": False,
            }
            labels_text = st.text_area(
                "Gold label JSON (full extraction contract)",
                value=json.dumps(label_template, indent=2, ensure_ascii=False),
                height=320,
            )
            if st.button(
                "Append gold annotation pass", disabled=not bool(annotator) or not start_second
            ):
                try:
                    labels = json.loads(labels_text)
                    if not isinstance(labels, dict):
                        raise ValueError("gold labels must be a JSON object")
                    annotation = append_annotation(
                        root,
                        case_id=case_id,
                        source_id=doc["document_id"],
                        source_sha256=doc["sha256"],
                        annotator_id=annotator,
                        labels=labels,
                        pass_number=pass_count + 1,
                        blind_to_predictions=True,
                        guideline_sha256=sha256_file(
                            REPOSITORY_ROOT / "specs/SPEC_05_Evaluation_Ablation_and_Testing.md"
                        ),
                    )
                    st.success(f"Appended immutable annotation {annotation['annotation_version']}.")
                    st.rerun()
                except (ValueError, json.JSONDecodeError, ValidationError) as exc:
                    st.error(f"Annotation not saved: {exc}")
            if history:
                st.subheader("Annotation history and versions")
                for record in history:
                    st.write(
                        f"Pass {record['passes'][0]['pass_number']} · "
                        f"annotator `{record['passes'][0]['annotator_id']}` · "
                        f"blind `{record['passes'][0]['blind_to_predictions']}` · "
                        f"labels `{record['labels_sha256']}`"
                    )
                    st.json(record)
    with tab_evaluation:
        st.subheader("Model tier profiles")
        st.caption(
            "No tier is preselected. Configure each profile; only supported controls are exposed."
        )
        profile_tabs = st.tabs(["frontier_high", "mid", "low"])
        for tier, profile_tab in zip(("frontier_high", "mid", "low"), profile_tabs, strict=True):
            with profile_tab:
                _write_profile_form(st, root, project, tier)
                profile = project.get("tiers", {}).get(tier)
                if profile:
                    env_name = profile.get("api_key_env")
                    credential_state = (
                        "not required"
                        if profile.get("provider") in {"local", "mock"}
                        else "available"
                        if env_name and os.environ.get(env_name)
                        else "missing"
                    )
                    st.write(
                        {
                            "provider": profile["provider"],
                            "exact_model_id": profile["model_id"],
                            "model_version": profile["model_version"],
                            "runtime": f"{profile['runtime_name']} {profile['runtime_version']}",
                            "endpoint": profile.get("endpoint") or "provider default",
                            "controls_supported": profile["controls_supported"],
                            "controls": profile["controls_configured"],
                            "cost": profile.get("cost_schedule", "NA"),
                            "credential_env_variable": env_name or "NA",
                            "credential_state": credential_state,
                        }
                    )
        st.subheader("Family split assignment")
        if project.get("split_frozen"):
            st.success(
                "Split is frozen · manifest SHA-256 "
                f"`{project.get('split_manifest_sha256', 'unknown')}`"
            )
            st.dataframe(project.get("split_assignments", []), width="stretch", hide_index=True)
        else:
            if cases:
                prior_splits = {
                    item["case_id"]: item for item in project.get("split_assignments", [])
                }
                split_rows = [
                    {
                        "case_id": case["case_id"],
                        "family_id": prior_splits.get(case["case_id"], {}).get("family_id", ""),
                        "split": prior_splits.get(case["case_id"], {}).get("split", "unassigned"),
                    }
                    for case in cases
                ]
                assigned = st.data_editor(
                    split_rows,
                    width="stretch",
                    hide_index=True,
                    num_rows="fixed",
                    column_config={
                        "split": st.column_config.SelectboxColumn(
                            "Split",
                            options=["unassigned", "development", "validation", "held_out_test"],
                            required=True,
                        )
                    },
                    key="split-assignments",
                )
                family_splits: dict[str, set[str]] = {}
                for item in assigned:
                    family_splits.setdefault(item["family_id"].strip(), set()).add(item["split"])
                family_conflicts = [
                    family for family, splits in family_splits.items() if len(splits) > 1
                ]
                if family_conflicts:
                    st.error("A product family cannot cross splits: " + ", ".join(family_conflicts))
                if st.button("Save family split draft"):
                    project["split_assignments"] = assigned
                    save_project(
                        root,
                        project,
                        event_type="split_draft_saved",
                        summary={"case_count": len(assigned)},
                    )
                    st.rerun()
                if st.button(
                    "Freeze family split",
                    disabled=not assigned
                    or any(
                        not r["family_id"].strip() or r["split"] == "unassigned" for r in assigned
                    )
                    or bool(family_conflicts),
                ):
                    from hashlib import sha256

                    split_payload = {
                        "version": "1",
                        "assignments": sorted(assigned, key=lambda item: item["case_id"]),
                    }
                    split_bytes = json.dumps(
                        split_payload, sort_keys=True, separators=(",", ":")
                    ).encode()
                    split_digest = sha256(split_bytes).hexdigest()
                    split_path = root / "splits" / f"{split_digest}.json"
                    split_path.parent.mkdir(parents=True, exist_ok=True)
                    split_path.write_bytes(split_bytes)
                    project["split_assignments"] = assigned
                    project["split_frozen"] = True
                    project["split_manifest_sha256"] = split_digest
                    project["split_manifest_path"] = str(split_path.relative_to(root))
                    save_project(
                        root,
                        project,
                        event_type="family_split_frozen",
                        summary={
                            "split_manifest_sha256": split_digest,
                            "case_count": len(assigned),
                        },
                    )
                    st.success("Family split frozen. Held-out labels are shielded from iteration.")
                    st.rerun()
        st.subheader("Run plan")
        mode = st.radio(
            "Evaluation mode",
            ["Primary comparison (all three tiers)", "A–D architecture ablation"],
            index=None,
        )
        selected_split = st.selectbox(
            "Run split", ["", "synthetic", "development", "validation", "held_out_test"], index=0
        )
        ablation = st.selectbox("A–D configuration", ["", "A", "B", "C", "D"], index=0)
        ref_tier = st.selectbox(
            "Reference tier for ablation", ["", "frontier_high", "mid", "low"], index=0
        )
        if mode == "A–D architecture ablation" and ablation == "A":
            st.warning(
                "Config A is research-only. Its unconstrained research adapter is not "
                "implemented, so an explicit attempt will be saved as blocked."
            )
        selected_skills = st.multiselect("KIE skills", ["construction_epd", "it_equipment_pcf"])
        profiles = project.get("tiers", {})
        required_tiers = (
            ["frontier_high", "mid", "low"]
            if mode == "Primary comparison (all three tiers)"
            else [ref_tier]
            if ref_tier
            else []
        )
        missing_profiles = [tier for tier in required_tiers if not profiles.get(tier)]
        unavailable_credentials = [
            tier
            for tier in required_tiers
            if profiles.get(tier, {}).get("provider") in {"openai", "openai-compatible"}
            and not os.environ.get(str(profiles.get(tier, {}).get("api_key_env", "")))
        ]
        st.write("Selected tiers:", required_tiers or "none")
        if missing_profiles:
            st.warning("Missing explicit tier profiles: " + ", ".join(missing_profiles))
        if unavailable_credentials:
            st.warning(
                "Credential environment variables are missing: "
                + ", ".join(
                    str(profiles[tier].get("api_key_env")) for tier in unavailable_credentials
                )
            )
        for tier in ("frontier_high", "mid", "low"):
            profile = profiles.get(tier, {})
            st.write(
                f"**{tier}:** {profile.get('provider', 'NA')} / "
                f"{profile.get('model_id', 'NA')} / {profile.get('model_version', 'NA')} · "
                f"runtime {profile.get('runtime_name', 'NA')} "
                f"{profile.get('runtime_version', 'NA')} · "
                f"supported controls {profile.get('controls_supported', 'NA')} · "
                f"configured controls {profile.get('controls_configured', 'NA')} · "
                f"cost {profile.get('cost_schedule', 'NA')}"
            )
        st.write(
            "External processing authorized: **"
            f"{project.get('external_processing', {}).get('enabled', False)}**"
        )
        if not project.get("split_frozen") and selected_split not in {"synthetic"}:
            st.warning("Freeze family split before development, validation, or held-out runs.")
        if selected_split == "held_out_test":
            st.warning(
                "Held-out scoring requires a frozen plan and explicit final intent; it is one-time."
            )
        launch_ack = st.checkbox(
            "I reviewed exact routing, split, skills, cost metadata, and external authorization"
        )
        final_intent = False
        if selected_split == "held_out_test":
            final_intent = st.checkbox("This is the frozen final held-out scoring action")
        launch_disabled = (
            not launch_ack
            or not mode
            or not selected_split
            or not selected_skills
            or (mode == "A–D architecture ablation" and (not ablation or not ref_tier))
            or (selected_split == "held_out_test" and not final_intent)
        )
        if st.button("Launch evaluation", disabled=launch_disabled):
            try:
                if mode == "A–D architecture ablation":
                    project["ablation_reference_tier"] = ref_tier
                    save_project(
                        root,
                        project,
                        event_type="ablation_reference_selected",
                        summary={"reference_tier": ref_tier, "ablation": ablation},
                    )
                result = execute_project_evaluation(
                    root,
                    mode=mode,
                    split=selected_split,
                    selected_tiers=required_tiers,
                    skills=selected_skills,
                    ablation=ablation if mode == "A–D architecture ablation" else None,
                    final_intent=final_intent,
                )
                statuses = [
                    json.loads((path / "run_manifest.json").read_text(encoding="utf-8"))["status"]
                    for path in result["run_dirs"]
                ]
                if statuses and all(status == "complete" for status in statuses):
                    st.success(f"Completed saved run(s): {', '.join(result['run_ids'])}")
                else:
                    st.error(
                        f"Run attempt saved with status {', '.join(statuses)}; "
                        "inspect blockers and stage history."
                    )
                st.json(
                    {
                        "run_ids": result["run_ids"],
                        "comparison": {
                            key: str(path) for key, path in result["comparison"].items()
                        },
                    }
                )
            except Exception as exc:
                st.error(f"Evaluation launch failed: {type(exc).__name__}: {exc}")
    with tab_review:
        st.subheader("Operational review and approved calculation")
        st.caption(
            "Gold labels, source evidence, predictions, HITL corrections, and calculations "
            "remain separate artifacts."
        )
        predictions = []
        prediction_dir = root / "predictions"
        for path in sorted(prediction_dir.glob("*.json")):
            predictions.append(json.loads(path.read_text(encoding="utf-8")))
        if not predictions:
            st.info(
                "No model predictions are available. Configure profiles and run evaluation first."
            )
        else:
            prediction = st.selectbox(
                "Prediction/case",
                predictions,
                format_func=lambda item: f"{item.get('case_id')} · tier {item.get('tier_id')}",
            )
            st.subheader("Model prediction (immutable)")
            st.json(prediction.get("prediction", {}))
            st.subheader("Validated handover for reviewer approval")
            st.caption(
                "Calculation requires approval of a schema-valid handover. "
                "Reviewer IDs are attribution, not authentication."
            )
            reviewer_id = st.text_input("Local reviewer ID (attribution only)")
            handover_text = st.text_area("ValidatedCalculationInput JSON", value="{}", height=260)
            rationale = st.text_input("Approval rationale")
            evidence_id = st.text_input("Source citation ID supporting the handover")
            review_action = st.selectbox("Review action", ["accept", "edit", "select", "abstain"])
            reason_code = st.selectbox(
                "Controlled review reason",
                [
                    "SOURCE_CORRECTION",
                    "VARIANT_SELECTION",
                    "SCENARIO_SELECTION",
                    "UNIT_MAPPING",
                    "BOUNDARY_MAPPING",
                    "INDICATOR_MAPPING",
                    "BRIDGE_PROPERTY",
                    "CATEGORY_CLASSIFICATION",
                    "METHOD_SELECTION",
                    "ALLOCATION_BASIS",
                    "INCLUSION_EXCLUSION",
                    "OTHER",
                ],
            )
            field_path = st.text_input("Correction JSON Pointer (for edit/select)", value="")
            value_text = st.text_input("Correction value JSON (for edit/select)", value="null")
            submit_label = (
                "Approve validated handover and calculate"
                if review_action == "accept"
                else "Append review decision"
            )
            if st.button(submit_label):
                try:
                    from src.models.calculation import ValidatedCalculationInput
                    from src.ui.queue import ReviewAction, ReviewCase, ReviewStore

                    case_id = f"prediction:{prediction['prediction_id']}"
                    store = ReviewStore(root / "hitl" / "events.jsonl")
                    prior = [event for event in store.events() if event.get("case_id") == case_id]
                    if any(
                        event.get("event_type") == "revalidation_calculation" for event in prior
                    ):
                        raise ValueError(
                            "this prediction already has a calculation; "
                            "start a new prediction review"
                        )
                    version = max((int(event["new_version"]) for event in prior), default=1)
                    case_payload = {
                        "extraction": prediction.get("prediction"),
                        "prediction_id": prediction["prediction_id"],
                    }
                    if review_action != "abstain":
                        handover = ValidatedCalculationInput.model_validate_json(handover_text)
                        if handover.project_id != project_id:
                            raise ValueError("validated handover belongs to a different project")
                        case_payload["handover"] = handover.model_dump(mode="json")
                    case = ReviewCase(
                        case_id,
                        project_id,
                        prior[-1].get("resulting_state", "NEEDS_REVIEW")
                        if prior
                        else "NEEDS_REVIEW",
                        version,
                        case_payload,
                    )
                    if not prior or case.state != "IN_REVIEW":
                        case = store.open_case(case, reviewer_id)
                    updated = store.apply(
                        case,
                        ReviewAction(
                            actor_id=reviewer_id,
                            action=review_action,
                            reason_code=reason_code,
                            rationale=rationale,
                            evidence_ids=(evidence_id,) if evidence_id else (),
                            no_additional_evidence=not bool(evidence_id),
                            field_path=field_path or None,
                            value=json.loads(value_text)
                            if review_action in {"edit", "select"}
                            else None,
                        ),
                    )
                    if updated.state == "CALCULATED":
                        last = store.events()[-1]
                        from src.ui.workspace import _atomic_json

                        _atomic_json(
                            root
                            / "calculations"
                            / f"{prediction['prediction_id']}-v{updated.version}.json",
                            last["new_values"],
                        )
                    st.success(
                        f"Appended review decision; immutable review state "
                        f"{updated.state} v{updated.version}."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Calculation blocked: {type(exc).__name__}: {exc}")
            store = ReviewStore(root / "hitl" / "events.jsonl")
            if store.events():
                st.subheader("Append-only reviewer event history")
                st.dataframe(store.events(), width="stretch", hide_index=True)
            source_record = next(
                (
                    item
                    for item in project.get("documents", [])
                    if item.get("document_id") == prediction.get("source_id")
                ),
                None,
            )
            st.write(
                "Source citation reference",
                {
                    "source_id": prediction.get("source_id"),
                    "sha256": prediction.get("source_sha256"),
                },
            )
            if source_record and source_record.get("parse_artifact"):
                parse_artifact = root / source_record["parse_artifact"]
                if parse_artifact.is_file():
                    with st.expander("Open source parse evidence"):
                        st.json(json.loads(parse_artifact.read_text(encoding="utf-8")))
    with tab_results:
        st.subheader("Saved runs, metrics, reports, and exports")
        operational_calculations = sorted((root / "calculations").glob("*.json"))
        st.write("Operational calculations from approved review handovers")
        if operational_calculations:
            calculation_rows = []
            for calculation_path in operational_calculations:
                calculation_data = json.loads(calculation_path.read_text(encoding="utf-8"))
                calculation_rows.append(
                    {
                        "artifact": calculation_path.name,
                        "review_version": calculation_data.get("review_version"),
                        "handover_id": calculation_data.get("handover", {}).get("handover_id"),
                        "calculation_result_id": calculation_data.get("calculation", {}).get(
                            "result_id"
                        ),
                    }
                )
            st.dataframe(calculation_rows, width="stretch", hide_index=True)
        else:
            st.info("No approved calculation artifacts; calculation remains NOT RUN.")
        comparison_manifests = sorted((root / "comparisons").glob("*/comparison_manifest.json"))
        if comparison_manifests:
            st.subheader("Saved exact-run comparisons")
            comparison_records = [
                json.loads(path.read_text(encoding="utf-8")) for path in comparison_manifests
            ]
            st.dataframe(
                [
                    {
                        "comparison_id": item.get("comparison_id"),
                        "paired status": item.get("paired_comparison_status", "NA"),
                        "paired metrics": item.get("paired_metrics_status", "NOT RUN"),
                        "child run IDs": ", ".join(
                            str(child.get("run_id")) for child in item.get("children", [])
                        ),
                        "incompatible dimensions": item.get("incompatible_dimensions", []),
                    }
                    for item in comparison_records
                ],
                width="stretch",
                hide_index=True,
            )
            selected_comparison = st.selectbox(
                "Comparison bundle",
                comparison_records,
                format_func=lambda item: str(item.get("comparison_id")),
            )
            comparison_root = root / "comparisons" / str(selected_comparison["comparison_id"])
            st.json(selected_comparison)
            paired_path = comparison_root / "paired_metrics.json"
            if paired_path.is_file():
                st.write("Child metrics by exact run ID", json.loads(paired_path.read_text()))
            comparison_report = comparison_root / "report.md"
            if comparison_report.is_file():
                st.download_button(
                    "Download comparison report",
                    comparison_report.read_text(encoding="utf-8"),
                    file_name=f"{selected_comparison['comparison_id']}-report.md",
                    mime="text/markdown",
                )
            st.download_button(
                "Download source-free comparison metadata",
                json.dumps(selected_comparison, sort_keys=True, indent=2),
                file_name=f"{selected_comparison['comparison_id']}-metadata.json",
                mime="application/json",
            )
        run_dirs = sorted((root / "runs").glob("*/run_manifest.json"))
        if run_dirs:
            run_rows = []
            for path in run_dirs:
                manifest = json.loads(path.read_text(encoding="utf-8"))
                run_rows.append(
                    {
                        "run_id": manifest.get("run_id"),
                        "status": manifest.get("status"),
                        "split": manifest.get("split"),
                        "evidence class": manifest.get("evidence_class"),
                        "tiers": manifest.get("tiers", manifest.get("tier_id")),
                        "failure/blocker": manifest.get("errors", []),
                    }
                )
            st.dataframe(run_rows, width="stretch", hide_index=True)
            run_id = st.selectbox(
                "Run for report and lineage drill-down",
                [row["run_id"] for row in run_rows],
                index=None,
            )
            if run_id:
                run_dir = root / "runs" / run_id
                if st.button("Generate or regenerate report artifacts"):
                    paths = generate_run_reports(run_dir)
                    st.success("Generated versioned report artifacts from saved data only.")
                    st.json({key: str(value.relative_to(root)) for key, value in paths.items()})
                verification = verify_run_artifacts(run_dir)
                st.write("Source replay status:", verification["source_replay"])
                st.json(verification)
                for name in [
                    "report.md",
                    "capstone/method.md",
                    "capstone/results.md",
                    "capstone/discussion.md",
                ]:
                    report_path = run_dir / name
                    if report_path.is_file():
                        st.download_button(
                            f"Download {name}",
                            report_path.read_text(encoding="utf-8"),
                            file_name=f"{run_id}-{Path(name).name}",
                            mime="text/markdown",
                        )
                manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
                retryable = manifest.get("retryable_cases", [])
                if (
                    retryable
                    and (
                        manifest.get("mode", "").startswith("Primary")
                        or manifest.get("ablation") in {"C", "D"}
                    )
                    and manifest.get("split") != "held_out_test"
                    and int(manifest.get("retry_attempt", 0)) < 2
                ):
                    st.subheader("Explicit manual retry")
                    st.write(
                        {
                            "failed_cases": retryable,
                            "tier": manifest.get("tier_id"),
                            "provider": manifest.get("tier_profile", {}).get("provider"),
                            "exact_model_id": manifest.get("tier_profile", {}).get("model_id"),
                            "cost_schedule": manifest.get("tier_profile", {}).get(
                                "cost_schedule", "NA"
                            ),
                            "attempt_number": int(manifest.get("retry_attempt", 0)) + 2,
                            "maximum_total_attempts": 3,
                        }
                    )
                    retry_ack = st.checkbox(
                        "I authorize an additional explicit provider/mock attempt for these cases"
                    )
                    if st.button("Retry failed cases explicitly", disabled=not retry_ack):
                        try:
                            retried = execute_project_evaluation(
                                root,
                                mode=str(manifest["mode"]),
                                split=str(manifest["split"]),
                                selected_tiers=[str(manifest["tier_id"])],
                                skills=list(manifest.get("skills", [])),
                                ablation=manifest.get("ablation"),
                                retry_of=run_id,
                                case_ids=[str(item["case_id"]) for item in retryable],
                            )
                            st.success(
                                "Saved a separate retry run; the original attempt is unchanged."
                            )
                            st.write(retried["run_ids"])
                        except Exception as exc:
                            st.error(f"Retry blocked: {type(exc).__name__}: {exc}")
                st.caption(
                    "Field/type/run metrics and citation detail appear when saved. "
                    "Missing measures are NA/NOT RUN, never zero."
                )
                st.write(
                    "Metrics",
                    json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
                    if (run_dir / "metrics.json").is_file()
                    else "NOT RUN",
                )
                metric_data_path = run_dir / "metrics.json"
                metric_data = (
                    json.loads(metric_data_path.read_text(encoding="utf-8"))
                    if metric_data_path.is_file()
                    else {}
                )
                st.write("Metric breakdowns", metric_data.get("breakdowns", "NOT RUN"))
                prediction_file = run_dir / "predictions.jsonl"
                saved_predictions = (
                    [
                        json.loads(line)
                        for line in prediction_file.read_text(encoding="utf-8").splitlines()
                        if line.strip()
                    ]
                    if prediction_file.is_file()
                    else []
                )
                if saved_predictions:
                    selected_prediction = st.selectbox(
                        "Metric-to-case citation and event drill-down",
                        saved_predictions,
                        format_func=lambda item: (
                            f"{item.get('case_id')} · {item.get('document_class')} · "
                            f"{item.get('triage_state')}"
                        ),
                    )
                    st.write("Model citation records")
                    st.json(selected_prediction.get("prediction", {}).get("citations", []))
                    source_record = next(
                        (
                            item
                            for item in project.get("documents", [])
                            if item.get("document_id") == selected_prediction.get("source_id")
                        ),
                        None,
                    )
                    if source_record and source_record.get("parse_artifact"):
                        source_artifact = root / source_record["parse_artifact"]
                        if source_artifact.is_file():
                            with st.expander("Open cited source parse artifact"):
                                st.json(json.loads(source_artifact.read_text(encoding="utf-8")))
                        elif source_record.get("source_purged"):
                            st.warning(
                                "Source and parsed evidence were purged; "
                                "source replay is unavailable."
                            )
                    from src.ui.queue import ReviewStore

                    review_case_id = f"prediction:{selected_prediction['prediction_id']}"
                    review_events = [
                        event
                        for event in ReviewStore(root / "hitl" / "events.jsonl").events()
                        if event.get("case_id") == review_case_id
                    ]
                    st.write("Related append-only reviewer event history")
                    st.dataframe(review_events, width="stretch", hide_index=True)
                st.write("Manifest lineage", manifest.get("lineage", "NOT RUN"))
                st.download_button(
                    "Download source-free run metadata",
                    json.dumps(manifest, sort_keys=True, indent=2),
                    file_name=f"{run_id}-metadata.json",
                    mime="application/json",
                )
        else:
            st.info("No saved runs; metrics show NOT RUN.")
        event_path = root / "events" / "project_events.jsonl"
        if event_path.is_file():
            with st.expander("Project event history"):
                st.code(event_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
