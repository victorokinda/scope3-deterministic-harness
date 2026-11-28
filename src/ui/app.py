"""Config-driven 6-tab Streamlit wizard for the Scope 3 Deterministic Divide Harness (v2)."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.config import resolve_model_for_role
from src.store.db import HarnessDB
from src.ui.config import load_ui_config
from src.ui.tabs import (
    tab1_project,
    tab2_ledger,
    tab3_documents,
    tab4_run,
    tab5_hitl,
    tab6_results,
)


def _init_session(cfg: dict) -> None:
    app_cfg = cfg["app"]
    defaults = cfg["defaults"]
    env_profile = resolve_model_for_role("default")
    vision_profile = resolve_model_for_role("vision")
    decision_profile = resolve_model_for_role("decision")
    st.session_state.setdefault("db_path", str(Path(app_cfg["default_db_path"]).expanduser()))
    st.session_state.setdefault("project_id", app_cfg["default_project_id"])
    st.session_state.setdefault("project_name", app_cfg["default_project_name"])
    st.session_state.setdefault("run_mode", "default")
    st.session_state.setdefault("parser_choice", defaults["parser"])
    st.session_state.setdefault("enable_chart_vlm", bool(defaults["enable_chart_vlm"]))
    st.session_state.setdefault("vision_model_id", vision_profile.model_id)
    st.session_state.setdefault(
        "enable_decision_router", bool(defaults.get("enable_decision_router", True))
    )
    st.session_state.setdefault("decision_model_id", decision_profile.model_id)
    st.session_state.setdefault("model_provider", env_profile.provider)
    st.session_state.setdefault("model_id", env_profile.model_id)
    st.session_state.setdefault("model_version", env_profile.model_version)
    st.session_state.setdefault("model_endpoint", env_profile.endpoint or "")
    st.session_state.setdefault("api_key_env", defaults["default_api_key_env"])
    st.session_state.setdefault("target_f1", float(defaults["target_f1"]))
    st.session_state.setdefault("hitl_threshold", float(defaults["hitl_threshold"]))
    st.session_state.setdefault("reporting_year", int(defaults["reporting_year"]))
    st.session_state.setdefault(
        "pcfbench_dir",
        str(
            Path(
                defaults.get("default_pcfbench_dir", "~/.local/share/scope3-harness/pcfbench")
            ).expanduser()
        ),
    )
    st.session_state.setdefault(
        "capstone_output_dir",
        str(defaults.get("default_capstone_output_dir", "data/capstone_exports")),
    )
    st.session_state.setdefault("last_run_id", None)
    st.session_state.setdefault("active_run_job", None)


def main() -> None:
    cfg = load_ui_config()
    st.set_page_config(
        page_title=cfg["app"]["title"],
        page_icon=":material/eco:",
        layout=cfg["app"].get("layout", "wide"),
    )
    _init_session(cfg)

    db = HarnessDB(st.session_state["db_path"])
    project_id = st.session_state["project_id"]

    with st.sidebar:
        st.markdown(f"### {cfg['app']['title']}")
        st.caption(cfg["app"]["subtitle"])
        st.divider()
        docs = db.list_documents(include_parsed=False)
        items = db.list_ledger_items(project_id)
        runs = db.list_runs(project_id)
        gt = db.list_ground_truth()
        st.metric("Ledger rows", len(items))
        st.metric("Documents in DB", len(docs))
        st.metric("Ground-truth labels", len(gt))
        st.metric("Saved runs", len(runs))
        st.divider()
        st.caption(f"Mode: **{st.session_state['run_mode']}**")
        st.caption(f"DB: `{st.session_state['db_path']}`")

    st.title(cfg["app"]["title"])
    st.caption(cfg["app"]["subtitle"])

    tabs_cfg = cfg["tabs"]
    t1, t2, t3, t4, t5, t6 = st.tabs(
        [
            tabs_cfg["project"]["label"],
            tabs_cfg["ledger"]["label"],
            tabs_cfg["documents"]["label"],
            tabs_cfg["run"]["label"],
            tabs_cfg["hitl"]["label"],
            tabs_cfg["results"]["label"],
        ]
    )

    with t1:
        tab1_project.render(db, cfg)
    with t2:
        tab2_ledger.render(db, cfg)
    with t3:
        tab3_documents.render(db, cfg)
    with t4:
        tab4_run.render(db, cfg)
    with t5:
        tab5_hitl.render(db, cfg)
    with t6:
        tab6_results.render(db, cfg)


if __name__ == "__main__":
    main()
