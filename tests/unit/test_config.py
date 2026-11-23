from pathlib import Path

import pytest
from pydantic import ValidationError
from src.config import (
    Settings,
    env_status_summary,
    load_settings,
    resolve_capstone_tiers,
    resolve_model_for_role,
)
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


def test_dotenv_resolves_gateway_and_four_upper_snake_case_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "SCOPE3_MODEL_PROVIDER",
        "SCOPE3_MODEL_ID",
        "SCOPE3_MODEL_VERSION",
        "SCOPE3_MODEL_API_KEY",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "FRONTIER_MODEL_ID",
        "MIDTIER_MODEL_ID",
        "BUDGETTIER_MODEL_ID",
        "FRONTIER_API_KEY",
        "FRONTIER_BASE_URL",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "SCOPE3_MODEL_PROVIDER=openai-compatible\n"
        "SCOPE3_MODEL_ID=gateway/default-2026-01\n"
        "OPENAI_API_KEY=sk-test-secret-value\n"
        "OPENAI_BASE_URL=https://gateway.example.local/v1\n"
        "FRONTIER_MODEL_ID=gateway/frontier-2026-01\n"
        "MIDTIER_MODEL_ID=gateway/mid-2026-01\n"
        "BUDGETTIER_MODEL_ID=gateway/budget-2026-01\n",
        encoding="utf-8",
    )

    for role in ("default", "optimize", "vision"):
        prof = resolve_model_for_role(role, env_file=env_file)
        assert prof.provider == "openai-compatible"
        assert prof.model_id == "gateway/default-2026-01"
        assert prof.model_version == "gateway/default-2026-01"
        assert prof.endpoint == "https://gateway.example.local/v1"
        assert prof.api_key is not None
        assert prof.api_key.get_secret_value() == "sk-test-secret-value"

    tiers = resolve_capstone_tiers(offline=False, env_file=env_file)
    assert [t["model_id"] for t in tiers] == [
        "gateway/frontier-2026-01",
        "gateway/mid-2026-01",
        "gateway/budget-2026-01",
    ]
    assert all(t["endpoint"] == "https://gateway.example.local/v1" for t in tiers)

    # Masked status must NEVER leak secret values
    status = env_status_summary(env_file=env_file)
    assert status["api_key_configured"] is True
    assert "sk-test-secret-value" not in str(status)

    # Explicit CLI/UI override takes precedence over .env
    overridden = resolve_model_for_role("default", model_id="custom/override-1", env_file=env_file)
    assert overridden.model_id == "custom/override-1"
    assert overridden.model_version == "custom/override-1"


def test_dotenv_expands_exported_shell_var_references(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "SCOPE3_MODEL_PROVIDER",
        "SCOPE3_MODEL_ID",
        "SCOPE3_MODEL_API_KEY",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "UNSET_KEY_VAR",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GAP_CAP", "sk-from-zshrc-secret")

    env_file = tmp_path / ".env"
    env_file.write_text(
        "SCOPE3_MODEL_PROVIDER=openai-compatible\n"
        "MIDTIER_MODEL_ID=gemini-2.5-flash\n"
        "SCOPE3_MODEL_ID=${MIDTIER_MODEL_ID}\n"
        "OPENAI_API_KEY=${GAP_CAP}\n"
        "OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/\n",
        encoding="utf-8",
    )

    prof = resolve_model_for_role("default", env_file=env_file)
    assert prof.model_id == "gemini-2.5-flash"
    assert prof.api_key is not None
    assert prof.api_key.get_secret_value() == "sk-from-zshrc-secret"

    # Unset ${VAR} expands to empty rather than treating literal '${UNSET_KEY_VAR}' as a key
    env_unset = tmp_path / ".env.unset"
    env_unset.write_text("OPENAI_API_KEY=${UNSET_KEY_VAR}\n", encoding="utf-8")
    prof_unset = resolve_model_for_role("default", env_file=env_unset)
    assert prof_unset.api_key is None
