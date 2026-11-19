import pytest
from pydantic import ValidationError
from src.config import Settings, load_settings
from src.models.config import ModelConfig


def test_settings_use_explicit_environment_names_and_redact_secrets() -> None:
    settings = Settings(SCOPE3_MODEL_API_KEY="secret")
    assert "secret" not in repr(settings)
    assert "secret" not in settings.model_dump_json()
    assert isinstance(load_settings(), Settings)


def test_model_config_requires_explicit_pinned_version_and_zero_temperature() -> None:
    with pytest.raises(ValidationError):
        ModelConfig(provider="openai", model_id="gpt", model_version="latest")
    with pytest.raises(ValidationError):
        ModelConfig(provider="openai", model_id="gpt", model_version="2026-01", temperature="0.2")
    config = ModelConfig(provider="openai", model_id="gpt", model_version="2026-01", seed=None)
    assert config.seed is None
