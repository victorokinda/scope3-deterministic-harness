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


def test_reasoning_effort_vision_role_prefix_cache_and_mega_epd_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.extraction.client import _build_cache_friendly_messages
    from src.extraction.parsers import MAX_COMPACT_DOC_CHARS, _compact_document_for_llm
    from src.ingestion.parsers import (
        LayoutBlock,
        LayoutTable,
        ParsedDocument,
        ParsedPage,
        TableCell,
    )

    for var in ("SCOPE3_REASONING_EFFORT", "VISION_MODEL_ID", "VISION_REASONING_EFFORT"):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "SCOPE3_MODEL_PROVIDER=openai-compatible\n"
        "SCOPE3_MODEL_ID=deepseek-flash\n"
        "VISION_MODEL_ID=qwen3-vl-plus\n"
        "VISION_REASONING_EFFORT=medium\n"
        "OPENAI_API_KEY=sk-test\n"
        "OPENAI_BASE_URL=https://api.example.local/v1\n",
        encoding="utf-8",
    )
    default_prof = resolve_model_for_role("default", env_file=env_file)
    assert default_prof.reasoning_effort == "low"
    assert default_prof.to_model_config().reasoning_effort == "low"

    vision_prof = resolve_model_for_role("vision", env_file=env_file)
    assert vision_prof.model_id == "qwen3-vl-plus"
    assert vision_prof.reasoning_effort == "medium"

    with pytest.raises(ValidationError):
        ModelConfig(
            provider="openai",
            model_id="gpt-5-mini",
            model_version="2026-01",
            reasoning_effort="turbo",
        )

    # Prefix-cache layout: identical system prefix across docs + identical document prefix across retries
    m1 = _build_cache_friendly_messages(
        "SYS",
        {
            "model": {"model_id": "m"},
            "profile": {"purpose": "p"},
            "skill": {"skill_id": "construction_epd"},
            "document": {"document_id": "doc-1", "pages": [{"page": 1, "text": "A"}]},
            "repair_instruction": "Hint 1",
        },
    )
    m2 = _build_cache_friendly_messages(
        "SYS",
        {
            "model": {"model_id": "m"},
            "profile": {"purpose": "p"},
            "skill": {"skill_id": "construction_epd"},
            "document": {"document_id": "doc-2", "pages": [{"page": 1, "text": "B"}]},
            "repair_instruction": "Hint 2",
        },
    )
    m1_retry = _build_cache_friendly_messages(
        "SYS",
        {
            "model": {"model_id": "m"},
            "profile": {"purpose": "p"},
            "skill": {"skill_id": "construction_epd"},
            "document": {"document_id": "doc-1", "pages": [{"page": 1, "text": "A"}]},
            "repair_instruction": "Retry fix",
        },
    )
    assert m1[0]["content"] == m2[0]["content"]
    doc_prefix = m1[1]["content"].split("\n\nINSTRUCTION:\n", 1)[0]
    assert m1_retry[1]["content"].startswith(doc_prefix)

    # Mega-EPD cap: 40 pages with 40 PyMuPDF derived tables stay bounded <= MAX_COMPACT_DOC_CHARS
    big_pages = tuple(
        ParsedPage(
            page_number=i,
            width="612",
            height="792",
            rotation=0,
            blocks=(LayoutBlock(f"b-{i}", "text", f"Page {i} GWP-total A1-A3 " + ("x" * 2500), i),),
            tables=(),
        )
        for i in range(1, 41)
    )
    big_derived = tuple(
        LayoutTable(
            table_id=f"pymupdf-t-{i}",
            page_number=i,
            cells=(TableCell(f"c-{i}-0", "GWP-total 1.23E+02 " + ("y" * 2000), 0, 0),),
        )
        for i in range(1, 41)
    )
    mega_doc = ParsedDocument(
        document_id="mega-concrete",
        document_sha256="a" * 64,
        parser_name="pymupdf",
        parser_version="1.0",
        configuration={},
        pages=big_pages,
        derived_tables=big_derived,
    )
    compact = _compact_document_for_llm(mega_doc)
    assert compact["total_pages"] == 40
    assert compact["omitted_pages"] > 20
    assert len(str(compact)) < MAX_COMPACT_DOC_CHARS + 2000
