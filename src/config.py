"""Environment-backed settings shared by the harness applications."""

from decimal import Decimal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration; secrets are hidden from normal model reprs."""

    model_config = SettingsConfigDict(
        env_prefix="SCOPE3_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    model_provider: str | None = None
    model_id: str | None = None
    model_api_key: SecretStr | None = None
    model_temperature: Decimal = Decimal("0.0")
    model_seed: int | None = 42
    hitl_threshold: Decimal = Decimal("0.90")
    log_level: str = "INFO"


def load_settings() -> Settings:
    """Load settings from the process environment and optional local .env."""

    return Settings()
