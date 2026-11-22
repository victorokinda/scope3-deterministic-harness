"""Tab 6: Results comparison (spend-based baseline vs supplier-specific) & provenance export."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from typing import Any

import streamlit as st

from src.store.db import HarnessDB


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["results"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    runs = db.list_runs(project_id)
    if not runs:
        st.info("No completed runs yet. Execute Tab 4 to view results.", icon=":material/info:")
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
