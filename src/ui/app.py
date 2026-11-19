"""Streamlit auditor workbench. Runs entirely against local captured artifacts."""

import importlib
from pathlib import Path

from src.ingestion.fingerprint import sha256_file
from src.ui.components import filter_cases
from src.ui.queue import REASONS, ReviewAction, ReviewStore
from src.ui.viewer import citation_location, local_source


def main() -> None:
    try:
        st = importlib.import_module("streamlit")
    except ImportError as exc:
        raise RuntimeError("Install the optional ui extra to launch the workbench") from exc
    st.set_page_config(page_title="Scope 3 Auditor Workbench", layout="wide")
    st.title("Scope 3 Auditor Workbench")
    st.caption("Local evidence review · synthetic fixtures are not benchmark evidence")
    reviewer = st.text_input("Reviewer ID (required for decisions)")
    cases = ReviewStore().cases()
    cols = st.columns(6)
    filters = [
        cols[0].selectbox("Project", ["All"] + sorted({c.project_id for c in cases})),
        cols[1].selectbox("Category", ["All", "construction_epd", "it_equipment_pcf"]),
        cols[2].selectbox("State", ["All"] + sorted({c.state for c in cases})),
        cols[3].selectbox("Severity", ["All", "low", "medium", "high"]),
        cols[4].selectbox("Reason", ["All", "UNRESOLVED_AMBIGUITY", "HARD_VALIDATION_FAILURE"]),
        cols[5].selectbox("Assignee", ["All", reviewer or "unassigned"]),
    ]
    visible = [c for c in cases if filters[0] == "All" or c.project_id == filters[0]]
    visible = filter_cases(
        visible,
        category=filters[1],
        state=filters[2],
        severity=filters[3],
        reason=filters[4],
        assignee=filters[5],
    )
    for case in visible:
        st.markdown(
            f"**{case.case_id}** · {case.project_id} · {case.state} · version {case.version}"
        )
    if visible:
        selected = st.selectbox("Case", visible, format_func=lambda c: c.case_id)
        payload = selected.payload or {}
        source_tab, evidence_tab, decisions_tab = st.tabs(
            ["Source", "Evidence and lineage", "Decision"]
        )
        with source_tab:
            source_hashes = payload.get("sourceHashes", [])
            source_root = Path("data/document_registry/sha256")
            found = False
            for digest in source_hashes:
                for path in source_root.glob(f"{digest}/source/*"):
                    try:
                        content = local_source(path)
                    except OSError as exc:
                        st.error(f"Source unavailable: {type(exc).__name__}")
                        continue
                    if sha256_file(path) != digest:
                        st.error("Registered source hash mismatch; source suppressed.")
                        continue
                    found = True
                    st.download_button(
                        f"Download verified source · {path.name}",
                        content,
                        file_name=path.name,
                        mime="application/octet-stream",
                    )
            if not found:
                st.info("No locally resolved source bytes are available for this case.")
        with evidence_tab:
            events = payload.get("events", [])
            review_events = [
                event
                for event in ReviewStore().events()
                if event.get("case_id") == selected.case_id
            ]
            for event in events:
                st.markdown(
                    f"**{event.get('event_type', 'event')}** · "
                    f"{event.get('timestamp', 'time unavailable')} · "
                    f"{event.get('reason_code', '')}"
                )
                if event.get("evidence_ids"):
                    st.caption("Evidence IDs: " + ", ".join(event["evidence_ids"]))
                st.json(event.get("new_values", {}))
            for event in review_events:
                st.markdown(
                    f"**{event.get('event_type', 'review event')}** · "
                    f"{event.get('actor_id', 'unknown actor')} · "
                    f"{event.get('reason_code', '')} · version {event.get('new_version', '?')}"
                )
                st.json(event.get("new_values", {"new_value": event.get("new_value")}))
                calculation = event.get("new_values", {}).get("calculation")
                if calculation:
                    st.markdown("**Version comparison**")
                    old_column, new_column = st.columns(2)
                    old_column.json(payload.get("result"))
                    new_column.json(calculation)
            citations = payload.get("citations", [])
            for citation in citations:
                st.caption(citation_location(citation))
            if not events and not review_events and not citations:
                st.json(payload)
        with decisions_tab:
            st.subheader("Original extraction")
            extraction_event = next(
                (
                    event
                    for event in payload.get("events", [])
                    if event.get("event_type") == "extraction"
                ),
                None,
            )
            st.json(
                extraction_event.get("new_values", {}).get("raw_extraction", {})
                if extraction_event
                else payload.get("extraction", {})
            )
            st.subheader("Validated handover")
            st.json(payload.get("handover") or {})
            st.subheader("Calculation impact")
            st.json(payload.get("result") or {})
        store = ReviewStore()
        if selected.state in {"NEEDS_REVIEW", "BLOCKED", "REVIEWED_ABSTAINED"}:
            if st.button("Start review", disabled=not reviewer):
                store.open_case(selected, reviewer)
                st.rerun()
        if selected.state == "IN_REVIEW":
            with decisions_tab, st.form("review-decision"):
                action_name = st.selectbox("Decision", ["accept", "edit", "select", "abstain"])
                reason = st.selectbox("Reason", sorted(REASONS))
                rationale = st.text_area("Justification (required)")
                citation = st.text_input("Citation ID (optional if no new evidence)")
                no_evidence = st.checkbox("No additional evidence; rationale above explains why")
                field_path = st.text_input("Changed field path (required for edit/select)")
                value = st.text_input("Proposed value")
                submit = st.form_submit_button("Record decision", disabled=not reviewer)
            if submit:
                try:
                    store.apply(
                        selected,
                        ReviewAction(
                            actor_id=reviewer,
                            action=action_name,
                            reason_code=reason,
                            rationale=rationale,
                            evidence_ids=(citation,) if citation else (),
                            no_additional_evidence=no_evidence,
                            field_path=field_path or None,
                            value=value if action_name in {"edit", "select"} else None,
                        ),
                    )
                    st.success("Decision appended as a new immutable review version.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
            with decisions_tab:
                st.caption(
                    "Approval records a new review version. Revalidation and calculation must "
                    "run before a result is eligible."
                )
    st.caption("Launch: streamlit run src/ui/app.py --server.headless true")


if __name__ == "__main__":
    main()
