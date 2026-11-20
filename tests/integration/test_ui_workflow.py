import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.evaluation.project_runner import execute_project_evaluation
from src.ui.app import inventory_folder
from src.ui.queue import ReviewAction, ReviewCase, ReviewStore
from src.ui.workspace import (
    append_annotation,
    create_project,
    import_ledger,
    ingest_document,
    purge_source,
    save_project,
)


def test_review_action_is_validated_and_append_only(tmp_path):
    store = ReviewStore(tmp_path / "events.jsonl")
    case = ReviewCase(case_id="c1", project_id="p1", state="IN_REVIEW", version=1)
    action = ReviewAction(
        actor_id="reviewer-1",
        action="abstain",
        reason_code="OTHER",
        rationale="insufficient evidence",
        no_additional_evidence=True,
    )
    updated = store.apply(case, action, timestamp=datetime(2026, 1, 1, tzinfo=UTC))
    assert updated.state == "REVIEWED_ABSTAINED" and updated.version == 2
    assert len(store.events()) == 1
    with pytest.raises(ValueError):
        store.apply(case, action, timestamp=datetime(2026, 1, 1, tzinfo=UTC))


def test_project_creation_rejects_git_workspaces():
    with pytest.raises(ValueError, match="outside Git"):
        create_project(Path.cwd() / "data" / "test-workbench", "not-allowed")


def test_frozen_split_locks_project_complexity_taxonomy(tmp_path):
    root = tmp_path / "taxonomy-project"
    project = create_project(root, "synthetic taxonomy")
    project["complexity_taxonomy_version"] = "synthetic-v1"
    project["complexity_classes"] = ["simple", "complex"]
    save_project(root, project, event_type="taxonomy_saved", summary={})
    project["split_frozen"] = True
    save_project(root, project, event_type="split_frozen", summary={})
    project["complexity_classes"] = ["simple", "dense"]
    with pytest.raises(ValueError, match="locks the project complexity taxonomy"):
        save_project(root, project, event_type="taxonomy_changed", summary={})


def test_config_a_stays_blocked_without_research_adapter(tmp_path):
    root = tmp_path / "project"
    create_project(root, "synthetic-only")
    result = execute_project_evaluation(
        root,
        mode="A–D architecture ablation",
        split="synthetic",
        selected_tiers=["frontier_high"],
        skills=["construction_epd"],
        ablation="A",
    )
    manifest = json.loads((result["run_dirs"][0] / "run_manifest.json").read_text())
    assert manifest["status"] == "blocked"
    assert any(
        "Config A's unconstrained research adapter is not implemented" in error["message"]
        for error in manifest["errors"]
    )
    assert not (result["run_dirs"][0] / "predictions.jsonl").read_text(encoding="utf-8").strip()


def test_approval_revalidates_and_records_new_calculation_version(tmp_path):
    manifest = json.loads(Path("tests/fixtures/manifests/clean-a1-a3.json").read_text())
    original = json.dumps(manifest, sort_keys=True)
    store = ReviewStore(tmp_path / "events.jsonl")
    case = ReviewCase("case-clean", "project-clean", "IN_REVIEW", 1, manifest)
    action = ReviewAction(
        actor_id="reviewer-2",
        action="accept",
        reason_code="OTHER",
        rationale="Evidence supports the stored handover.",
        evidence_ids=("fixture-citation",),
    )
    updated = store.apply(case, action, timestamp=datetime(2026, 1, 1, tzinfo=UTC))
    assert updated.state == "CALCULATED" and updated.version == 3
    events = store.events()
    assert [event["event_type"] for event in events] == [
        "reviewer_decision",
        "revalidation_calculation",
    ]
    assert events[-1]["new_values"]["calculation"]
    assert json.dumps(manifest, sort_keys=True) == original


def test_folder_inventory_keeps_supported_and_unsupported_visible(tmp_path):
    (tmp_path / "report.pdf").write_bytes(b"synthetic marker")
    (tmp_path / "notes.txt").write_text("not opened")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "ignored.bin").write_bytes(b"not opened")
    rows = inventory_folder(tmp_path)
    assert [(row["name"], row["status"]) for row in rows] == [
        ("nested/ignored.bin", "unsupported"),
        ("notes.txt", "unsupported"),
        ("report.pdf", "selected_supported"),
    ]


def test_local_workspace_parses_synthetic_input_and_preserves_annotation_passes(tmp_path):
    root = tmp_path / "project"
    create_project(root, "synthetic-only")
    source = Path("tests/fixtures/synthetic/clean_epd.pdf")
    record = ingest_document(
        root,
        source,
        category="construction_epd",
        rights_status="not_applicable",
        access_basis="owner_provided",
        evaluation_eligible=False,
        restrictions="synthetic fixture",
        source_reference="synthetic fixture",
        authorization_id="local-owner",
    )
    assert record["parse_status"] == "parsed"
    ledger = import_ledger(
        root,
        Path("tests/fixtures/synthetic/ledger.csv"),
        Path("specs/contracts/ledger_header_map.v1.json"),
    )
    assert ledger["status"] == "imported"
    labels = {
        "identity": {"status": "unknown", "claims": []},
        "product_variants": [],
        "declared_units": [],
        "conversion_properties": [],
        "lifecycle_values": [],
        "citations": [],
        "scenario": {"status": "unknown", "claims": []},
        "requires_review": False,
        "abstain": False,
    }
    first = append_annotation(
        root,
        case_id="synthetic-case",
        source_id=record["document_id"],
        source_sha256=record["sha256"],
        annotator_id="owner-local-id",
        labels=labels,
        pass_number=1,
        blind_to_predictions=True,
        guideline_sha256="a" * 64,
    )
    second = append_annotation(
        root,
        case_id="synthetic-case",
        source_id=record["document_id"],
        source_sha256=record["sha256"],
        annotator_id="second-local-id",
        labels=labels,
        pass_number=2,
        blind_to_predictions=True,
        guideline_sha256="a" * 64,
    )
    assert first["annotation_version"] != second["annotation_version"]
    assert len(list((root / "annotations" / "records").glob("*/*.json"))) == 2
    project = json.loads((root / "project.json").read_text())
    project["documents"].append(record)
    project["annotators"]["owner_id"] = "owner-local-id"
    save_project(root, project, event_type="owner_configured", summary={})
    label_files = list((root / "annotations" / "labels").glob("*.json"))
    annotation_before = [path.read_bytes() for path in label_files]
    source_path = root / "sources" / "registry" / record["artifact_uri"]
    parse_path = root / record["parse_artifact"] if record.get("parse_artifact") else None
    disposition = purge_source(
        root,
        project,
        document_id=record["document_id"],
        owner_id="owner-local-id",
        disposition="Synthetic fixture cleanup after replay test.",
        confirmation="PURGE",
    )
    assert disposition["source_bytes_removed"] is True
    assert not source_path.exists()
    assert parse_path is None or not parse_path.exists()
    assert [path.read_bytes() for path in label_files] == annotation_before


def test_workbench_shows_stages_and_requires_explicit_blocked_launch(tmp_path):
    app_test = pytest.importorskip("streamlit.testing.v1")
    app = app_test.AppTest.from_file(Path.cwd() / "src/ui/app.py").run()
    assert not app.exception
    app.text_input[0].set_value(str(tmp_path / "project")).run()
    next(button for button in app.button if button.label == "Create or open project").click().run()
    assert not app.exception
    assert any("NOT RUN" in item.value for item in app.info)
    assert any(item.label == "Local document folder" for item in app.text_input)
    assert any(item.label == "Ledger file path (CSV or JSON)" for item in app.text_input)
    assert (
        next(item for item in app.selectbox if item.label == "Reference tier for ablation").value
        == ""
    )
    assert any(button.label == "Launch evaluation" and button.disabled for button in app.button)
    next(item for item in app.radio if item.label == "Evaluation mode").set_value(
        "Primary comparison (all three tiers)"
    ).run()
    next(item for item in app.selectbox if item.label == "Run split").set_value("synthetic").run()
    next(item for item in app.multiselect if item.label == "KIE skills").set_value(
        ["construction_epd"]
    ).run()
    next(item for item in app.checkbox if "I reviewed exact routing" in item.label).check().run()
    next(button for button in app.button if button.label == "Launch evaluation").click().run()
    assert not app.exception
    manifests = list((tmp_path / "project" / "runs").glob("*/run_manifest.json"))
    assert len(manifests) == 3
    assert all(json.loads(path.read_text())["status"] == "blocked" for path in manifests)
    assert any("blocked" in item.value.lower() for item in app.error)
    app.run()
    assert len(list((tmp_path / "project" / "runs").glob("*/run_manifest.json"))) == 3
    assert any("Gold annotations" in item.value for item in app.subheader)
    assert any("separate immutable passes" in item.value for item in app.subheader)
