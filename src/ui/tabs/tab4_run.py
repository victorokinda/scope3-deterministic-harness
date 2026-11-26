"""Tab 4: KIE extraction & deterministic calculation (zero inputs — live progress & log stream)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import streamlit as st

from src.evaluation.modes import run_capstone_benchmark
from src.pipeline.v2_runner import RunConfig, run_v2_pipeline
from src.store.db import HarnessDB


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["run"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    items = db.list_ledger_items(project_id)
    docs = db.list_documents(include_parsed=False)

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Active mode", st.session_state["run_mode"])
        c2.metric("Model", st.session_state["model_id"])
        c3.metric("Ledger rows ready", len(items))
        c4.metric("Documents in DB", len(docs))
        if st.session_state["run_mode"] == "capstone":
            st.caption(
                f"Capstone artifacts output folder: "
                f"`{st.session_state.get('capstone_output_dir', 'data/capstone_exports')}` "
                "(configurable in Tab 1)"
            )

    if not items:
        st.warning(
            "Load a procurement ledger in Tab 2 before running KIE & calculations.",
            icon=":material/warning:",
        )
        return

    run_clicked = st.button(
        "Start KIE extraction & deterministic calculation",
        type="primary",
        icon=":material/play_arrow:",
        key="tab4_start_run_btn",
    )

    if run_clicked:
        progress_bar = st.progress(0.0, text="Starting pipeline...")
        log_lines: list[str] = []
        with st.status("Executing Deterministic Divide pipeline...", expanded=True) as status:
            log_box = st.empty()

            def on_event(message: str, pct: float, _stage: str) -> None:
                log_lines.append(message)
                progress_bar.progress(min(max(pct, 0.0), 1.0), text=message[:120])
                log_box.code("\n".join(log_lines[-40:]), language="text")

            if st.session_state["run_mode"] == "capstone":
                from src.config import resolve_capstone_tiers

                on_event("Running Capstone multi-tier benchmark...", 0.1, "capstone")
                tiers = resolve_capstone_tiers(
                    offline=(st.session_state["model_provider"] == "offline")
                )
                out_dir = Path(
                    st.session_state.get("capstone_output_dir", "data/capstone_exports")
                ).expanduser()
                cap_res = run_capstone_benchmark(
                    db, tiers=tiers, output_dir=out_dir, project_id=project_id
                )
                last_run_id = cap_res["tiers"][-1]["pipeline"]["run_id"]
                st.session_state["last_run_id"] = last_run_id
                on_event(f"Capstone artifacts saved to {out_dir.resolve()}", 1.0, "done")
                status.update(label="Capstone benchmark complete", state="complete")
            else:
                summary = run_v2_pipeline(
                    db,
                    RunConfig(
                        project_id=project_id,
                        mode=st.session_state["run_mode"],
                        model_provider=st.session_state["model_provider"],
                        model_id=st.session_state["model_id"],
                        model_version=st.session_state["model_version"] or None,
                        endpoint=st.session_state.get("model_endpoint") or None,
                        api_key_env=st.session_state["api_key_env"] or None,
                        hitl_threshold=Decimal(str(st.session_state["hitl_threshold"])),
                        reporting_year=int(st.session_state["reporting_year"]),
                        enable_chart_vlm=bool(st.session_state.get("enable_chart_vlm", False)),
                        vision_model_id=st.session_state.get("vision_model_id") or None,
                    ),
                    on_event=on_event,
                )
                st.session_state["last_run_id"] = summary["run_id"]
                status.update(
                    label=f"Run {summary['run_id']} complete — {summary['supplier_specific_calculated']} calculated, {summary['hitl_flagged']} flagged for HITL",
                    state="complete",
                )

    runs = db.list_runs(project_id)
    if runs:
        st.divider()
        st.markdown("**Recent runs**")
        st.dataframe(
            [
                {
                    "run_id": r["run_id"],
                    "mode": r["mode"],
                    "model": r["model_id"],
                    "status": r["status"],
                    "supplier_calc": r["summary"].get("supplier_specific_calculated", 0),
                    "hitl_flagged": r["summary"].get("hitl_flagged", 0),
                    "started_at": r["started_at"][:19],
                }
                for r in runs[:10]
            ],
            width="stretch",
            alt="Recent pipeline execution runs",
        )
