"""Tab 3: Load EPD/PCF/PER documents from folder or upload into SQLite DB and link to ledger."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import streamlit as st

from src.ingestion.pipeline import ingest_file_to_db, ingest_folder_to_db
from src.store.db import HarnessDB


def render(db: HarnessDB, cfg: dict[str, Any]) -> None:
    tab_cfg = cfg["tabs"]["documents"]
    project_id = st.session_state["project_id"]

    st.subheader(tab_cfg["heading"])
    st.caption(tab_cfg["caption"])

    intake_mode = st.segmented_control(
        "Document intake method",
        options=["folder", "upload"],
        format_func=lambda m: "Local folder" if m == "folder" else "Upload files",
        default="folder",
        key="docs_intake_mode",
    )

    if intake_mode == "folder":
        with st.container(horizontal=True, vertical_alignment="bottom"):
            folder_str = st.text_input(
                "EPD / PCF / PER folder path",
                value=st.session_state.get("docs_folder_path", "data/raw_epds"),
                key="docs_folder_input",
            )
            ingest_btn = st.button(
                "Ingest folder to DB",
                type="primary",
                icon=":material/upload_file:",
                key="docs_ingest_folder_btn",
            )
        if ingest_btn:
            folder = Path(folder_str.strip()).expanduser()
            st.session_state["docs_folder_path"] = str(folder)
            if not folder.is_dir():
                st.error(f"Folder not found: {folder}", icon=":material/error:")
            else:
                with st.spinner("Parsing documents into versioned SQLite store..."):
                    outcomes = ingest_folder_to_db(
                        folder,
                        db,
                        parser_choice=st.session_state["parser_choice"],
                        enable_chart_vlm=st.session_state["enable_chart_vlm"],
                    )
                cached = sum(1 for o in outcomes if o.cached)
                fresh = sum(1 for o in outcomes if not o.cached and not o.error)
                errs = [o for o in outcomes if o.error]
                st.success(
                    f"Processed {len(outcomes)} file(s): {fresh} newly parsed, {cached} reused from DB cache, {len(errs)} error(s).",
                    icon=":material/check_circle:",
                )
                for err in errs:
                    st.warning(f"{err.filename}: {err.error}", icon=":material/warning:")
    else:
        uploads = st.file_uploader(
            "Upload EPD / PCF / PER files (PDF, HTML, XLSX)",
            type=["pdf", "html", "htm", "xlsx"],
            accept_multiple_files=True,
            key="docs_file_uploader",
        )
        if uploads and st.button(
            f"Ingest {len(uploads)} uploaded file(s)",
            type="primary",
            icon=":material/cloud_upload:",
            key="docs_ingest_uploads_btn",
        ):
            fresh = cached = 0
            for up in uploads:
                with tempfile.TemporaryDirectory() as tmpdir:
                    target = Path(tmpdir) / up.name
                    target.write_bytes(up.getvalue())
                    out = ingest_file_to_db(
                        target,
                        db,
                        parser_choice=st.session_state["parser_choice"],
                        enable_chart_vlm=st.session_state["enable_chart_vlm"],
                    )
                    if out.error:
                        st.warning(f"{out.filename}: {out.error}")
                    elif out.cached:
                        cached += 1
                    else:
                        fresh += 1
            st.success(f"Done: {fresh} newly parsed, {cached} reused from DB cache.")

    docs = db.list_documents()
    if docs:
        st.divider()
        st.markdown(f"**Versioned documents in SQLite ({len(docs)})**")
        st.dataframe(
            [
                {
                    "document_id": d["document_id"][:12] + "...",
                    "filename": d["filename"],
                    "category": d["category"],
                    "parser": f"{d['parser_name']} ({d['parser_version']})",
                    "pages": len(d["parsed"].get("pages", [])),
                    "charts_detected": len(d.get("chart_findings", [])),
                    "parse_version": d["parse_version"],
                    "sha256": d["sha256"][:12] + "...",
                }
                for d in docs
            ],
            width="stretch",
            alt="Ingested EPD and PCF documents in SQLite database",
        )

        # Quick ledger-to-document linking panel
        items = db.list_ledger_items(project_id)
        if items:
            with st.expander("Link ledger rows to ingested documents", expanded=False):
                doc_options = [""] + [d["document_id"] for d in docs]
                doc_names = {
                    "": "(Unlinked — spend-based only)",
                    **{d["document_id"]: d["filename"] for d in docs},
                }
                for item in items:
                    current = item.get("linked_document_id") or ""
                    if current not in doc_names:
                        # Match by filename if ledger supplied filename
                        by_name = next(
                            (d["document_id"] for d in docs if d["filename"] == current), ""
                        )
                        current = by_name
                    with st.container(horizontal=True, vertical_alignment="bottom"):
                        st.markdown(f"**{item['item_id']}** — {item['description'][:50]}")
                        chosen = st.selectbox(
                            f"Linked document for {item['item_id']}",
                            options=doc_options,
                            index=doc_options.index(current),
                            format_func=lambda x: doc_names[x],
                            label_visibility="collapsed",
                            key=f"link_doc_{item['item_id']}",
                        )
                        if chosen != (item.get("linked_document_id") or ""):
                            db.link_ledger_item_document(item["item_id"], chosen or None)
                            st.toast(f"Linked {item['item_id']} -> {doc_names[chosen]}")
