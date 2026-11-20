import json
from decimal import Decimal

from src.evaluation.project_runner import _score
from src.evaluation.reporting import render_run_report


def test_report_missing_metrics_stays_not_run_and_is_deterministic(tmp_path):
    (tmp_path / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": "synthetic-run",
                "status": "blocked",
                "split": "synthetic",
                "evidence_class": "synthetic_only",
                "tier_id": "NA",
                "external_processing": {"enabled": False},
                "stages": [],
                "errors": [{"code": "NOT_CONFIGURED"}],
            }
        ),
        encoding="utf-8",
    )
    first = render_run_report(tmp_path)
    second = render_run_report(tmp_path)
    assert first == second
    assert "NOT RUN" in first["capstone/results.md"]
    assert "synthetic_only" in first["capstone/method.md"]
    assert "source bytes" in first["capstone/method.md"]
    assert "Metrics: **NOT RUN**" in first["capstone/results.md"]


def test_unadjudicated_citation_and_numeric_fidelity_remain_not_run():
    metrics = _score(
        [
            {
                "prediction_projection": {},
                "citation_count": 1,
                "numeric_claim_count": 1,
                "triage_state": "NEEDS_REVIEW",
                "document_class": "construction_epd",
                "source_filename": "fixture.pdf",
            }
        ],
        [None],
        "synthetic_only",
        latency_seconds=Decimal("0.25"),
        run_id="fixture-run",
    )
    by_name = {item["name"]: item for item in metrics["metrics"]}
    assert by_name["citation_fidelity"]["status"] == "not_run"
    assert by_name["citation_fidelity"]["value"] is None
    assert by_name["numeric_fidelity"]["status"] == "not_run"
    assert by_name["numeric_fidelity"]["value"] is None


def test_metrics_break_down_by_source_format_and_configured_complexity():
    metrics = _score(
        [
            {
                "case_id": "case-1",
                "prediction_projection": {"identity": {}, "product_variants": []},
                "citation_count": 0,
                "numeric_claim_count": 0,
                "triage_state": "NEEDS_REVIEW",
                "document_class": "construction_epd",
                "source_filename": "report.pdf",
                "source_format": "pdf",
                "complexity_class": "dense-table-v1",
            }
        ],
        [{"identity": {}, "product_variants": []}],
        "synthetic_only",
        latency_seconds=Decimal("0.1"),
        run_id="case-run",
    )
    assert "pdf" in metrics["breakdowns"]["by_format"]
    assert "dense-table-v1" in metrics["breakdowns"]["by_complexity"]
    assert metrics["case_scores"][0]["complexity_class"] == "dense-table-v1"
