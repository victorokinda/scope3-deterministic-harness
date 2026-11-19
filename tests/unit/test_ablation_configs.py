import pytest
from src.evaluation.configs import ModelMatrix, get_config


def test_four_ablation_contracts_and_fail_closed_model_pinning():
    assert [get_config(key).name for key in "ABCD"] == list("ABCD")
    with pytest.raises(ValueError):
        ModelMatrix(provider="p", model_id="latest", model_version="v1")
