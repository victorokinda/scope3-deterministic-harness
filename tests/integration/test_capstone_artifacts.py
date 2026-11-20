import json

from src.evaluation.reporting import (
    generate_comparison,
    generate_run_reports,
    verify_run_artifacts,
)


def _write_run(path, run_id, tier):
    path.mkdir(parents=True)
    (path / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "status": "blocked",
                "split": "synthetic",
                "evidence_class": "synthetic_only",
                "tier_id": tier,
                "stages": [],
                "errors": [],
                "external_processing": {"enabled": False},
                "source_inputs": [],
            }
        ),
        encoding="utf-8",
    )


def test_reports_are_source_free_deterministic_and_preserve_edits(tmp_path):
    run_dir = tmp_path / "runs" / "r1"
    _write_run(run_dir, "r1", "mid")
    outputs = generate_run_reports(run_dir)
    original = outputs["report.md"].read_text(encoding="utf-8")
    outputs["report.md"].write_text("user edit\n", encoding="utf-8")
    regenerated = generate_run_reports(run_dir)
    assert regenerated["report.md"].name == "report.v2.md"
    assert outputs["report.md"].read_text(encoding="utf-8") == "user edit\n"
    assert regenerated["report.md"].read_text(encoding="utf-8") == original
    assert "Source bytes" in original
    assert "NOT RUN" in original


def test_comparison_pins_exact_child_manifest_hashes_and_verifies_missing_source(tmp_path):
    run1, run2 = tmp_path / "runs" / "r1", tmp_path / "runs" / "r2"
    _write_run(run1, "r1", "frontier_high")
    _write_run(run2, "r2", "low")
    comparison = generate_comparison(tmp_path / "comparisons" / "c1", [run1, run2])
    payload = json.loads(comparison["manifest"].read_text(encoding="utf-8"))
    assert [item["run_id"] for item in payload["children"]] == ["r1", "r2"]
    assert all(item["manifest_sha256"] for item in payload["children"])
    (run1 / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": "r1",
                "status": "complete",
                "source_inputs": [{"reference": "sources/deleted.pdf", "sha256": "a" * 64}],
            }
        ),
        encoding="utf-8",
    )
    assert verify_run_artifacts(run1)["source_replay"] == "unavailable"


def test_run_verifier_checks_saved_output_hashes(tmp_path):
    run_dir = tmp_path / "runs" / "hash-check"
    _write_run(run_dir, "hash-check", "low")
    artifact = run_dir / "metrics.json"
    artifact.write_text('{"metrics": []}\n', encoding="utf-8")
    manifest_path = run_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    import hashlib

    manifest["artifact_hashes"] = {
        "metrics.json": hashlib.sha256(artifact.read_bytes()).hexdigest()
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert verify_run_artifacts(run_dir)["artifact_integrity"] == "verified"
    artifact.write_text("tampered\n", encoding="utf-8")
    result = verify_run_artifacts(run_dir)
    assert result["artifact_integrity"] == "mismatch"


def test_comparison_calculates_paired_case_deltas_and_lists_missing_cases(tmp_path):
    runs = []
    for run_id, tier, exact, case_ids in (
        ("base", "frontier_high", 1, ["c1", "c2"]),
        ("next", "mid", 0, ["c1"]),
    ):
        run_dir = tmp_path / "runs" / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "run_manifest.json").write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "status": "complete",
                    "tier_id": tier,
                    "split": "validation",
                    "mode": "Primary comparison (all three tiers)",
                    "ablation": None,
                    "input_manifest_sha256": "same-input-hash",
                    "skills": ["construction_epd"],
                    "input_case_count": len(case_ids),
                    "source_inputs": [],
                }
            ),
            encoding="utf-8",
        )
        (run_dir / "predictions.jsonl").write_text(
            "".join(json.dumps({"case_id": case_id}) + "\n" for case_id in case_ids),
            encoding="utf-8",
        )
        (run_dir / "metrics.json").write_text(
            json.dumps(
                {
                    "case_scores": [
                        {"case_id": case_id, "field": "identity", "exact_match": exact}
                        for case_id in case_ids
                    ]
                }
            ),
            encoding="utf-8",
        )
        runs.append(run_dir)

    comparison = generate_comparison(tmp_path / "comparisons" / "c1", runs)
    paired = json.loads(comparison["metrics"].read_text(encoding="utf-8"))
    assert paired["paired_metrics_status"] == "partial"
    assert paired["paired_deltas"][0]["case_count"] == 1
    assert paired["paired_deltas"][0]["exact_match_delta"] == "-1"
    assert paired["missing_cases"]["next"]["comparison_missing"] == ["c2"]
