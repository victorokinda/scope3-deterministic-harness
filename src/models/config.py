"""Pinned extraction inference configuration (SPEC_02 §7)."""

from decimal import Decimal

from pydantic import SecretStr, model_validator

from .common import StrictModel

_VALID_REASONING_EFFORTS = frozenset({"none", "minimal", "low", "medium", "high"})


class ModelConfig(StrictModel):
    provider: str
    model_id: str
    model_version: str
    temperature: Decimal = Decimal("0")
    seed: int | None = None
    reasoning_effort: str | None = None
    api_key: SecretStr | None = None
    endpoint: str | None = None

    @model_validator(mode="after")
    def explicit_pinned_model(self) -> "ModelConfig":
        for name, value in (
            ("provider", self.provider),
            ("model_id", self.model_id),
            ("model_version", self.model_version),
        ):
            if not value.strip() or value.casefold() == "latest":
                raise ValueError(f"{name} must be explicit and pinned; 'latest' is not allowed")
        if self.temperature != 0:
            raise ValueError("SPEC_02 requires temperature 0.0")
        if self.reasoning_effort is not None:
            norm = self.reasoning_effort.strip().casefold()
            if norm not in _VALID_REASONING_EFFORTS:
                raise ValueError(
                    f"reasoning_effort must be one of {sorted(_VALID_REASONING_EFFORTS)}; got {self.reasoning_effort!r}"
                )
            object.__setattr__(self, "reasoning_effort", norm)
        return self
