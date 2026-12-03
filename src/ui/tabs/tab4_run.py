"""Tab 4: KIE extraction & deterministic calculation with cooperative Pause/Resume & SQLite checkpoints."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import streamlit as st

from src.evaluation.modes import run_capstone_benchmark
from src.pipeline.v2_runner import RunConfig, run_v2_pipeline
from src.store.db import HarnessDB


@dataclass
class _BackgroundRunJob:
    """Per-session controller for a background KIE pipeline thread (no st.* calls from worker)."""

    db_path: Path
    config: RunConfig
    pause_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    status: Literal["running", "pausing", "paused", "completed", "failed"] = "running"
    progress: float = 0.0
    last_message: str = "Starting pipeline..."
    logs: list[str] = field(default_factory=list)
    summary: dict[str, Any] | None = None
    error: str | None = None
    thread: threading.Thread | None = None

    def start(self) -> None:
        self.thread = threading.Thread(target=self._run, name="scope3-kie-runner", daemon=True)
        self.thread.start()

    def request_pause(self) -> None:
        with self.lock:
            if self.status == "running":
                self.status = "pausing"
                self.last_message = "Pause requested — draining in-flight worker(s) and saving SQLite checkpoint..."
                self.logs.append(self.last_message)
        self.pause_event.set()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "status": self.status,
                "progress": self.progress,
                "last_message": self.last_message,
                "logs": list(self.logs[-40:]),
                "summary": dict(self.summary) if self.summary else None,
                "error": self.error,
            }

    def _on_event(self, message: str, pct: float, _stage: str) -> None:
        with self.lock:
            self.progress = min(max(pct, 0.0), 1.0)
            self.last_message = message
            self.logs.append(message)
            if len(self.logs) > 200:
                self.logs = self.logs[-100:]

    def _run(self) -> None:
        try:
            worker_db = HarnessDB(self.db_path)
            summary = run_v2_pipeline(
                worker_db,
                self.config,
                on_event=self._on_event,
                pause_event=self.pause_event,
            )
            with self.lock:
                self.summary = summary
                self.status = "paused" if summary.get("status") == "paused" else "completed"
                if self.status == "completed":
                    self.progress = 1.0
        except Exception as exc:
            with self.lock:
                self.error = str(exc)
                self.status = "failed"
                self.logs.append(f"Pipeline error: {exc}")


def _build_run_config(project_id: str, *, resume_run_id: str | None = None) -> RunConfig:
    return RunConfig(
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
        enable_decision_router=bool(st.session_state.get("enable_decision_router", True)),
        decision_model_id=st.session_state.get("decision_model_id") or None,
        resume_run_id=resume_run_id,
    )


def _launch_background_run(db: HarnessDB, project_id: str, *, resume_run_id: str | None = None) -> None:
    job = _BackgroundRunJob(
        db_path=db.path,
        config=_build_run_config(project_id, resume_run_id=resume_run_id),
    )
    st.session_state["active_run_job"] = job
    job.start()


@st.fragment(run_every="1s")
def _render_live_job_monitor() -> None:
    job: _BackgroundRunJob | None = st.session_state.get("active_run_job")
    if job is None:
        return
    snap = job.snapshot()
    status = snap["status"]

    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            if status == "running":
                st.badge("Running", icon=":material/sync:", color="blue")
            elif status == "pausing":
                st.badge("Pausing", icon=":material/hourglass_top:", color="orange")
            elif status == "paused":
                st.badge("Paused", icon=":material/pause_circle:", color="orange")
            elif status == "completed":
                st.badge("Completed", icon=":material/check_circle:", color="green")
            else:
                st.badge("Failed", icon=":material/error:", color="red")
            st.caption(snap["last_message"][:140])

        st.progress(snap["progress"], text=snap["last_message"][:120])

        if status in {"running", "pausing"}:
            if st.button(
                "Pause run" if status == "running" else "Pausing after in-flight items...",
                icon=":material/pause:",
                disabled=(status == "pausing"),
                key="tab4_pause_run_btn",
            ):
                job.request_pause()
                st.rerun(scope="fragment")

        if snap["logs"]:
            st.code("\n".join(snap["logs"]), language="text")

    if status in {"paused", "completed", "failed"}:
        if snap["summary"] and snap["summary"].get("run_id"):
            st.session_state["last_run_id"] = snap["summary"]["run_id"]
        st.rerun()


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

    active_job: _BackgroundRunJob | None = st.session_state.get("active_run_job")
    active_snap = active_job.snapshot() if active_job is not None else None
    is_running = active_snap is not None and active_snap["status"] in {"running", "pausing"}

    runs = db.list_runs(project_id)
    paused_runs = [r for r in runs if r.get("status") == "paused"]

    if st.session_state["run_mode"] == "capstone":
        run_clicked = st.button(
            "Start Capstone multi-tier benchmark",
            type="primary",
            icon=":material/play_arrow:",
            key="tab4_start_run_btn",
        )
        if run_clicked:
            progress_bar = st.progress(0.0, text="Starting Capstone benchmark...")
            log_lines: list[str] = []
            with st.status("Executing Capstone multi-tier benchmark...", expanded=True) as status:
                log_box = st.empty()

                def on_event(message: str, pct: float, _stage: str) -> None:
                    log_lines.append(message)
                    progress_bar.progress(min(max(pct, 0.0), 1.0), text=message[:120])
                    log_box.code("\n".join(log_lines[-40:]), language="text")

                from src.config import resolve_capstone_tiers

                on_event("Running Capstone multi-tier benchmark...", 0.1, "capstone")
                tiers = resolve_capstone_tiers(
                    offline=(st.session_state["model_provider"] == "offline")
                )
                out_dir = Path(
                    st.session_state.get("capstone_output_dir", "data/capstone_exports")
                ).expanduser()
                cap_res = run_capstone_benchmark(
                    db,
                    tiers=tiers,
                    output_dir=out_dir,
                    project_id=project_id,
                    hitl_threshold=Decimal(str(st.session_state["hitl_threshold"])),
                    reporting_year=int(st.session_state["reporting_year"]),
                    enable_chart_vlm=bool(st.session_state.get("enable_chart_vlm", True)),
                    vision_model_id=st.session_state.get("vision_model_id") or None,
                    enable_decision_router=bool(
                        st.session_state.get("enable_decision_router", True)
                    ),
                    decision_model_id=st.session_state.get("decision_model_id") or None,
                    on_event=on_event,
                )
                last_run_id = cap_res["tiers"][-1]["pipeline"]["run_id"]
                st.session_state["last_run_id"] = last_run_id
                on_event(f"Capstone artifacts saved to {out_dir.resolve()}", 1.0, "done")
                status.update(label="Capstone benchmark complete", state="complete")
    else:
        with st.container(horizontal=True, vertical_alignment="bottom"):
            start_clicked = st.button(
                "Start KIE extraction & deterministic calculation",
                type="primary" if not paused_runs else "secondary",
                icon=":material/play_arrow:",
                disabled=is_running,
                key="tab4_start_run_btn",
            )
            resume_target: str | None = None
            resume_clicked = False
            if paused_runs and not is_running:
                paused_options = [r["run_id"] for r in paused_runs]
                paused_labels = {
                    r["run_id"]: (
                        f"{r['run_id']} ({r['summary'].get('kie_completed', 0)}/"
                        f"{r['summary'].get('kie_total', '?')} KIE checkpointed)"
                    )
                    for r in paused_runs
                }
                resume_target = st.selectbox(
                    "Paused run checkpoint",
                    options=paused_options,
                    format_func=lambda rid: paused_labels[rid],
                    key="tab4_resume_run_select",
                )
                resume_clicked = st.button(
                    "Resume paused run",
                    type="primary",
                    icon=":material/play_circle:",
                    key="tab4_resume_run_btn",
                )

        if start_clicked and not is_running:
            _launch_background_run(db, project_id, resume_run_id=None)
            st.rerun()
        elif resume_clicked and resume_target and not is_running:
            _launch_background_run(db, project_id, resume_run_id=resume_target)
            st.rerun()

        if is_running:
            _render_live_job_monitor()
        elif active_snap is not None:
            status = active_snap["status"]
            summary = active_snap.get("summary") or {}
            if status == "paused":
                st.warning(
                    f"Run `{summary.get('run_id', '')}` paused — "
                    f"{summary.get('kie_completed', 0)}/{summary.get('kie_total', '?')} KIE items saved to SQLite. "
                    "Click **Resume paused run** above to continue from this checkpoint.",
                    title="Pipeline paused",
                    icon=":material/pause_circle:",
                )
            elif status == "completed":
                st.success(
                    f"Run `{summary.get('run_id', '')}` complete — "
                    f"{summary.get('supplier_specific_calculated', 0)} supplier-specific calculated, "
                    f"{summary.get('hitl_flagged', 0)} flagged for HITL.",
                    title="Pipeline complete",
                    icon=":material/verified:",
                )
            elif status == "failed":
                st.error(
                    active_snap.get("error") or "Pipeline failed.",
                    title="Pipeline error",
                    icon=":material/error:",
                )
            if active_snap["logs"]:
                exp = st.expander("Last run log output", on_change="rerun")
                if exp.open:
                    with exp:
                        st.code("\n".join(active_snap["logs"]), language="text")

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
                    "kie_progress": (
                        f"{r['summary'].get('kie_completed', '-')}/{r['summary'].get('kie_total', '-')}"
                        if "kie_total" in r["summary"]
                        else "-"
                    ),
                    "supplier_calc": r["summary"].get("supplier_specific_calculated", 0),
                    "hitl_flagged": r["summary"].get("hitl_flagged", 0),
                    "cache_hit": (
                        f"{float(r['summary']['llm_telemetry']['cache_hit_rate']) * 100:.1f}%"
                        if isinstance(r["summary"].get("llm_telemetry"), dict)
                        and r["summary"]["llm_telemetry"].get("prompt_tokens", 0) > 0
                        else "-"
                    ),
                    "cost_usd": (
                        f"${float(r['summary']['llm_telemetry']['total_cost_usd']):.4f}"
                        if isinstance(r["summary"].get("llm_telemetry"), dict)
                        and r["summary"]["llm_telemetry"].get("total_cost_usd") is not None
                        else "-"
                    ),
                    "started_at": r["started_at"][:19],
                }
                for r in runs[:10]
            ],
            width="stretch",
            alt="Recent pipeline execution runs",
        )
