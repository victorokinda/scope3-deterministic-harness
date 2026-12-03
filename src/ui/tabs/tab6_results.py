"""Tab 6: Results comparison (spend-based baseline vs supplier-specific) & provenance export."""

from __future__ import annotations

import csv
import io
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import streamlit as st

from src.evaluation.modes import generate_capstone_report_from_runs
from src.store.db import HarnessDB

_FIG_LINE_RE = re.compile(r"^!\[[^\]]*\]\(figures/[^)]+\)\s*$")


def _format_run_label(run: dict[str, Any]) -> str:
    tier = str(run.get("model_tier") or "default")
    model_id = str(run.get("model_id") or "unknown")
    summary = run.get("summary") or {}
    calc = summary.get("supplier_specific_calculated")
    total = summary.get("items_total")
    cost_raw = (summary.get("llm_telemetry") or {}).get("total_cost_usd")
    extras: list[str] = []
    if calc is not None and total is not None:
        extras.append(f"{calc}/{total} calc")
    if cost_raw is not None:
        extras.append(f"${Decimal(str(cost_raw)):.4f}")
    suffix = f" ({', '.join(extras)})" if extras else ""
    return f"{run['run_id']} — [{tier}] {model_id}{suffix}"


def _default_latest_tier_batch(runs: list[dict[str, Any]]) -> list[str]:
    """Pick at most one latest run per distinct tier (ordered frontier -> mid -> budget)."""
    tier_order = {"frontier": 0, "mid": 1, "midtier": 1, "budget": 2}
    latest_by_tier: dict[str, dict[str, Any]] = {}
    for r in runs:
        tier = str(r.get("model_tier") or "default")
        if tier not in latest_by_tier:
            latest_by_tier[tier] = r
    ordered = sorted(
        latest_by_tier.values(),
        key=lambda r: (tier_order.get(str(r.get("model_tier") or "").casefold(), 99), r["run_id"]),
    )
    return [str(r["run_id"]) for r in ordered]


def _render_capstone_artifacts_panel(
    db: HarnessDB,
    project_id: str,
    runs: list[dict[str, Any]],
) -> None:
    """Display run-scoped regeneration controls, previews, figures, and downloads for Capstone reports."""
    cap_dir_raw = str(st.session_state.get("capstone_output_dir", "data/capstone_exports"))
    cap_dir = Path(cap_dir_raw).expanduser()
    artifact_specs = [
        ("method.md", "Method section", "text/markdown", ":material/article:"),
        ("results.md", "Results section", "text/markdown", ":material/bar_chart:"),
        ("discussion.md", "Discussion section", "text/markdown", ":material/forum:"),
        ("capstone_tier_summary.csv", "Tier summary CSV", "text/csv", ":material/leaderboard:"),
        ("capstone_metrics.csv", "Category metrics CSV", "text/csv", ":material/table_view:"),
        ("capstone_per_document.csv", "Per-document audit CSV", "text/csv", ":material/fact_check:"),
        ("capstone_summary.json", "Summary JSON", "application/json", ":material/data_object:"),
    ]
    figure_specs = [
        (
            "tier_cost_accuracy_pareto.png",
            "Cost-accuracy Pareto frontier",
            "Scatter chart comparing total LLM run cost in USD against overall extraction F1 across model tiers",
        ),
        (
            "pcfbench_scoring_comparison.png",
            "Official PCFBench Task 7 scoring",
            "Grouped bar chart comparing official symmetric Within 2x, Full-Corpus Within 2x, Within 5x, and Verified Within 2x scores across model tiers",
        ),
        (
            "category_tier_f1_heatmap.png",
            "Category × tier F1 heatmap",
            "Heatmap of disaggregated extraction F1 scores across product categories and model tiers",
        ),
        (
            "matched_scope_ghg_materiality.png",
            "Matched-scope GHG materiality",
            "Grouped bar chart comparing matched-subset spend baseline, supplier-specific emissions, and hybrid portfolio totals in tCO2e",
        ),
        (
            "hitl_failure_taxonomy.png",
            "HITL escalation taxonomy",
            "Stacked horizontal bar chart categorizing provenance-gated HITL escalation causes per model tier",
        ),
    ]

    present = [
        (fname, lbl, mime, ico)
        for fname, lbl, mime, ico in artifact_specs
        if (cap_dir / fname).is_file()
    ]
    if not present and not runs and st.session_state.get("run_mode") != "capstone":
        return

    st.divider()
    with st.container(border=True):
        st.markdown("### Capstone report artifacts")
        st.caption(f"Output folder: `{cap_dir.resolve()}` *(configure in Tab 1 -> Capstone mode)*")

        # Strict run-scoped report regeneration from existing SQLite runs (zero LLM calls)
        if runs:
            runs_by_id = {str(r["run_id"]): r for r in runs}
            run_ids_all = [str(r["run_id"]) for r in runs]
            default_batch = _default_latest_tier_batch(runs)
            c_sel, c_btn = st.columns([3.4, 1.4], vertical_alignment="bottom", gap="small")
            with c_sel:
                selected_cap_runs = st.multiselect(
                    "Select specific run(s) for Capstone report (never aggregates unselected runs)",
                    options=run_ids_all,
                    default=default_batch,
                    format_func=lambda rid: _format_run_label(runs_by_id[rid]),
                    key="tab6_capstone_run_multiselect",
                )
            with c_btn:
                if st.button(
                    "Generate report",
                    type="primary",
                    icon=":material/summarize:",
                    width="stretch",
                    disabled=not selected_cap_runs,
                    key="tab6_regen_capstone_btn",
                ):
                    try:
                        generate_capstone_report_from_runs(
                            db,
                            run_ids=selected_cap_runs,
                            output_dir=cap_dir,
                            project_id=project_id,
                        )
                        st.success(
                            f"Generated run-scoped Capstone report for {len(selected_cap_runs)} run(s) in `{cap_dir}`.",
                            icon=":material/check_circle:",
                        )
                        # Refresh artifact list immediately in this rerun
                        present = [
                            (fname, lbl, mime, ico)
                            for fname, lbl, mime, ico in artifact_specs
                            if (cap_dir / fname).is_file()
                        ]
                    except Exception as exc:
                        st.error(f"Could not generate Capstone report: {exc}", icon=":material/error:")

        if not present:
            st.info(
                "No Capstone artifacts generated in this folder yet. Select run(s) above and click "
                "'Generate report', or execute Tab 4 in Capstone mode.",
                icon=":material/info:",
            )
            return

        # Show exact scoped run IDs if capstone_summary.json is present
        summary_path = cap_dir / "capstone_summary.json"
        if summary_path.is_file():
            try:
                meta = json.loads(summary_path.read_text(encoding="utf-8"))
                scoped_ids = meta.get("run_ids") or []
                if scoped_ids:
                    st.caption(
                        "Report strictly scoped to run ID(s): "
                        + ", ".join(f"`{rid}`" for rid in scoped_ids)
                    )
            except Exception:
                pass

        with st.container(horizontal=True):
            for fname, lbl, mime, ico in present:
                st.download_button(
                    f"Download {lbl}",
                    data=(cap_dir / fname).read_text(encoding="utf-8"),
                    file_name=fname,
                    mime=mime,
                    icon=ico,
                    key=f"tab6_dl_cap_{fname.replace('.', '_')}",
                )

        fig_dir = cap_dir / "figures"
        present_figs = [
            (fname, title, alt_txt)
            for fname, title, alt_txt in figure_specs
            if (fig_dir / fname).is_file()
        ]
        md_present = [fname for fname, _, mime, _ in present if mime == "text/markdown"]
        preview_options = list(md_present) + (["figures"] if present_figs else [])
        if preview_options:
            preview_choice = st.segmented_control(
                "Preview report section",
                options=preview_options,
                format_func=lambda opt: "Charts & figures" if opt == "figures" else opt,
                default=preview_options[0],
                key="tab6_cap_preview_select",
            )
            if preview_choice == "figures":
                for row_start in range(0, len(present_figs), 2):
                    cols = st.columns(2, gap="medium")
                    for col, (fname, title, alt_txt) in zip(
                        cols, present_figs[row_start : row_start + 2], strict=False
                    ):
                        with col:
                            img_bytes = (fig_dir / fname).read_bytes()
                            st.image(img_bytes, caption=title, alt=alt_txt, width="stretch")
                            st.download_button(
                                f"Download {title} PNG",
                                data=img_bytes,
                                file_name=fname,
                                mime="image/png",
                                icon=":material/image:",
                                key=f"tab6_dl_fig_{fname.replace('.', '_')}",
                            )
            elif preview_choice:
                raw_md = (cap_dir / preview_choice).read_text(encoding="utf-8")
                cleaned_md = "\n".join(
                    ln for ln in raw_md.splitlines() if not _FIG_LINE_RE.match(ln.strip())
                )
                st.markdown(cleaned_md)
                if preview_choice == "results.md" and present_figs:
                    st.markdown("### Embedded results figures")
                    for row_start in range(0, len(present_figs), 2):
                        cols = st.columns(2, gap="medium")
                        for col, (fname, title, alt_txt) in zip(
                            cols, present_figs[row_start : row_start + 2], strict=False
                        ):
                            with col:
                                st.image(
                                    (fig_dir / fname).read_bytes(),
                                    caption=title,
                                    alt=alt_txt,
                                    width="stretch",
                                )


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["results"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    runs = db.list_runs(project_id)
    if not runs:
        st.info("No completed runs yet. Execute Tab 4 to view results.", icon=":material/info:")
        _render_capstone_artifacts_panel(db, project_id, runs)
        return

    runs_by_id = {str(r["run_id"]): r for r in runs}
    run_ids = [str(r["run_id"]) for r in runs]
    default_idx = (
        run_ids.index(st.session_state["last_run_id"])
        if st.session_state.get("last_run_id") in run_ids
        else 0
    )
    selected_run = st.selectbox(
        "Select run",
        options=run_ids,
        index=default_idx,
        format_func=lambda rid: _format_run_label(runs_by_id[rid]),
        key="results_run_select",
    )

    calcs = db.list_run_calculations(selected_run)
    items_by_id = {i["item_id"]: i for i in db.list_ledger_items(project_id)}

    spend_total = sum(
        (Decimal(c["total_t_co2e"]) for c in calcs if c["method"] == "spend_based"), Decimal("0")
    )
    supplier_total = sum(
        (Decimal(c["total_t_co2e"]) for c in calcs if c["method"] == "supplier_specific"),
        Decimal("0"),
    )
    delta = supplier_total - spend_total

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Spend-based baseline (tCO2e)", f"{spend_total:.4f}", border=True)
    c2.metric("Supplier-specific (tCO2e)", f"{supplier_total:.4f}", border=True)
    c3.metric("Delta vs. baseline (tCO2e)", f"{delta:+.4f}", border=True)
    c4.metric("Total calculation traces", len(calcs), border=True)

    # Combine per ledger item for side-by-side comparison
    by_item: dict[str, dict[str, Any]] = {}
    for c in calcs:
        lid = c["ledger_item_id"]
        entry = by_item.setdefault(
            lid,
            {
                "item_id": lid,
                "description": items_by_id.get(lid, {}).get("description", ""),
                "spend_tCO2e": 0.0,
                "supplier_tCO2e": 0.0,
                "methods": [],
            },
        )
        if c["method"] == "spend_based":
            entry["spend_tCO2e"] = float(Decimal(c["total_t_co2e"]))
        else:
            entry["supplier_tCO2e"] = float(Decimal(c["total_t_co2e"]))
        entry["methods"].append(c["method"])

    rows = list(by_item.values())
    if rows:
        st.markdown("**Spend-based vs. supplier-specific comparison**")
        chart_data = {
            "Item": [r["item_id"] for r in rows],
            "Spend-based (tCO2e)": [r["spend_tCO2e"] for r in rows],
            "Supplier-specific (tCO2e)": [r["supplier_tCO2e"] for r in rows],
        }
        st.bar_chart(
            chart_data,
            x="Item",
            y=["Spend-based (tCO2e)", "Supplier-specific (tCO2e)"],
            alt="Bar chart comparing spend-based baseline and supplier-specific emissions by ledger item",
        )
        st.dataframe(
            rows, width="stretch", alt="Detailed Scope 3 calculation results per ledger item"
        )

    with st.expander("Inspect calculation traces & provenance", expanded=False):
        st.json(calcs)

    # Export buttons
    csv_buf = io.StringIO()
    writer = csv.DictWriter(
        csv_buf, fieldnames=["item_id", "description", "spend_tCO2e", "supplier_tCO2e", "methods"]
    )
    writer.writeheader()
    writer.writerows(rows)

    with st.container(horizontal=True):
        st.download_button(
            "Download results CSV",
            data=csv_buf.getvalue(),
            file_name=f"{selected_run}_results.csv",
            mime="text/csv",
            icon=":material/download:",
            key="dl_results_csv",
        )
        st.download_button(
            "Download full provenance JSON",
            data=json.dumps({"run_id": selected_run, "calculations": calcs}, indent=2),
            file_name=f"{selected_run}_provenance.json",
            mime="application/json",
            icon=":material/verified_user:",
            key="dl_provenance_json",
        )

    _render_capstone_artifacts_panel(db, project_id, runs)
