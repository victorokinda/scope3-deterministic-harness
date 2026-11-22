"""Tab 1: Project configuration (mode, SQLite DB, parser, model settings, targets)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.store.db import HarnessDB


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["project"]
    defaults = cfg["defaults"]
    modes = cfg["modes"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    mode_ids = [m["id"] for m in modes]
    mode_labels = {m["id"]: m["label"] for m in modes}
    mode_descs = {m["id"]: m["description"] for m in modes}

    selected_mode = st.segmented_control(
        "Project run mode",
        options=mode_ids,
        format_func=lambda m: mode_labels[m],
        default=st.session_state["run_mode"],
        key="cfg_mode_control",
    )
    if selected_mode:
        st.session_state["run_mode"] = selected_mode
    st.info(mode_descs[st.session_state["run_mode"]], icon=":material/info:")

    with st.form("project_config_form"):
        col1, col2 = st.columns(2)
        with col1:
            project_name = st.text_input(
                "Project name",
                value=st.session_state["project_name"],
                key="cfg_project_name",
            )
            db_path = st.text_input(
                "SQLite database path",
                value=st.session_state["db_path"],
                key="cfg_db_path",
            )
            parser_choice = st.selectbox(
                "Primary PDF parser",
                options=defaults["parser_options"],
                index=defaults["parser_options"].index(st.session_state["parser_choice"]),
                key="cfg_parser",
            )
            enable_chart_vlm = st.toggle(
                "Enable multimodal VLM fallback for pages with charts",
                value=st.session_state["enable_chart_vlm"],
                key="cfg_chart_vlm",
            )
        with col2:
            provider_options = defaults["provider_options"]
            model_provider = st.selectbox(
                "KIE model provider",
                options=provider_options,
                index=provider_options.index(st.session_state["model_provider"]),
                key="cfg_provider",
            )
            model_id = st.text_input(
                "Pinned model ID",
                value=st.session_state["model_id"],
                key="cfg_model_id",
            )
            model_version = st.text_input(
                "Pinned model version",
                value=st.session_state["model_version"],
                key="cfg_model_version",
            )
            api_key_env = st.text_input(
                "API key environment variable (never stored as value)",
                value=st.session_state["api_key_env"],
                key="cfg_api_key_env",
            )

        c3, c4, c5 = st.columns(3)
        with c3:
            target_f1 = st.number_input(
                "Optimization target F1",
                min_value=0.50,
                max_value=1.00,
                value=float(st.session_state["target_f1"]),
                step=0.01,
                key="cfg_target_f1",
            )
        with c4:
            hitl_threshold = st.number_input(
                "HITL judge threshold (theta)",
                min_value=0.50,
                max_value=1.00,
                value=float(st.session_state["hitl_threshold"]),
                step=0.05,
                key="cfg_hitl_threshold",
            )
        with c5:
            reporting_year = st.number_input(
                "Reporting year",
                min_value=2015,
                max_value=2035,
                value=int(st.session_state["reporting_year"]),
                step=1,
                key="cfg_reporting_year",
            )

        saved = st.form_submit_button(
            "Save project configuration", type="primary", icon=":material/save:"
        )
        if saved:
            st.session_state["project_name"] = project_name.strip() or "Default project"
            st.session_state["db_path"] = db_path.strip()
            st.session_state["parser_choice"] = parser_choice
            st.session_state["enable_chart_vlm"] = enable_chart_vlm
            st.session_state["model_provider"] = model_provider
            st.session_state["model_id"] = model_id.strip()
            st.session_state["model_version"] = model_version.strip()
            st.session_state["api_key_env"] = api_key_env.strip()
            st.session_state["target_f1"] = target_f1
            st.session_state["hitl_threshold"] = hitl_threshold
            st.session_state["reporting_year"] = int(reporting_year)

            target_db = HarnessDB(st.session_state["db_path"])
            target_db.upsert_project(
                project_id=st.session_state["project_id"],
                name=st.session_state["project_name"],
                mode=st.session_state["run_mode"],
                config={
                    "parser_choice": parser_choice,
                    "enable_chart_vlm": enable_chart_vlm,
                    "model_provider": model_provider,
                    "model_id": model_id,
                    "model_version": model_version,
                    "api_key_env": api_key_env,
                    "target_f1": target_f1,
                    "hitl_threshold": hitl_threshold,
                    "reporting_year": int(reporting_year),
                },
            )
            st.success("Project configuration saved to SQLite.", icon=":material/check_circle:")

    if st.session_state["run_mode"] == "optimization":
        with st.container(border=True):
            st.markdown("**Optimization CLI command (agent-driven loop)**")
            st.code(
                f"uv run scope3-harness optimize --db {st.session_state['db_path']} "
                f"--skill src/skills/construction_epd.v1.json "
                f"--provider {st.session_state['model_provider']} "
                f"--model {st.session_state['model_id']} "
                f"--target-f1 {st.session_state['target_f1']}",
                language="bash",
            )
