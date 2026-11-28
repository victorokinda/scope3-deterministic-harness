"""Environment & .env-backed provider/model configuration shared across CLI, runners, and UI."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from .models.config import ModelConfig

_ENV_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}|\$([A-Za-z_][A-Za-z0-9_]*)")

DEFAULT_DECISION_MODEL_ID = "qwen/qwen3.7-flash:floor"

ROLE_MODEL_ENV_KEYS: dict[str, tuple[str, ...]] = {
    "default": ("SCOPE3_MODEL_ID",),
    "optimize": ("SCOPE3_MODEL_ID",),
    "vision": ("VISION_MODEL_ID", "SCOPE3_MODEL_ID"),
    "decision": ("DECISION_MODEL_ID",),
    "frontier": ("FRONTIER_MODEL_ID", "SCOPE3_MODEL_ID"),
    "mid": ("MIDTIER_MODEL_ID", "SCOPE3_MODEL_ID"),
    "budget": ("BUDGETTIER_MODEL_ID", "SCOPE3_MODEL_ID"),
}

ROLE_OVERRIDE_PREFIX: dict[str, str] = {
    "default": "SCOPE3",
    "optimize": "SCOPE3",
    "vision": "VISION",
    "decision": "DECISION",
    "frontier": "FRONTIER",
    "mid": "MIDTIER",
    "budget": "BUDGETTIER",
}


def _expand_env_value(raw: str, lookup: dict[str, str]) -> str:
    """Expand ${VAR}, ${VAR:-default}, and $VAR against process env and prior .env keys."""

    def _replace(match: re.Match[str]) -> str:
        braced_name, default_val, bare_name = match.groups()
        name = braced_name or bare_name
        found = os.environ.get(name)
        if found is None or found == "":
            found = lookup.get(name, "")
        if not found and default_val is not None:
            return default_val
        return found

    return _ENV_VAR_RE.sub(_replace, raw)


def parse_dotenv_file(path: Path | str = ".env") -> dict[str, str]:
    """Parse KEY=VALUE pairs from a .env file with ${VAR}/$VAR expansion (never mutates os.environ)."""
    env_path = Path(path)
    if not env_path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        single_quoted = len(val) >= 2 and val[0] == val[-1] == "'"
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if not single_quoted:
            val = _expand_env_value(val, values)
        if key:
            values[key] = val
    return values


def _merged_env(env_file: Path | str = ".env") -> dict[str, str]:
    """Combine .env with process environment (exported process env vars win over .env)."""
    merged = parse_dotenv_file(env_file)
    for k, v in os.environ.items():
        if v != "":
            merged[k] = v
    return merged


def _first_nonempty(env: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        val = (env.get(key) or "").strip()
        if val:
            return val
    return None


@dataclass(frozen=True)
class ResolvedModelProfile:
    role: str
    provider: str
    model_id: str
    model_version: str
    endpoint: str | None
    api_key: SecretStr | None
    temperature: Decimal = Decimal("0.0")
    seed: int | None = 42
    reasoning_effort: str | None = "low"

    def to_model_config(self) -> ModelConfig:
        provider = "mock" if self.provider == "offline" else self.provider
        return ModelConfig(
            provider=provider,
            model_id=self.model_id,
            model_version=self.model_version,
            temperature=self.temperature,
            seed=self.seed,
            reasoning_effort=None if provider == "mock" else self.reasoning_effort,
            api_key=self.api_key,
            endpoint=self.endpoint,
        )

    def safe_summary(self) -> dict[str, Any]:
        """Return non-secret metadata suitable for UI display, logs, and manifests."""
        return {
            "role": self.role,
            "provider": self.provider,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "endpoint": self.endpoint,
            "reasoning_effort": self.reasoning_effort,
            "api_key_configured": self.api_key is not None,
        }


def resolve_model_for_role(
    role: str = "default",
    *,
    provider: str | None = None,
    model_id: str | None = None,
    model_version: str | None = None,
    endpoint: str | None = None,
    api_key_env: str | None = None,
    env_file: Path | str = ".env",
) -> ResolvedModelProfile:
    """Resolve provider, model ID, version, gateway URL, and API key from .env + overrides.

    Uses UPPER_SNAKE_CASE keys strictly:
      - SCOPE3_MODEL_ID -> default, optimize, vision
      - FRONTIER_MODEL_ID / MIDTIER_MODEL_ID / BUDGETTIER_MODEL_ID -> capstone tiers
      - Single OpenAI-compatible gateway: OPENAI_BASE_URL + SCOPE3_MODEL_API_KEY / OPENAI_API_KEY
        (optional per-role override via <ROLE>_BASE_URL and <ROLE>_API_KEY)
      - model_version defaults to model_id when SCOPE3_MODEL_VERSION is omitted.
    """
    role_key = role.strip().casefold()
    if role_key not in ROLE_MODEL_ENV_KEYS:
        raise ValueError(f"Unsupported model role: {role!r}")

    env = _merged_env(env_file)
    prefix = ROLE_OVERRIDE_PREFIX[role_key]

    resolved_model_id = (model_id or "").strip() or _first_nonempty(
        env, ROLE_MODEL_ENV_KEYS[role_key]
    )
    resolved_endpoint = (endpoint or "").strip() or _first_nonempty(
        env, (f"{prefix}_BASE_URL", "OPENAI_BASE_URL")
    )
    if role_key == "decision" and not resolved_model_id:
        if resolved_endpoint and "openrouter.ai" in resolved_endpoint.casefold():
            resolved_model_id = DEFAULT_DECISION_MODEL_ID
        else:
            resolved_model_id = _first_nonempty(
                env, ("BUDGETTIER_MODEL_ID", "SCOPE3_MODEL_ID")
            ) or DEFAULT_DECISION_MODEL_ID

    api_key_candidates: list[str] = []
    if api_key_env:
        api_key_candidates.append(api_key_env.strip())
    if prefix != "SCOPE3":
        api_key_candidates.append(f"{prefix}_API_KEY")
    api_key_candidates.extend(["SCOPE3_MODEL_API_KEY", "OPENAI_API_KEY"])
    raw_key = _first_nonempty(env, tuple(dict.fromkeys(api_key_candidates)))
    resolved_key = SecretStr(raw_key) if raw_key else None

    explicit_provider = (provider or "").strip()
    env_provider = (env.get("SCOPE3_MODEL_PROVIDER") or "").strip()
    if explicit_provider:
        resolved_provider = explicit_provider
    elif env_provider:
        resolved_provider = env_provider
    elif resolved_model_id and resolved_endpoint:
        resolved_provider = "openai-compatible"
    elif resolved_model_id and resolved_key is not None:
        resolved_provider = "openai"
    else:
        resolved_provider = "offline"

    if resolved_provider == "offline":
        final_model_id = resolved_model_id or "offline-heuristic"
        final_version = (model_version or "").strip() or "1.0"
        return ResolvedModelProfile(
            role=role_key,
            provider="offline",
            model_id=final_model_id,
            model_version=final_version,
            endpoint=None,
            api_key=None,
            reasoning_effort=None,
        )

    final_model_id = resolved_model_id or "offline-heuristic"
    final_version = (
        (model_version or "").strip()
        or _first_nonempty(env, (f"{prefix}_MODEL_VERSION", "SCOPE3_MODEL_VERSION"))
        or final_model_id
    )
    seed_raw = (env.get("SCOPE3_MODEL_SEED") or "42").strip()
    seed = int(seed_raw) if seed_raw.isdigit() else None
    temp_raw = (env.get("SCOPE3_MODEL_TEMPERATURE") or "0.0").strip()
    if role_key == "decision":
        dec_effort = _first_nonempty(env, ("DECISION_REASONING_EFFORT",))
        reasoning_effort = (
            None
            if not dec_effort or dec_effort.casefold() in {"default", "off", "unset", "none"}
            else dec_effort.casefold()
        )
    else:
        effort_raw = (
            _first_nonempty(env, (f"{prefix}_REASONING_EFFORT", "SCOPE3_REASONING_EFFORT")) or "low"
        ).casefold()
        reasoning_effort = None if effort_raw in {"default", "off", "unset"} else effort_raw

    return ResolvedModelProfile(
        role=role_key,
        provider=resolved_provider,
        model_id=final_model_id,
        model_version=final_version,
        endpoint=resolved_endpoint,
        api_key=resolved_key,
        temperature=Decimal(temp_raw),
        seed=seed,
        reasoning_effort=reasoning_effort,
    )


def resolve_capstone_tiers(
    *, offline: bool = False, env_file: Path | str = ".env"
) -> list[dict[str, Any]]:
    """Build the 3 Capstone tiers (frontier, mid, budget) from .env or offline mocks."""
    if offline:
        return [
            {
                "tier": "frontier",
                "provider": "offline",
                "model_id": "offline-frontier",
                "model_version": "1.0",
                "endpoint": None,
            },
            {
                "tier": "mid",
                "provider": "offline",
                "model_id": "offline-mid",
                "model_version": "1.0",
                "endpoint": None,
            },
            {
                "tier": "budget",
                "provider": "offline",
                "model_id": "offline-budget",
                "model_version": "1.0",
                "endpoint": None,
            },
        ]

    tiers: list[dict[str, Any]] = []
    for role in ("frontier", "mid", "budget"):
        prof = resolve_model_for_role(role, env_file=env_file)
        tiers.append(
            {
                "tier": role,
                "provider": prof.provider,
                "model_id": prof.model_id,
                "model_version": prof.model_version,
                "endpoint": prof.endpoint,
                "env_file": str(env_file),
            }
        )
    return tiers


def env_status_summary(env_file: Path | str = ".env") -> dict[str, Any]:
    """Return masked, non-secret status of .env provider and tier settings for UI/diagnostics."""
    env = _merged_env(env_file)
    default_prof = resolve_model_for_role("default", env_file=env_file)
    vision_prof = resolve_model_for_role("vision", env_file=env_file)
    decision_prof = resolve_model_for_role("decision", env_file=env_file)
    frontier_prof = resolve_model_for_role("frontier", env_file=env_file)
    mid_prof = resolve_model_for_role("mid", env_file=env_file)
    budget_prof = resolve_model_for_role("budget", env_file=env_file)
    return {
        "env_file_exists": Path(env_file).is_file(),
        "provider": default_prof.provider,
        "base_url": default_prof.endpoint or "(default OpenAI)",
        "api_key_configured": default_prof.api_key is not None,
        "default_model_id": default_prof.model_id,
        "vision_model_id": vision_prof.model_id,
        "decision_model_id": decision_prof.model_id,
        "frontier_model_id": frontier_prof.model_id,
        "midtier_model_id": mid_prof.model_id,
        "budgettier_model_id": budget_prof.model_id,
        "hitl_threshold": env.get("SCOPE3_HITL_THRESHOLD") or "0.90",
    }


def test_provider_connection(profile: ResolvedModelProfile) -> tuple[bool, str]:
    """Verify gateway reachability and credentials via a lightweight models.list() call."""
    if profile.provider == "offline":
        return True, "Offline heuristic mode active (no remote gateway required)."
    if profile.provider in {"openai", "openai-compatible"} and profile.api_key is None:
        return False, "API key is missing. Set OPENAI_API_KEY or SCOPE3_MODEL_API_KEY in .env."
    try:
        from openai import OpenAI

        key = profile.api_key.get_secret_value() if profile.api_key else "local-endpoint-no-key"
        client = OpenAI(api_key=key, base_url=profile.endpoint, timeout=10.0)
        models = client.models.list()
        ids = [m.id for m in list(models)[:5]]
        return (
            True,
            f"Connected to {profile.endpoint or 'OpenAI'} (sample models: {', '.join(ids) or 'ok'})",
        )
    except Exception as exc:
        return False, f"Connection failed: {exc}"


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
    model_version: str | None = None
    model_api_key: SecretStr | None = None
    model_temperature: Decimal = Decimal("0.0")
    model_seed: int | None = 42
    reasoning_effort: str | None = "low"
    hitl_threshold: Decimal = Decimal("0.90")
    log_level: str = "INFO"

    def pinned_model_config(self) -> ModelConfig:
        """Return explicit immutable inference settings or fail closed."""
        if not self.model_provider or not self.model_id:
            raise ValueError("model provider and model ID are required")
        version = self.model_version or self.model_id
        return ModelConfig(
            provider=self.model_provider,
            model_id=self.model_id,
            model_version=version,
            temperature=self.model_temperature,
            seed=self.model_seed,
            reasoning_effort=self.reasoning_effort,
            api_key=self.model_api_key,
        )


def load_settings() -> Settings:
    """Load settings from the process environment and optional local .env."""
    return Settings()
