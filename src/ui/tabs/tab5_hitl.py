"""Tab 5: Visual HITL workbench + Ground-truthing / corpus annotation interface with PDF preview."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import streamlit as st

from src.pipeline.v2_runner import apply_hitl_override_and_calculate
from src.store.db import HarnessDB


def _render_pdf_viewer(doc: dict[str, Any], *, key_prefix: str, height: int = 600) -> None:
    """Render an inline PDF preview (native st.pdf with PyMuPDF fallback) + download/open button."""
    source_str = doc.get("source_path") or ""
    source_path = Path(source_str) if source_str else None
    filename = doc.get("filename") or (source_path.name if source_path else "document.pdf")

    if source_path is None or not source_path.is_file():
        st.warning(
            f"Original source file not found on disk (`{source_str or 'unknown path'}`). "
            "Parsed text and tables remain available from SQLite.",
            icon=":material/warning:",
        )
        return

    file_bytes = source_path.read_bytes()
    is_pdf = source_path.suffix.casefold() == ".pdf"

    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(f"Source file: `{source_path}`")
        st.download_button(
            "Download / open PDF" if is_pdf else "Download source file",
            data=file_bytes,
            file_name=filename,
            mime="application/pdf" if is_pdf else "application/octet-stream",
            icon=":material/open_in_new:",
            key=f"{key_prefix}_dl_src",
        )

    if not is_pdf:
        st.info(
            f"Inline PDF preview applies to PDF files (this source is `{source_path.suffix}`). "
            "Use the download button above or view parsed content alongside.",
            icon=":material/description:",
        )
        return

    try:
        st.pdf(
            file_bytes,
            height=height,
            alt=f"Inline PDF preview for {filename}",
            key=f"{key_prefix}_pdf_native",
        )
    except Exception:
        # Graceful PyMuPDF page-image fallback when streamlit-pdf is unavailable
        try:
            import pymupdf

            with pymupdf.open(stream=file_bytes, filetype="pdf") as pdf_doc:
                page_count = len(pdf_doc)
                if page_count == 0:
                    st.warning("PDF contains zero pages.")
                    return
                page_num = st.number_input(
                    "PDF page",
                    min_value=1,
                    max_value=page_count,
                    value=1,
                    step=1,
                    key=f"{key_prefix}_fallback_page",
                )
                pix = pdf_doc[int(page_num) - 1].get_pixmap(dpi=140)
                st.image(
                    pix.tobytes("png"),
                    caption=f"{filename} — page {int(page_num)} of {page_count}",
                    alt=f"Rendered page {int(page_num)} of {filename}",
                    width="stretch",
                )
        except Exception as exc:
            st.error(f"Could not render PDF preview: {exc}", icon=":material/error:")


def _render_parsed_preview(doc: dict[str, Any], *, key_prefix: str) -> None:
    """Render parsed text blocks and extracted tables from SQLite for verification."""
    pages = doc.get("parsed", {}).get("pages", [])
    if not pages:
        capture = doc.get("parsed", {}).get("capture", {})
        text = str(capture.get("text", ""))
        st.text_area(
            "Parsed source text",
            value=text[:8000] or "(No parsed text stored)",
            height=520,
            disabled=True,
            key=f"{key_prefix}_parsed_capture",
        )
        return

    page_numbers = [int(p["page_number"]) for p in pages]
    if len(page_numbers) > 1:
        selected_page = st.selectbox(
            "Parsed page",
            options=["All (first 5 pages)"] + [str(n) for n in page_numbers],
            index=0,
            key=f"{key_prefix}_parsed_page_sel",
        )
    else:
        selected_page = "1"

    target_pages = (
        pages[:5]
        if selected_page == "All (first 5 pages)"
        else [p for p in pages if str(p["page_number"]) == selected_page]
    )

    preview_lines: list[str] = []
    tables_found: list[tuple[int, dict[str, Any]]] = []
    for p in target_pages:
        preview_lines.append(f"--- Page {p['page_number']} ---")
        for b in p.get("blocks", [])[:40]:
            preview_lines.append(b["text"])
        for t in p.get("tables", []):
            tables_found.append((int(p["page_number"]), t))

    st.text_area(
        "Parsed text blocks",
        value="\n".join(preview_lines) or "(No text blocks parsed)",
        height=360,
        disabled=True,
        key=f"{key_prefix}_parsed_text",
    )

    if tables_found:
        st.markdown(f"**Parsed tables ({len(tables_found)})**")
        for idx, (pnum, tbl) in enumerate(tables_found[:6], start=1):
            cells = tbl.get("cells", [])
            if not cells:
                continue
            max_r = max(int(c["row_index"]) for c in cells)
            max_c = max(int(c["column_index"]) for c in cells)
            grid = [["" for _ in range(max_c + 1)] for _ in range(max_r + 1)]
            for c in cells:
                grid[int(c["row_index"])][int(c["column_index"])] = str(c.get("text", ""))
            st.caption(f"Page {pnum} — Table {idx}")
            st.dataframe(
                grid,
                width="stretch",
                alt=f"Parsed table {idx} from page {pnum}",
            )


def _format_run_duration(started_at: str | None, finished_at: str | None) -> str:
    """Format elapsed duration between ISO-8601 run timestamps."""
    if not started_at or not finished_at:
        return "—"
    try:
        start = datetime.fromisoformat(started_at)
        end = datetime.fromisoformat(finished_at)
        total_secs = max(0, int((end - start).total_seconds()))
    except ValueError:
        return "—"
    mins, secs = divmod(total_secs, 60)
    if mins >= 60:
        hrs, mins = divmod(mins, 60)
        return f"{hrs}h {mins}m {secs}s"
    if mins > 0:
        return f"{mins}m {secs}s"
    return f"{secs}s"


def _format_run_option(run: dict[str, Any]) -> str:
    """Format a run selector option showing tier, model ID, and HITL/calculation counts."""
    tier = run.get("model_tier") or "default"
    model_id = run.get("model_id") or "unknown-model"
    summary = run.get("summary") or {}
    hitl = summary.get("hitl_flagged")
    calc = summary.get("supplier_specific_calculated")
    total = summary.get("items_total")
    if hitl is not None and calc is not None and total is not None:
        return f"{run['run_id']} — [{tier}] {model_id} ({hitl} HITL, {calc}/{total} calc)"
    return f"{run['run_id']} — [{tier}] {model_id}"


def _step_hitl_item(ext_ids: list[str], delta: int) -> None:
    """Move the HITL review queue item selector backward or forward within bounds."""
    if not ext_ids:
        return
    cur = st.session_state.get("hitl_item_select")
    cur_idx = ext_ids.index(cur) if cur in ext_ids else 0
    next_idx = max(0, min(len(ext_ids) - 1, cur_idx + delta))
    st.session_state["hitl_item_select"] = ext_ids[next_idx]


def _render_hitl_item_card(
    db: HarnessDB,
    *,
    selected_run: str,
    ext: dict[str, Any],
    ext_ids: list[str],
    current_idx: int,
) -> None:
    """Render the single-item HITL review card, override form, and bottom Prev/Next controls."""
    item_id = ext.get("ledger_item_id") or ext["document_id"]
    filename = ext["provenance"].get("document_filename", ext["document_id"])
    skill_id = ext.get("skill_id") or ext["provenance"].get("skill_id") or "—"
    ext_model = ext.get("model_id") or "—"
    state = str(ext.get("triage_state") or ("AUTO_PASSED" if ext.get("passed") else "NEEDS_REVIEW"))
    reasons_list = [str(r) for r in ext.get("reasons", [])]
    is_bridge_block = state == "BLOCKED" and (
        bool(ext.get("provenance_complete"))
        or any("MISSING_UNIT_BRIDGE" in r for r in reasons_list)
    )

    with st.container(border=True):
        st.markdown(f"**Item `{item_id}`** — Document `{filename}`")
        with st.container(horizontal=True, vertical_alignment="center"):
            if ext.get("passed"):
                st.badge(state, icon=":material/verified:", color="green")
            elif state == "BLOCKED":
                st.badge("BLOCKED", icon=":material/block:", color="red")
            else:
                st.badge(state, icon=":material/rate_review:", color="orange")
            if is_bridge_block:
                st.badge("Missing unit bridge", icon=":material/straighten:", color="violet")
            st.caption(
                f"Model: `{ext_model}` · Skill: `{skill_id}` · Extraction theta: `{ext.get('theta')}`"
            )

        for reason in reasons_list:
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

    with st.container(horizontal=True, horizontal_alignment="distribute"):
        st.button(
            "Previous",
            icon=":material/arrow_back:",
            disabled=current_idx <= 0,
            help="Go to previous review item",
            key="hitl_prev_btn_bottom",
            on_click=_step_hitl_item,
            args=(ext_ids, -1),
        )
        st.button(
            "Next",
            icon=":material/arrow_forward:",
            icon_position="right",
            disabled=current_idx >= len(ext_ids) - 1,
            help="Go to next review item",
            key="hitl_next_btn_bottom",
            on_click=_step_hitl_item,
            args=(ext_ids, 1),
        )


def _render_hitl_queue(db: HarnessDB, project_id: str) -> None:
    runs = db.list_runs(project_id)
    if not runs:
        st.info(
            "No pipeline runs yet. Execute Tab 4 to populate the HITL review queue.",
            icon=":material/info:",
        )
        return

    runs_by_id = {r["run_id"]: r for r in runs}
    run_ids = [r["run_id"] for r in runs]

    c_run, c_scope = st.columns([3.2, 1.8], vertical_alignment="bottom", gap="small")
    with c_run:
        selected_run = st.selectbox(
            "Select run to review",
            options=run_ids,
            format_func=lambda rid: _format_run_option(runs_by_id[rid]),
            key="hitl_run_select",
        )
    with c_scope:
        scope = st.segmented_control(
            "Queue scope",
            options=["flagged", "all"],
            format_func=lambda s: "Flagged for HITL" if s == "flagged" else "All items in run",
            default="flagged",
            key="hitl_scope_filter",
        )

    run_meta = runs_by_id[selected_run]
    summary = run_meta.get("summary") or {}
    telemetry = summary.get("llm_telemetry") or {}
    tier = str(run_meta.get("model_tier") or "default")
    mode = str(run_meta.get("mode") or "default")
    status = str(run_meta.get("status") or "unknown")
    model_id = str(run_meta.get("model_id") or "unknown")
    provider = str(run_meta.get("model_provider") or "unknown")
    items_total = summary.get("items_total", 0)
    calc_count = summary.get("supplier_specific_calculated", 0)
    hitl_count = summary.get("hitl_flagged", 0)
    cost_raw = telemetry.get("total_cost_usd")
    cost_display = f"${Decimal(str(cost_raw)):.4f}" if cost_raw is not None else "—"
    duration_display = _format_run_duration(run_meta.get("started_at"), run_meta.get("finished_at"))

    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**Model:** `{model_id}`")
            st.badge(f"Tier: {tier}", icon=":material/layers:", color="blue")
            st.badge(f"Mode: {mode}", icon=":material/science:", color="gray")
            st.badge(
                f"Status: {status}",
                icon=":material/check_circle:",
                color="green" if status == "completed" else "orange",
            )
            st.caption(f"Provider: `{provider}` · Run `{selected_run}`")
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Supplier-specific calculated", f"{calc_count}/{items_total}")
        with m2:
            st.metric("Flagged for HITL", f"{hitl_count}/{items_total}")
        with m3:
            st.metric("Total LLM cost", cost_display)
        with m4:
            st.metric("Run duration", duration_display)

    extractions = db.list_run_extractions(selected_run)
    flagged = [e for e in extractions if not e.get("passed")]
    active_items = flagged if scope != "all" else extractions

    if not active_items:
        if scope != "all" and extractions:
            st.success(
                "All extracted items in this run passed provenance judging with zero HITL escalations. "
                "Switch Queue scope to 'All items in run' above to inspect passed items.",
                icon=":material/verified:",
            )
        else:
            st.info(
                "No extracted items recorded for this run.",
                icon=":material/info:",
            )
        return

    ext_ids = [e["extraction_id"] for e in active_items]
    ext_by_id = {e["extraction_id"]: e for e in active_items}
    ext_labels = {
        e["extraction_id"]: (
            f"{e.get('ledger_item_id') or e['document_id']} — "
            f"{e['provenance'].get('document_filename', e['document_id'])} "
            f"[{e.get('triage_state') or ('AUTO_PASSED' if e.get('passed') else 'NEEDS_REVIEW')}]"
        )
        for e in active_items
    }

    if st.session_state.get("hitl_item_select") not in ext_ids:
        st.session_state["hitl_item_select"] = ext_ids[0]
    current_idx = ext_ids.index(st.session_state["hitl_item_select"])

    c_prev, c_sel, c_next, c_mode = st.columns(
        [0.75, 3.25, 0.75, 2.25], vertical_alignment="bottom", gap="small"
    )
    with c_prev:
        st.button(
            "Prev",
            icon=":material/arrow_back:",
            width="stretch",
            disabled=current_idx <= 0,
            help="Go to previous review item",
            key="hitl_prev_btn",
            on_click=_step_hitl_item,
            args=(ext_ids, -1),
        )
    with c_sel:
        chosen_ext_id = st.selectbox(
            f"Item to review ({current_idx + 1} of {len(ext_ids)} — {len(flagged)}/{len(extractions)} flagged)",
            options=ext_ids,
            format_func=lambda x: ext_labels[x],
            key="hitl_item_select",
        )
    with c_next:
        st.button(
            "Next",
            icon=":material/arrow_forward:",
            icon_position="right",
            width="stretch",
            disabled=current_idx >= len(ext_ids) - 1,
            help="Go to next review item",
            key="hitl_next_btn",
            on_click=_step_hitl_item,
            args=(ext_ids, 1),
        )
    with c_mode:
        preview_layout = st.segmented_control(
            "Source preview layout",
            options=["compact", "pdf", "parsed"],
            format_func=lambda m: {
                "compact": "Review only",
                "pdf": "PDF + review",
                "parsed": "Parsed + review",
            }[m],
            default="compact",
            key="hitl_preview_layout",
        )

    ext = ext_by_id[chosen_ext_id]
    if preview_layout in ("pdf", "parsed"):
        src_doc = db.get_document(ext["document_id"])
        col_source, col_review = st.columns([2.6, 2.4])
        with col_source:
            if not src_doc:
                st.warning("Source document record not found in SQLite.")
            elif preview_layout == "pdf":
                st.markdown("**In-browser PDF preview**")
                _render_pdf_viewer(src_doc, key_prefix=f"hitl_{ext['extraction_id']}", height=620)
            else:
                st.markdown("**Parsed source text & tables**")
                _render_parsed_preview(src_doc, key_prefix=f"hitl_{ext['extraction_id']}")
        with col_review:
            _render_hitl_item_card(
                db,
                selected_run=selected_run,
                ext=ext,
                ext_ids=ext_ids,
                current_idx=current_idx,
            )
    else:
        _render_hitl_item_card(
            db,
            selected_run=selected_run,
            ext=ext,
            ext_ids=ext_ids,
            current_idx=current_idx,
        )


def _step_gt_document(doc_ids: list[str], delta: int) -> None:
    """Move the ground-truth document selector backward or forward within bounds."""
    if not doc_ids:
        return
    cur = st.session_state.get("gt_doc_select")
    cur_idx = doc_ids.index(cur) if cur in doc_ids else 0
    next_idx = max(0, min(len(doc_ids) - 1, cur_idx + delta))
    st.session_state["gt_doc_select"] = doc_ids[next_idx]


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

    if st.session_state.get("gt_doc_select") not in doc_ids:
        st.session_state["gt_doc_select"] = doc_ids[0]
    current_idx = doc_ids.index(st.session_state["gt_doc_select"])
    annotated_count = sum(1 for did in doc_ids if did in existing_gt)

    c_prev, c_sel, c_next, c_mode = st.columns(
        [0.75, 3.25, 0.75, 2.25], vertical_alignment="bottom", gap="small"
    )
    with c_prev:
        st.button(
            "Prev",
            icon=":material/arrow_back:",
            width="stretch",
            disabled=current_idx <= 0,
            help="Go to previous document",
            key="gt_prev_btn",
            on_click=_step_gt_document,
            args=(doc_ids, -1),
        )
    with c_sel:
        chosen_id = st.selectbox(
            f"Document to annotate / validate ({current_idx + 1} of {len(doc_ids)} — {annotated_count}/{len(doc_ids)} annotated)",
            options=doc_ids,
            format_func=lambda x: doc_labels[x],
            key="gt_doc_select",
        )
    with c_next:
        st.button(
            "Next",
            icon=":material/arrow_forward:",
            icon_position="right",
            width="stretch",
            disabled=current_idx >= len(doc_ids) - 1,
            help="Go to next document",
            key="gt_next_btn",
            on_click=_step_gt_document,
            args=(doc_ids, 1),
        )
    with c_mode:
        preview_layout = st.segmented_control(
            "Source preview layout",
            options=["split", "pdf", "parsed"],
            format_func=lambda m: {
                "split": "PDF + parsed",
                "pdf": "PDF only",
                "parsed": "Parsed text & tables",
            }[m],
            default="split",
            key="gt_preview_layout",
        )

    doc = db.get_document(chosen_id) or next(d for d in docs if d["document_id"] == chosen_id)
    prior = existing_gt.get(chosen_id, {}).get("expected", {})

    if preview_layout == "split":
        col_pdf, col_parsed, col_form = st.columns([2.4, 2.0, 1.6])
        with col_pdf:
            st.markdown("**In-browser PDF preview**")
            _render_pdf_viewer(doc, key_prefix=f"gt_{chosen_id}", height=620)
        with col_parsed:
            st.markdown("**Parsed source text & tables**")
            _render_parsed_preview(doc, key_prefix=f"gt_{chosen_id}")
    else:
        col_source, col_form = st.columns([3, 2])
        with col_source:
            if preview_layout == "pdf":
                st.markdown("**In-browser PDF preview**")
                _render_pdf_viewer(doc, key_prefix=f"gt_{chosen_id}", height=650)
            else:
                st.markdown("**Parsed source text & tables**")
                _render_parsed_preview(doc, key_prefix=f"gt_{chosen_id}")

    with col_form:
        st.markdown("**Gold ground-truth label**")
        categories = [
            "construction_epd",
            "it_equipment_pcf",
            "metal_mineral_plastic_glass",
            "food_beverages",
            "chemical",
            "paper_plastic",
            "textiles",
            "general_epd",
        ]
        default_cat_idx = categories.index(doc["category"]) if doc["category"] in categories else 0
        with st.form(f"gt_form_{chosen_id}"):
            annotator = st.text_input("Annotator", value="victor", key=f"gt_ann_{chosen_id}")
            category = st.selectbox(
                "Corpus category",
                options=categories,
                index=default_cat_idx,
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

        with st.container(horizontal=True, horizontal_alignment="distribute"):
            st.button(
                "Previous",
                icon=":material/arrow_back:",
                disabled=current_idx <= 0,
                help="Go to previous document",
                key="gt_prev_btn_bottom",
                on_click=_step_gt_document,
                args=(doc_ids, -1),
            )
            st.button(
                "Next",
                icon=":material/arrow_forward:",
                icon_position="right",
                disabled=current_idx >= len(doc_ids) - 1,
                help="Go to next document",
                key="gt_next_btn_bottom",
                on_click=_step_gt_document,
                args=(doc_ids, 1),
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
