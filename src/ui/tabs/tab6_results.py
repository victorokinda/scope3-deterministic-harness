"""Tab 6: Results comparison (spend-based baseline vs supplier-specific) & provenance export."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import streamlit as st

from src.store.db import HarnessDB


def _render_capstone_artifacts_panel() -> None:
    """Display preview & download controls for generated Capstone report sections."""
    cap_dir_raw = str(st.session_state.get("capstone_output_dir", "data/capstone_exports"))
    cap_dir = Path(cap_dir_raw).expanduser()
    artifact_specs = [
        ("method.md", "Method section", "text/markdown", ":material/article:"),
        ("results.md", "Results section", "text/markdown", ":material/bar_chart:"),
        ("discussion.md", "Discussion section", "text/markdown", ":material/forum:"),
        ("capstone_metrics.csv", "Metrics CSV", "text/csv", ":material/table_view:"),
        ("capstone_summary.json", "Summary JSON", "application/json", ":material/data_object:"),
    ]
    present = [
        (fname, lbl, mime, ico)
        for fname, lbl, mime, ico in artifact_specs
        if (cap_dir / fname).is_file()
    ]
    if not present and st.session_state.get("run_mode") != "capstone":
        return

    st.divider()
    with st.container(border=True):
        st.markdown("### Capstone report artifacts")
        st.caption(f"Output folder: `{cap_dir.resolve()}` *(configure in Tab 1 -> Capstone mode)*")
        if not present:
            st.info(
                "No Capstone artifacts generated in this folder yet. Run Tab 4 in Capstone mode "
                "or run `scope3-harness capstone --output-dir ...` to generate `method.md`, "
                "`results.md`, `discussion.md`, and `capstone_metrics.csv`.",
                icon=":material/info:",
            )
            return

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

        md_present = [fname for fname, _, mime, _ in present if mime == "text/markdown"]
        if md_present:
            preview_choice = st.segmented_control(
                "Preview report section",
                options=md_present,
                default=md_present[0],
                key="tab6_cap_preview_select",
            )
            if preview_choice:
                st.markdown((cap_dir / preview_choice).read_text(encoding="utf-8"))


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["results"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    runs = db.list_runs(project_id)
    if not runs:
        st.info("No completed runs yet. Execute Tab 4 to view results.", icon=":material/info:")
        _render_capstone_artifacts_panel()
        return

    run_ids = [r["run_id"] for r in runs]
    default_idx = (
        run_ids.index(st.session_state["last_run_id"])
        if st.session_state.get("last_run_id") in run_ids
        else 0
    )
    selected_run = st.selectbox(
        "Select run", options=run_ids, index=default_idx, key="results_run_select"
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

    _render_capstone_artifacts_panel()
