"""Tab 5: Visual HITL workbench + Ground-truthing / corpus annotation interface."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import streamlit as st

from src.pipeline.v2_runner import apply_hitl_override_and_calculate
from src.store.db import HarnessDB


def _render_hitl_queue(db: HarnessDB, project_id: str) -> None:
    runs = db.list_runs(project_id)
    if not runs:
        st.info(
            "No pipeline runs yet. Execute Tab 4 to populate the HITL review queue.",
            icon=":material/info:",
        )
        return

    run_ids = [r["run_id"] for r in runs]
    selected_run = st.selectbox("Select run to review", options=run_ids, key="hitl_run_select")
    extractions = db.list_run_extractions(selected_run)
    flagged = [e for e in extractions if not e.get("passed")]

    if not flagged:
        st.success(
            "All extracted items in this run passed provenance judging with zero HITL escalations.",
            icon=":material/verified:",
        )
        return

    st.caption(f"{len(flagged)} item(s) require human review.")
    for ext in flagged:
        item_id = ext.get("ledger_item_id") or ext["document_id"]
        with st.container(border=True):
            st.markdown(
                f"**Item `{item_id}`** — Document `{ext['provenance'].get('document_filename', ext['document_id'])}`"
            )
            st.caption(f"Judge theta: {ext.get('theta')} | State: {ext.get('triage_state')}")
            for reason in ext.get("reasons", []):
                st.warning(reason, icon=":material/flag:")

            with st.expander("Inspect extracted payload & provenance citations", expanded=False):
                st.json({"payload": ext["payload"], "provenance": ext["provenance"]})

            with st.form(f"hitl_form_{ext['extraction_id']}"):
                c1, c2, c3 = st.columns(3)
                with c1:
                    reviewer = st.text_input(
                        "Reviewer ID", value="analyst", key=f"rev_{ext['extraction_id']}"
                    )
                with c2:
                    gwp_val_str = st.text_input(
                        "Verified GWP factor value",
                        value="",
                        placeholder="e.g. 245.5",
                        key=f"val_{ext['extraction_id']}",
                    )
                with c3:
                    gwp_unit = st.text_input(
                        "Canonical factor unit",
                        value="kg_CO2e/kg",
                        key=f"unit_{ext['extraction_id']}",
                    )
                rationale = st.text_input(
                    "Decision rationale & page citation",
                    value="Verified directly from source EPD table",
                    key=f"rat_{ext['extraction_id']}",
                )
                with st.container(horizontal=True):
                    approve = st.form_submit_button(
                        "Approve & calculate", type="primary", icon=":material/check:"
                    )
                    abstain = st.form_submit_button(
                        "Abstain (keep spend baseline)", icon=":material/block:"
                    )

                if approve:
                    try:
                        val_dec = Decimal(gwp_val_str.strip())
                    except (InvalidOperation, ValueError):
                        st.error("Enter a valid numeric GWP value before approving.")
                    else:
                        out = apply_hitl_override_and_calculate(
                            db,
                            run_id=selected_run,
                            ledger_item_id=str(ext["ledger_item_id"]),
                            extraction_id=ext["extraction_id"],
                            reviewer=reviewer.strip() or "analyst",
                            action="approve",
                            override_value=val_dec,
                            override_unit=gwp_unit.strip(),
                            rationale=rationale.strip(),
                            reporting_year=int(st.session_state["reporting_year"]),
                        )
                        if out.get("calculated"):
                            st.success(f"Approved & calculated: {out['total_t_co2e']} tCO2e")
                        else:
                            st.warning(out.get("error", "Saved review without calculation."))
                elif abstain:
                    apply_hitl_override_and_calculate(
                        db,
                        run_id=selected_run,
                        ledger_item_id=str(ext["ledger_item_id"]),
                        extraction_id=ext["extraction_id"],
                        reviewer=reviewer.strip() or "analyst",
                        action="abstain",
                        override_value=None,
                        override_unit=None,
                        rationale=rationale.strip(),
                    )
                    st.info("Abstention recorded in HITL audit log.")


def _render_ground_truthing(db: HarnessDB) -> None:
    docs = db.list_documents(include_parsed=False)
    if not docs:
        st.info(
            "Ingest documents in Tab 3 before creating ground-truth annotations.",
            icon=":material/info:",
        )
        return

    existing_gt = {g["document_id"]: g for g in db.list_ground_truth()}
    doc_ids = [d["document_id"] for d in docs]
    doc_labels = {
        d[
            "document_id"
        ]: f"{d['filename']} ({d['category']}){' [Annotated]' if d['document_id'] in existing_gt else ''}"
        for d in docs
    }
    chosen_id = st.selectbox(
        "Document to annotate / validate",
        options=doc_ids,
        format_func=lambda x: doc_labels[x],
        key="gt_doc_select",
    )
    doc = db.get_document(chosen_id) or next(d for d in docs if d["document_id"] == chosen_id)
    prior = existing_gt.get(chosen_id, {}).get("expected", {})

    c_left, c_right = st.columns([3, 2])
    with c_left:
        st.markdown("**Parsed source text & tables preview**")
        pages = doc["parsed"].get("pages", [])
        preview_lines = []
        for p in pages[:3]:
            preview_lines.append(f"--- Page {p['page_number']} ---")
            for b in p.get("blocks", [])[:25]:
                preview_lines.append(b["text"])
        st.text_area(
            "Document text excerpt",
            value="\n".join(preview_lines) or "(No text blocks parsed)",
            height=320,
            disabled=True,
            key=f"gt_preview_{chosen_id}",
        )
    with c_right:
        with st.form(f"gt_form_{chosen_id}"):
            annotator = st.text_input("Annotator", value="victor", key=f"gt_ann_{chosen_id}")
            category = st.selectbox(
                "Corpus category",
                options=["construction_epd", "it_equipment_pcf"],
                index=0 if doc["category"] == "construction_epd" else 1,
                key=f"gt_cat_{chosen_id}",
            )
            gwp_value = st.text_input(
                "Gold GWP value", value=str(prior.get("gwp_value", "")), key=f"gt_val_{chosen_id}"
            )
            gwp_unit = st.text_input(
                "Gold GWP canonical unit",
                value=str(prior.get("gwp_unit", "kg_CO2e/kg")),
                key=f"gt_unit_{chosen_id}",
            )
            module = st.text_input(
                "Gold lifecycle module",
                value=str(prior.get("module", "A1-A3")),
                key=f"gt_mod_{chosen_id}",
            )
            indicator = st.text_input(
                "Gold indicator",
                value=str(prior.get("indicator", "GWP-total")),
                key=f"gt_ind_{chosen_id}",
            )
            declared_unit = st.text_input(
                "Gold declared unit",
                value=str(prior.get("declared_unit", "kg")),
                key=f"gt_du_{chosen_id}",
            )
            notes = st.text_input(
                "Annotation notes / page reference",
                value=existing_gt.get(chosen_id, {}).get("notes", ""),
                key=f"gt_notes_{chosen_id}",
            )

            if st.form_submit_button(
                "Save ground-truth label", type="primary", icon=":material/save:"
            ):
                db.update_document_category(chosen_id, category)
                db.upsert_ground_truth(
                    document_id=chosen_id,
                    annotator=annotator.strip() or "annotator",
                    category=category,
                    expected={
                        "gwp_value": gwp_value.strip() or None,
                        "gwp_unit": gwp_unit.strip() or None,
                        "module": module.strip() or None,
                        "indicator": indicator.strip() or None,
                        "declared_unit": declared_unit.strip() or None,
                    },
                    notes=notes.strip(),
                )
                st.success(
                    "Ground-truth annotation saved to SQLite.", icon=":material/check_circle:"
                )


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["hitl"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    view = st.segmented_control(
        "Workbench view",
        options=["hitl", "ground_truth"],
        format_func=lambda v: "HITL review queue" if v == "hitl" else "Ground-truth annotation",
        default="hitl",
        key="tab5_view_switch",
    )
    if view == "ground_truth":
        _render_ground_truthing(db)
    else:
        _render_hitl_queue(db, project_id)
