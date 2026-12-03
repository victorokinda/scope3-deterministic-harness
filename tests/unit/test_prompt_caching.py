"""Unit tests for prompt-cache payload structuring and usage/cost telemetry normalization."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from src.extraction.client import (
    _build_cache_friendly_messages,
    _supports_explicit_cache_control,
    extract_usage_from_completion,
)
from src.pipeline.v2_runner import _aggregate_llm_telemetry


def test_cache_friendly_messages_plain_and_explicit_breakpoints() -> None:
    base_req: dict[str, Any] = {
        "model": {"provider": "openai-compatible", "model_id": "m1"},
        "profile": {"purpose": "scope3"},
        "skill": {"skill_id": "construction_epd", "version": "1.0.1"},
        "document": {"document_id": "doc-1", "pages": [{"page": 1, "text": "A1-A3: 100"}]},
        "repair_instruction": "Extract A1-A3.",
    }
    req_retry = {**base_req, "repair_instruction": "Repair citations."}
    req_doc2 = {
        **base_req,
        "document": {"document_id": "doc-2", "pages": [{"page": 1, "text": "A1-A3: 200"}]},
    }

    # Plain string mode: system prefix byte-identical across docs; document precedes INSTRUCTION
    plain_1 = _build_cache_friendly_messages("SYS", base_req, use_cache_control=False)
    plain_2 = _build_cache_friendly_messages("SYS", req_doc2, use_cache_control=False)
    assert plain_1[0]["content"] == plain_2[0]["content"]
    assert isinstance(plain_1[1]["content"], str)
    assert plain_1[1]["content"].index('"document"') < plain_1[1]["content"].index("INSTRUCTION:")

    # Explicit cache_control mode (OpenRouter / Anthropic): two nested ephemeral breakpoints
    cc_1 = _build_cache_friendly_messages("SYS", base_req, use_cache_control=True)
    cc_retry = _build_cache_friendly_messages("SYS", req_retry, use_cache_control=True)
    assert cc_1[0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert cc_1[1]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in cc_1[1]["content"][1]
    # System + document blocks are byte-identical across retry instructions
    assert cc_1[0]["content"] == cc_retry[0]["content"]
    assert cc_1[1]["content"][0] == cc_retry[1]["content"][0]
    assert cc_1[1]["content"][1]["text"] != cc_retry[1]["content"][1]["text"]


def test_explicit_cache_control_endpoint_detection() -> None:
    assert _supports_explicit_cache_control("https://openrouter.ai/api/v1", "deepseek/v4")
    assert _supports_explicit_cache_control("https://api.anthropic.com/v1", "claude-sonnet-4")
    assert _supports_explicit_cache_control(None, "anthropic/claude-3.5-sonnet")
    assert not _supports_explicit_cache_control("http://localhost:11434/v1", "llama3.1")
    assert not _supports_explicit_cache_control("https://api.openai.com/v1", "gpt-4o-mini")


def test_extract_usage_from_completion_and_aggregation() -> None:
    # OpenRouter / OpenAI shape
    or_comp = SimpleNamespace(
        model="deepseek/deepseek-v4.1-flash-1017:floor",
        provider="Wafer",
        usage={
            "prompt_tokens": 10000,
            "completion_tokens": 500,
            "total_tokens": 10500,
            "prompt_tokens_details": {"cached_tokens": 8000, "cache_write_tokens": 0},
            "completion_tokens_details": {"reasoning_tokens": 200},
            "cost": 0.00042,
        },
    )
    u1 = extract_usage_from_completion(or_comp)
    assert u1["prompt_tokens"] == 10000
    assert u1["cached_tokens"] == 8000
    assert u1["reasoning_tokens"] == 200
    assert u1["cache_hit_rate"] == 0.8
    assert u1["cost_usd"] == "0.00042"
    assert u1["upstream_provider"] == "Wafer"

    # Anthropic native shape
    anth_comp = SimpleNamespace(
        model="anthropic/claude-sonnet-4",
        usage={
            "prompt_tokens": 2000,
            "completion_tokens": 100,
            "cache_read_input_tokens": 1500,
            "cache_creation_input_tokens": 500,
            "cost": 0.00018,
        },
    )
    u2 = extract_usage_from_completion(anth_comp)
    assert u2["cached_tokens"] == 1500
    assert u2["cache_write_tokens"] == 500
    assert u2["cache_hit_rate"] == 0.75

    agg = _aggregate_llm_telemetry([u1], [u2])
    assert agg["kie_calls"] == 1
    assert agg["decision_calls"] == 1
    assert agg["prompt_tokens"] == 12000
    assert agg["cached_tokens"] == 9500
    assert agg["cache_write_tokens"] == 500
    assert agg["cache_hit_rate"] == round(9500 / 12000, 4)
    assert agg["total_cost_usd"] == "0.000600"
    assert agg["upstream_providers"] == ["Wafer"]
