"""Tab 2: Load procurement ledger (CSV/JSON/XLSX), preview rows, and show USEEIO baseline."""

from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import streamlit as st

from src.calculator.eeio import match_eeio_factor
from src.ingestion.flexible_ledger import load_flexible_ledger
from src.store.db import HarnessDB


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["ledger"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    source_mode = st.segmented_control(
        "Ledger input method",
        options=["upload", "local_path"],
        format_func=lambda m: "Upload file" if m == "upload" else "Local file path",
        default="upload",
        key="ledger_source_mode",
    )

    loaded_path: Path | None = None
    tmp_file_path: Path | None = None

    if source_mode == "upload":
        uploaded = st.file_uploader(
            "Select procurement ledger (CSV, JSON, or XLSX)",
            type=["csv", "json", "xlsx"],
            key="ledger_uploader",
        )
        if uploaded is not None:
            suffix = Path(uploaded.name).suffix
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
            tmp.write(uploaded.getvalue())
            tmp.close()
            tmp_file_path = Path(tmp.name)
            loaded_path = tmp_file_path
    else:
        with st.container(horizontal=True, vertical_alignment="bottom"):
            path_text = st.text_input(
                "Local ledger file path",
                value=st.session_state.get(
                    "ledger_local_path", "tests/fixtures/synthetic/ledger.csv"
                ),
                key="ledger_local_path_input",
            )
            if st.button("Load path", icon=":material/folder_open:", key="ledger_load_path_btn"):
                st.session_state["ledger_local_path"] = path_text.strip()
        candidate = Path(st.session_state.get("ledger_local_path", path_text.strip())).expanduser()
        if candidate.is_file():
            loaded_path = candidate

    if loaded_path is not None:
        try:
            parsed = load_flexible_ledger(loaded_path)
            with st.container(border=True):
                st.markdown("**Detected column mapping**")
                st.json(parsed.column_mapping)
                if parsed.warnings:
                    for w in parsed.warnings:
                        st.warning(w, icon=":material/warning:")

                preview_rows = []
                for item in parsed.items:
                    eeio = match_eeio_factor(item["description"], item.get("eeio_sector"))
                    spend_est = None
                    if item.get("total_price"):
                        spend_est = round(
                            Decimal(item["total_price"])
                            * eeio.factor.kg_co2e_per_usd
                            / Decimal(1000),
                            4,
                        )
                    preview_rows.append(
                        {
                            "item_id": item["item_id"],
                            "description": item["description"],
                            "quantity": item["quantity"],
                            "unit": item["unit"],
                            "total_price": item["total_price"],
                            "currency": item["currency"],
                            "linked_doc": item["linked_document_id"],
                            "eeio_factor": eeio.factor.factor_id,
                            "est_spend_tCO2e": str(spend_est) if spend_est is not None else "NA",
                        }
                    )
                st.dataframe(
                    preview_rows,
                    width="stretch",
                    alt="Procurement ledger preview with EEIO factor mapping",
                )

                if st.button(
                    f"Save {len(parsed.items)} ledger rows to database",
                    type="primary",
                    icon=":material/save:",
                    key="ledger_save_db_btn",
                ):
                    saved = db.replace_ledger_items(project_id, parsed.items)
                    st.success(
                        f"Saved {saved} ledger items to SQLite.", icon=":material/check_circle:"
                    )
                    st.rerun()
        except Exception as exc:
            st.error(f"Could not parse ledger: {exc}", icon=":material/error:")
        finally:
            if tmp_file_path is not None and tmp_file_path.exists():
                tmp_file_path.unlink(missing_ok=True)

    existing = db.list_ledger_items(project_id)
    if existing:
        st.divider()
        st.markdown(f"**Current ledger in database ({len(existing)} rows)**")
        st.dataframe(
            [
                {
                    "item_id": r["item_id"],
                    "description": r["description"],
                    "supplier": r["supplier"],
                    "quantity": r["quantity"],
                    "unit": r["unit"],
                    "total_price": r["total_price"],
                    "currency": r["currency"],
                    "linked_document_id": r["linked_document_id"],
                }
                for r in existing
            ],
            width="stretch",
            alt="Saved procurement ledger rows in SQLite",
        )
