from src.config import Settings, load_settings


def test_settings_use_explicit_environment_names_and_redact_secrets() -> None:
    settings = Settings(SCOPE3_MODEL_API_KEY="secret")
    assert "secret" not in repr(settings)
    assert "secret" not in settings.model_dump_json()
    assert isinstance(load_settings(), Settings)
