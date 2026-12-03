"""Tab 1: Project configuration (mode, SQLite DB, parser, model settings, targets)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.config import env_status_summary, resolve_model_for_role, test_provider_connection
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

    env_info = env_status_summary()
    with st.container(border=True):
        h_left, h_right = st.columns([3, 1], vertical_alignment="center")
        with h_left:
            st.markdown("**Active `.env` provider & tier defaults** *(secrets are masked)*")
            st.caption(
                f"Gateway: `{env_info['base_url']}` | "
                f"API key: **{'Configured' if env_info['api_key_configured'] else 'Missing'}** | "
                f"Default KIE: `{env_info['default_model_id']}` | "
                f"Vision VLM: `{env_info['vision_model_id']}` | "
                f"Decision router: `{env_info['decision_model_id']}`"
            )
            st.caption(
                f"Capstone tiers — Frontier: `{env_info['frontier_model_id']}` | "
                f"Midtier: `{env_info['midtier_model_id']}` | "
                f"Budgettier: `{env_info['budgettier_model_id']}`"
            )
        with h_right:
            if st.button(
                "Test connection",
                icon=":material/wifi_tethering:",
                width="stretch",
                key="cfg_test_conn_btn",
            ):
                active_prof = resolve_model_for_role(
                    "default",
                    provider=st.session_state["model_provider"],
                    model_id=st.session_state["model_id"],
                    model_version=st.session_state["model_version"] or None,
                    endpoint=st.session_state.get("model_endpoint") or None,
                    api_key_env=st.session_state["api_key_env"] or None,
                )
                ok, msg = test_provider_connection(active_prof)
                if ok:
                    st.success(msg, icon=":material/check_circle:")
                else:
                    st.error(msg, icon=":material/error:")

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
            vision_model_id = st.text_input(
                "Vision VLM model ID (override .env VISION_MODEL_ID)",
                value=st.session_state.get("vision_model_id", st.session_state["model_id"]),
                placeholder="Blank uses active KIE model or .env VISION_MODEL_ID",
                key="cfg_vision_model_id",
            )
            enable_decision_router = st.toggle(
                "Enable cheap decision/routing model fallback (units, pre-screen, category, EEIO)",
                value=bool(st.session_state.get("enable_decision_router", True)),
                key="cfg_decision_router",
            )
            decision_model_id = st.text_input(
                "Decision router model ID (override .env DECISION_MODEL_ID)",
                value=st.session_state.get("decision_model_id", "qwen/qwen3.7-flash:floor"),
                placeholder="e.g. qwen/qwen3.7-flash:floor",
                key="cfg_decision_model_id",
            )
        with col2:
            provider_options = defaults["provider_options"]
            current_provider = (
                st.session_state["model_provider"]
                if st.session_state["model_provider"] in provider_options
                else provider_options[0]
            )
            model_provider = st.selectbox(
                "KIE model provider (override .env)",
                options=provider_options,
                index=provider_options.index(current_provider),
                key="cfg_provider",
            )
            model_id = st.text_input(
                "Pinned model ID (override .env SCOPE3_MODEL_ID)",
                value=st.session_state["model_id"],
                key="cfg_model_id",
            )
            model_endpoint = st.text_input(
                "Gateway base URL (override .env OPENAI_BASE_URL)",
                value=st.session_state.get("model_endpoint", ""),
                placeholder="https://... (blank uses OpenAI default or .env)",
                key="cfg_model_endpoint",
            )
            model_version = st.text_input(
                "Pinned model version (defaults to model ID when blank)",
                value=st.session_state["model_version"],
                key="cfg_model_version",
            )
            api_key_env = st.text_input(
                "API key env var name (never stored as value)",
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
            st.session_state["vision_model_id"] = vision_model_id.strip()
            st.session_state["enable_decision_router"] = enable_decision_router
            st.session_state["decision_model_id"] = decision_model_id.strip()
            st.session_state["model_provider"] = model_provider
            st.session_state["model_id"] = model_id.strip()
            st.session_state["model_endpoint"] = model_endpoint.strip()
            st.session_state["model_version"] = model_version.strip() or model_id.strip()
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
                    "model_id": st.session_state["model_id"],
                    "model_endpoint": st.session_state["model_endpoint"],
                    "model_version": st.session_state["model_version"],
                    "api_key_env": api_key_env,
                    "target_f1": target_f1,
                    "hitl_threshold": hitl_threshold,
                    "reporting_year": int(reporting_year),
                    "capstone_output_dir": st.session_state.get(
                        "capstone_output_dir", "data/capstone_exports"
                    ),
                },
            )
            st.success("Project configuration saved to SQLite.", icon=":material/check_circle:")

    if st.session_state["run_mode"] == "capstone":
        from pathlib import Path

        with st.container(border=True):
            st.markdown("### Capstone report artifacts & output folder")
            st.caption(
                "Choose where Capstone mode writes drop-in report sections "
                "(`method.md`, `results.md`, `discussion.md`), disaggregated metrics "
                "(`capstone_metrics.csv`), and `capstone_summary.json`."
            )

            cap_col1, cap_col2 = st.columns([3, 1.2], vertical_alignment="bottom")
            with cap_col1:
                cap_dir_val = st.text_input(
                    "Capstone artifacts output folder",
                    value=st.session_state.get("capstone_output_dir", "data/capstone_exports"),
                    placeholder="e.g. data/capstone_exports or docs/reports/capstone_run",
                    key="cfg_capstone_output_dir",
                )
            with cap_col2:
                save_cap_dir = st.button(
                    "Save output folder",
                    type="primary",
                    icon=":material/folder_open:",
                    width="stretch",
                    key="cfg_capstone_save_dir_btn",
                )

            cleaned_cap_dir = cap_dir_val.strip() or "data/capstone_exports"
            if save_cap_dir:
                st.session_state["capstone_output_dir"] = cleaned_cap_dir
                target_db = HarnessDB(st.session_state["db_path"])
                target_db.upsert_project(
                    project_id=st.session_state["project_id"],
                    name=st.session_state["project_name"],
                    mode=st.session_state["run_mode"],
                    config={
                        "parser_choice": st.session_state["parser_choice"],
                        "enable_chart_vlm": st.session_state["enable_chart_vlm"],
                        "model_provider": st.session_state["model_provider"],
                        "model_id": st.session_state["model_id"],
                        "model_endpoint": st.session_state.get("model_endpoint", ""),
                        "model_version": st.session_state["model_version"],
                        "api_key_env": st.session_state["api_key_env"],
                        "target_f1": st.session_state["target_f1"],
                        "hitl_threshold": st.session_state["hitl_threshold"],
                        "reporting_year": int(st.session_state["reporting_year"]),
                        "capstone_output_dir": cleaned_cap_dir,
                    },
                )
                st.success(
                    f"Capstone output folder saved: `{cleaned_cap_dir}`",
                    icon=":material/check_circle:",
                )
            else:
                st.session_state["capstone_output_dir"] = cleaned_cap_dir

            resolved_cap_dir = Path(st.session_state["capstone_output_dir"]).expanduser()
            expected_files = (
                "method.md",
                "results.md",
                "discussion.md",
                "capstone_metrics.csv",
                "capstone_summary.json",
            )
            existing_files = [f for f in expected_files if (resolved_cap_dir / f).is_file()]
            m1, m2, m3 = st.columns(3)
            m1.metric(
                "Configured output folder",
                st.session_state["capstone_output_dir"],
                border=True,
            )
            m2.metric(
                "Generated artifacts found",
                f"{len(existing_files)} / {len(expected_files)}",
                border=True,
            )
            m3.metric(
                "Active tiers (.env)",
                "3 (frontier / mid / budget)",
                border=True,
            )

            st.caption(
                f"Resolved path: `{resolved_cap_dir.resolve()}` · "
                "PCFBench CV & locked-test reports are also saved in `docs/reports/`."
            )
            st.markdown("**Equivalent Capstone CLI command**")
            st.code(
                f"uv run scope3-harness capstone \\\n"
                f"  --db {st.session_state['db_path']} \\\n"
                f"  --output-dir {st.session_state['capstone_output_dir']}",
                language="bash",
            )

    if st.session_state["run_mode"] == "optimization":
        from pathlib import Path

        from src.evaluation.pcfbench import fetch_pcfbench_task7, load_fetch_manifest

        with st.container(border=True):
            st.markdown("### Evaluation & optimization (PCFBench Task 7)")
            st.caption(
                "Download Watershed-Climate/PCFBench `task7_epd.jsonl` (175 ground-truthed Environdec EPDs) "
                "and run CLI-first evaluation & AI-agent skill optimization. "
                "`expected_output` is isolated strictly for scoring and never passed to any LLM."
            )

            col_dir, col_lim, col_btn = st.columns([3, 1, 1.5], vertical_alignment="bottom")
            with col_dir:
                pcf_dir_str = st.text_input(
                    "PCFBench download folder",
                    value=st.session_state["pcfbench_dir"],
                    key="cfg_pcfbench_dir",
                )
            with col_lim:
                fetch_limit = st.number_input(
                    "Limit (0 = all)",
                    min_value=0,
                    max_value=175,
                    value=0,
                    step=5,
                    key="cfg_pcfbench_limit",
                )
            with col_btn:
                download_clicked = st.button(
                    "Download PCFBench & EPDs",
                    type="primary",
                    icon=":material/cloud_download:",
                    width="stretch",
                    key="cfg_pcfbench_download_btn",
                )

            st.session_state["pcfbench_dir"] = pcf_dir_str.strip()

            if download_clicked:
                progress_bar = st.progress(0.0, text="Starting PCFBench Task 7 download...")
                log_lines: list[str] = []
                with st.status(
                    "Downloading task7_epd.jsonl and Environdec EPDs...", expanded=True
                ) as status:
                    log_box = st.empty()

                    def on_progress(msg: str, pct: float) -> None:
                        log_lines.append(msg)
                        progress_bar.progress(pct, text=msg[:120])
                        log_box.code("\n".join(log_lines[-20:]), language="text")

                    try:
                        summary = fetch_pcfbench_task7(
                            Path(st.session_state["pcfbench_dir"]),
                            limit=int(fetch_limit) if int(fetch_limit) > 0 else None,
                            on_progress=on_progress,
                        )
                        status.update(
                            label=(
                                f"PCFBench fetch complete — {summary.downloaded} downloaded, "
                                f"{summary.cached} cached, {summary.unavailable} unavailable, {summary.errors} errors"
                            ),
                            state="complete",
                        )
                    except Exception as exc:
                        status.update(label=f"PCFBench download failed: {exc}", state="error")
                        st.error(str(exc), icon=":material/error:")

            manifest = load_fetch_manifest(st.session_state["pcfbench_dir"])
            if manifest:
                from src.evaluation.pcfbench_cv import build_hybrid_split, load_split_manifest

                ms = manifest.get("summary", {})
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Manifest rows", ms.get("total_rows", 0), border=True)
                m2.metric("Ready PDFs", ms.get("ready_pdfs", 0), border=True)
                m3.metric("Unavailable URLs", ms.get("unavailable", 0), border=True)
                m4.metric("Fetch errors", ms.get("errors", 0), border=True)

                split_info = load_split_manifest(st.session_state["pcfbench_dir"])
                if split_info:
                    s1, s2, s3 = st.columns(3)
                    s1.metric(
                        "Locked test EPDs", split_info.get("locked_test_size", 0), border=True
                    )
                    s2.metric("CV pool EPDs", split_info.get("cv_total_size", 0), border=True)
                    s3.metric("CV folds", split_info.get("n_folds", 5), border=True)
                elif ms.get("ready_pdfs", 0) >= 6:
                    if st.button(
                        "Build hybrid split (40 locked test + 5-fold CV)",
                        icon=":material/call_split:",
                        key="cfg_pcfbench_build_split_btn",
                    ):
                        try:
                            created = build_hybrid_split(
                                Path(st.session_state["pcfbench_dir"]), test_size=40, n_folds=5
                            )
                            st.success(
                                f"Split locked: {created['locked_test_size']} test + "
                                f"{created['cv_total_size']} across {created['n_folds']} CV folds.",
                                icon=":material/check_circle:",
                            )
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc), icon=":material/error:")

            st.markdown("**Evaluation & optimization CLI commands**")
            pcf_dir_val = st.session_state["pcfbench_dir"]
            provider_val = st.session_state["model_provider"]
            model_val = st.session_state["model_id"]
            ver_val = st.session_state["model_version"]
            st.code(
                f"# 1. Fetch PCFBench Task 7 JSONL and Environdec EPD PDFs (resumable)\n"
                f"uv run scope3-harness pcfbench fetch --output-dir {pcf_dir_val}\n\n"
                f"# 2. Build hybrid split (40 locked test + 5-fold CV on remaining fetched PDFs)\n"
                f"uv run scope3-harness pcfbench split --dir {pcf_dir_val} --test-size 40 --folds 5\n\n"
                f"# 3. Evaluate 5-fold CV pass rate (never touches the 40 locked test EPDs)\n"
                f"uv run scope3-harness pcfbench evaluate --dir {pcf_dir_val} --split cv "
                f"--provider {provider_val} --model {model_val} --model-version {ver_val}\n\n"
                f"# 4. Local SQLite ground-truth skill check (optional)\n"
                f"uv run scope3-harness optimize --db {st.session_state['db_path']} "
                f"--skill src/skills/construction_epd.v1.json "
                f"--provider {provider_val} --model {model_val} "
                f"--target-f1 {st.session_state['target_f1']}",
                language="bash",
            )

            with st.expander(
                "Standard AI-agent optimization instructions (copy into your coding agent)",
                expanded=False,
            ):
                agent_prompt = (
                    f"Optimize the KIE skill files in src/skills/ against the PCFBench Task 7 EPD corpus at `{pcf_dir_val}`:\n"
                    "1. Run `uv run scope3-harness pcfbench evaluate --dir "
                    f"{pcf_dir_val} --split cv --provider {provider_val} --model {model_val} --model-version {ver_val}` "
                    "to measure baseline per-fold and average 5-fold CV pass rate.\n"
                    "2. Inspect per-family failure diagnostics (wrong indicator, wrong module, unit mismatch, or missing bridge). "
                    "NEVER inspect or evaluate on the 40 locked test EPDs during iteration, and NEVER pass `expected_output` to the model.\n"
                    "3. Make small, targeted edits to the relevant family skill file in `src/skills/` (archiving the previous version to `src/skills/archive/`).\n"
                    "4. Re-run 5-fold CV evaluation. Keep the edit only if average CV pass rate improves; otherwise roll back from `src/skills/archive/`.\n"
                    "5. Only after CV optimization converges, run `--split test` once to report unbiased locked-test accuracy."
                )
                st.code(agent_prompt, language="markdown")
