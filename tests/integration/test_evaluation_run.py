from src.evaluation.dataset import load_dataset
from src.evaluation.runner import evaluate


def test_offline_synthetic_evaluation_is_labeled():
    dataset = load_dataset("synthetic")
    result = evaluate("B", dataset)
    assert result["split"] == "synthetic"
    assert result["evidence_class"] == "synthetic_only"
    assert result["case_count"] > 0
