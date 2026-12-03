"""Structured extraction protocol, offline mock, and optional Instructor/OpenAI adapter."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import NAMESPACE_URL, uuid5

from ..ingestion.parsers import ParsedDocument
from ..models.config import ModelConfig
from ..models.enums import DocumentCategory
from ..models.extraction import EPDExtractionResult
from .grounding import validate_grounding
from .parsers import ExtractionPayload, build_extraction_request, select_requested_fields
from .profiles import ExtractionProfile
from .prompts import SYSTEM_PROMPT, prompt_hash
from .skills import KNOWN_EPD_FAMILY_SKILLS, ClimateSkill


class StructuredExtractionClient(Protocol):
    def extract(self, *, request: dict[str, Any], system_prompt: str) -> dict[str, Any]: ...


class MockExtractionClient:
    """Returns explicitly supplied fixture output and performs no network activity."""

    def __init__(self, payload: dict[str, Any] | list[Any]) -> None:
        self.payload = payload
        self.calls = 0

    def extract(self, *, request: dict[str, Any], system_prompt: str) -> dict[str, Any]:
        _ = request, system_prompt
        self.calls += 1
        if isinstance(self.payload, list):
            item = self.payload[min(self.calls - 1, len(self.payload) - 1)]
            if isinstance(item, dict) and item.get("failure"):
                raise RuntimeError("synthetic provider failure")
            if not isinstance(item, dict):
                raise ValueError("synthetic provider responses must be objects")
            response = item.get("response", item)
            if not isinstance(response, dict):
                raise ValueError("synthetic provider response must be an object")
            return response
        return self.payload


def _supports_explicit_cache_control(endpoint: str | None, model_id: str | None) -> bool:
    """Enable multipart cache_control breakpoints on OpenRouter & Anthropic endpoints/models."""
    ep = (endpoint or "").casefold()
    mid = (model_id or "").casefold()
    return (
        "openrouter.ai" in ep
        or "anthropic.com" in ep
        or mid.startswith("anthropic/")
        or "claude" in mid
    )


DEFAULT_EXTRACTION_MAX_TOKENS = 16384


def _is_openrouter_endpoint(endpoint: str | None) -> bool:
    return bool(endpoint and "openrouter.ai" in endpoint.casefold())


def _is_reasoning_model_id(model_id: str | None) -> bool:
    """Identify OpenRouter models that benefit from a default 'low' reasoning-effort cap for KIE.

    Note: DeepSeek V4.1 Flash on Wafer is intentionally excluded from default 'low' capping because
    empirical telemetry showed effort='low' caused premature empty lifecycle_values on Wafer, while
    unbounded reasoning with max_tokens=16384 + self-healing escalation recovers cleanly.
    """
    mid = (model_id or "").casefold()
    return any(tok in mid for tok in ("qwen3", "gpt-5", "thinking", "-r1", "/r1", "qwq"))


def _build_openrouter_extra_body(
    model_id: str | None,
    reasoning_effort: str | None,
    *,
    force_omit_reasoning: bool = False,
) -> dict[str, Any]:
    """Build OpenRouter extra_body with usage telemetry and optional bounded reasoning effort."""
    body: dict[str, Any] = {"usage": {"include": True}}
    if force_omit_reasoning:
        return body
    if reasoning_effort is not None:
        body["reasoning"] = {"effort": reasoning_effort}
    elif _is_reasoning_model_id(model_id):
        body["reasoning"] = {"effort": "low"}
    return body


def extract_usage_from_completion(completion: Any, *, model_id: str | None = None) -> dict[str, Any]:
    """Normalize prompt/completion/cache/cost telemetry across OpenRouter, OpenAI, and Anthropic."""
    usage_obj = getattr(completion, "usage", None)
    if usage_obj is None:
        return {}
    raw: dict[str, Any]
    if hasattr(usage_obj, "model_dump"):
        raw = dict(usage_obj.model_dump())
        extra = getattr(usage_obj, "model_extra", None)
        if isinstance(extra, dict):
            raw.update(extra)
    elif isinstance(usage_obj, dict):
        raw = dict(usage_obj)
    else:
        raw = {}

    prompt_details = raw.get("prompt_tokens_details") or {}
    if not isinstance(prompt_details, dict):
        prompt_details = {}
    comp_details = raw.get("completion_tokens_details") or {}
    if not isinstance(comp_details, dict):
        comp_details = {}

    prompt_tokens = int(raw.get("prompt_tokens") or 0)
    completion_tokens = int(raw.get("completion_tokens") or 0)
    total_tokens = int(raw.get("total_tokens") or (prompt_tokens + completion_tokens))
    cached_tokens = int(
        prompt_details.get("cached_tokens")
        or raw.get("cache_read_input_tokens")
        or 0
    )
    cache_write_tokens = int(
        prompt_details.get("cache_write_tokens")
        or raw.get("cache_creation_input_tokens")
        or 0
    )
    reasoning_tokens = int(comp_details.get("reasoning_tokens") or 0)
    cost_raw = raw.get("cost")
    cost_usd = (
        str(Decimal(str(cost_raw)))
        if cost_raw is not None and str(cost_raw).strip() != ""
        else None
    )
    comp_extra = getattr(completion, "model_extra", None)
    upstream_provider = getattr(completion, "provider", None) or (
        comp_extra.get("provider") if isinstance(comp_extra, dict) else None
    )
    cache_hit_rate = (
        round(cached_tokens / prompt_tokens, 4) if prompt_tokens > 0 else 0.0
    )
    return {
        "model_id": model_id or getattr(completion, "model", None),
        "upstream_provider": str(upstream_provider) if upstream_provider else None,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cached_tokens": cached_tokens,
        "cache_write_tokens": cache_write_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cache_hit_rate": cache_hit_rate,
        "cost_usd": cost_usd,
    }


def _build_cache_friendly_messages(
    system_prompt: str,
    request: dict[str, Any],
    *,
    use_cache_control: bool = False,
) -> list[dict[str, Any]]:
    """Order static skill/profile/model rules before dynamic document for prompt caching.

    - Breakpoint 1 (system): static SYSTEM_PROMPT + model/profile/skill contract enables
      cross-document prefix cache hits across all documents sharing a skill.
    - Breakpoint 2 (user block 1): compact `document` JSON placed strictly before dynamic
      `INSTRUCTION:` lets retry attempts and shared-PDF ledger rows cache-hit the entire
      system + document prefix.
    - When `use_cache_control=True` (OpenRouter / Anthropic), emits multipart text blocks
      with explicit `cache_control: {"type": "ephemeral"}` markers.
    """
    static_contract = {
        "model": request.get("model"),
        "profile": request.get("profile"),
        "skill": request.get("skill"),
    }
    system_content = (
        system_prompt
        + "\n\nEXTRACTION_CONTRACT_JSON:\n"
        + json.dumps(static_contract, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )
    document_json = json.dumps(
        {"document": request.get("document")},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    repair_instruction = request.get("repair_instruction")

    if use_cache_control:
        user_blocks: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": document_json,
                "cache_control": {"type": "ephemeral"},
            }
        ]
        if repair_instruction:
            user_blocks.append({"type": "text", "text": f"INSTRUCTION:\n{repair_instruction}"})
        return [
            {
                "role": "system",
                "content": [
                    {
                        "type": "text",
                        "text": system_content,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
            },
            {"role": "user", "content": user_blocks},
        ]

    user_content = (
        f"{document_json}\n\nINSTRUCTION:\n{repair_instruction}"
        if repair_instruction
        else document_json
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


class InstructorOpenAIClient:
    """Optional remote structured-output adapter; credentials never enter result metadata."""

    def __init__(self, config: ModelConfig) -> None:
        if config.provider not in {"openai", "openai-compatible", "local"}:
            raise ValueError(f"unsupported extraction provider: {config.provider}")
        if config.provider in {"openai", "openai-compatible"} and config.api_key is None:
            raise ValueError("remote OpenAI-compatible extraction requires an API key")
        if config.provider == "local" and not config.endpoint:
            raise ValueError("local OpenAI-compatible extraction requires an endpoint URL")
        try:
            import instructor
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("install the extraction extra to use the OpenAI provider") from exc
        api_key = config.api_key.get_secret_value() if config.api_key else "local-endpoint-no-key"
        raw = OpenAI(api_key=api_key, base_url=config.endpoint, timeout=120.0)
        self.client = instructor.from_openai(raw)
        self.config = config
        self.last_usage: dict[str, Any] | None = None

    def extract(self, *, request: dict[str, Any], system_prompt: str) -> dict[str, Any]:
        use_cc = _supports_explicit_cache_control(self.config.endpoint, self.config.model_id)
        is_openrouter = _is_openrouter_endpoint(self.config.endpoint)
        overrides = request.get("_runtime_overrides")
        if not isinstance(overrides, dict):
            overrides = {}
        eff_max_tokens = int(overrides.get("max_tokens") or DEFAULT_EXTRACTION_MAX_TOKENS)
        eff_reasoning = overrides.get("reasoning_effort", self.config.reasoning_effort)
        force_omit_reasoning = bool(overrides.get("force_omit_reasoning", False))

        inference_options: dict[str, Any] = {
            "model": self.config.model_id,
            "temperature": 0,
            "max_tokens": eff_max_tokens,
            "max_retries": 2,
            "strict": False,
            "response_model": ExtractionPayload,
            "messages": _build_cache_friendly_messages(
                system_prompt, request, use_cache_control=use_cc
            ),
        }
        is_gemini_compat = bool(
            self.config.endpoint and "generativelanguage.googleapis.com" in self.config.endpoint
        )
        if self.config.seed is not None and not is_gemini_compat:
            inference_options["seed"] = self.config.seed
        if is_openrouter:
            inference_options["extra_body"] = _build_openrouter_extra_body(
                self.config.model_id,
                eff_reasoning,
                force_omit_reasoning=force_omit_reasoning,
            )
        elif eff_reasoning is not None and not force_omit_reasoning:
            inference_options["reasoning_effort"] = eff_reasoning

        # Gracefully strip optional parameters (cache_control / reasoning / extra_body / seed) if rejected
        for _ in range(5):
            try:
                response, completion = self.client.chat.completions.create_with_completion(
                    **inference_options
                )
                self.last_usage = extract_usage_from_completion(
                    completion, model_id=self.config.model_id
                )
                dumped: dict[str, Any] = response.model_dump(mode="json")
                return dumped
            except Exception as exc:
                err_lower = str(exc).casefold()
                stripped = False
                if use_cc and (
                    "cache_control" in err_lower
                    or "content" in err_lower
                    or "multipart" in err_lower
                    or "array" in err_lower
                ):
                    use_cc = False
                    inference_options["messages"] = _build_cache_friendly_messages(
                        system_prompt, request, use_cache_control=False
                    )
                    stripped = True
                extra_body = inference_options.get("extra_body")
                if isinstance(extra_body, dict) and "reasoning" in extra_body and (
                    "reasoning" in err_lower
                    or "thinking" in err_lower
                    or "effort" in err_lower
                    or "unrecognized" in err_lower
                    or "unknown parameter" in err_lower
                ):
                    new_extra = {k: v for k, v in extra_body.items() if k != "reasoning"}
                    if new_extra:
                        inference_options["extra_body"] = new_extra
                    else:
                        inference_options.pop("extra_body", None)
                    stripped = True
                elif "extra_body" in inference_options and "usage" in err_lower:
                    inference_options.pop("extra_body", None)
                    stripped = True
                if "reasoning_effort" in inference_options and (
                    "reasoning_effort" in err_lower
                    or "reasoning effort" in err_lower
                    or "thinking" in err_lower
                    or "unrecognized" in err_lower
                    or "unknown parameter" in err_lower
                ):
                    inference_options.pop("reasoning_effort", None)
                    stripped = True
                if "seed" in inference_options and "seed" in err_lower:
                    inference_options.pop("seed", None)
                    stripped = True
                if not stripped:
                    raise
        raise RuntimeError("extraction failed after parameter fallback")


def extract(
    document: ParsedDocument,
    profile: ExtractionProfile,
    skill: ClimateSkill,
    model_config: ModelConfig,
    *,
    client: StructuredExtractionClient | None = None,
    repair_instruction: str | None = None,
    usage_sink: list[dict[str, Any]] | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    force_omit_reasoning: bool = False,
) -> EPDExtractionResult:
    if document.document_sha256 is None:
        raise ValueError("parsed document must have a content hash")
    if skill.skill_id == "it_equipment_pcf":
        expected = DocumentCategory.IT_EQUIPMENT_PCF
    elif skill.skill_id in KNOWN_EPD_FAMILY_SKILLS:
        expected = DocumentCategory.CONSTRUCTION_EPD
    else:
        raise ValueError(f"unsupported climate skill: {skill.skill_id}")
    if (
        expected.value not in skill.supported_categories
        and skill.skill_id not in skill.supported_categories
    ):
        raise ValueError("skill category contract is inconsistent")
    active_client = client or InstructorOpenAIClient(model_config)
    request = build_extraction_request(
        document, profile, skill, model_config, repair_instruction=repair_instruction
    )
    req_payload: dict[str, Any] = {
        "document": request.document,
        "profile": request.profile,
        "skill": request.skill,
        "model": request.model,
        "repair_instruction": request.repair_instruction,
    }
    runtime_overrides: dict[str, Any] = {}
    if max_tokens is not None:
        runtime_overrides["max_tokens"] = max_tokens
    if reasoning_effort is not None:
        runtime_overrides["reasoning_effort"] = reasoning_effort
    if force_omit_reasoning:
        runtime_overrides["force_omit_reasoning"] = True
    if runtime_overrides:
        req_payload["_runtime_overrides"] = runtime_overrides

    payload = active_client.extract(
        request=req_payload,
        system_prompt=SYSTEM_PROMPT,
    )
    if usage_sink is not None:
        client_usage = getattr(active_client, "last_usage", None)
        if isinstance(client_usage, dict) and client_usage:
            usage_sink.append(dict(client_usage))
    selected = select_requested_fields(payload, profile)
    selected.setdefault("validation_status", "needs_review")
    # Backfill deterministic document identity on citations if omitted/truncated by an LLM
    norm_citations = []
    for cit in selected.get("citations", []):
        if isinstance(cit, dict):
            item = dict(cit)
            item.setdefault("document_id", document.document_id)
            item.setdefault("document_sha256", document.document_sha256)
            item.setdefault("source_artifact_id", f"parse-{document.document_sha256[:12]}")
            norm_citations.append(item)
        else:
            norm_citations.append(cit)
    selected["citations"] = norm_citations
    # Quarantine ungrounded auxiliary citations/claims and mismatched conversion_properties into
    # uncertainties rather than letting a single paraphrased non-target citation discard valid
    # grounded GWP claims. Strict validate_grounding() still runs as the final invariant gate.
    from ..models.extraction import LifecycleClaim, SourceCitation
    from .grounding import (
        _NON_NUMERIC_DECLARATIONS,
        _reconcile_raw_decimal,
        citation_excerpt,
        verify_numeric_evidence,
    )

    extra_uncertainties = list(selected.get("uncertainties", []))

    # 1. Quarantine any conversion_properties with unauthorized in-model unit conversions
    clean_props = []
    for prop in selected.get("conversion_properties", []):
        if isinstance(prop, dict) and prop.get("value") is not None and prop.get("value_raw"):
            try:
                reconciled = _reconcile_raw_decimal(
                    str(prop["value_raw"]),
                    Decimal(str(prop["value"])),
                    decimal_separator=profile.decimal_separator,
                    thousands_separator=profile.thousands_separator,
                )
                if reconciled != Decimal(str(prop["value"])):
                    extra_uncertainties.append(
                        {
                            "code": "CONVERSION_PROPERTY_QUARANTINED",
                            "severity": "medium",
                            "message": (
                                f"Quarantined conversion property {prop.get('property_id')}: "
                                f"raw={prop.get('value_raw')!r} did not reconcile with value={prop.get('value')}"
                            ),
                            "affected_field_paths": ["/conversion_properties"],
                            "citation_ids": prop.get("citation_ids", []),
                        }
                    )
                    continue
            except Exception:
                continue
        clean_props.append(prop)
    selected["conversion_properties"] = clean_props

    # 2. Quarantine ungrounded auxiliary citations & claims ONLY when at least one valid grounded
    #    lifecycle claim survives (if zero survive, preserve originals so validate_grounding raises).
    valid_citations_raw: list[Any] = []
    valid_citations_map: dict[str, SourceCitation] = {}
    bad_citation_ids: set[str] = set()
    for cit in selected.get("citations", []):
        if not isinstance(cit, dict):
            valid_citations_raw.append(cit)
            continue
        try:
            cit_obj = SourceCitation.model_validate(cit)
            citation_excerpt(
                document,
                cit_obj.text_excerpt,
                preferred_page=cit_obj.page_number,
                preferred_element_id=cit_obj.element_id,
            )
            valid_citations_raw.append(cit)
            valid_citations_map[cit_obj.citation_id] = cit_obj
        except Exception:
            cid = str(cit.get("citation_id") or "")
            if cid:
                bad_citation_ids.add(cid)

    orig_lifecycle = list(selected.get("lifecycle_values", []))
    clean_lifecycle: list[Any] = []
    quarantined_lc_notes: list[dict[str, Any]] = []
    any_backfilled = False
    for lc in orig_lifecycle:
        if not isinstance(lc, dict):
            clean_lifecycle.append(lc)
            continue
        # Deterministic numeric backfill: if LLM captured a valid numeric value_raw (e.g. EU
        # comma "1,40E+00" or "-5.50E+02") but left value=None, parse deterministically before
        # running strict verify_numeric_evidence() + validate_grounding().
        raw_val_str = str(lc.get("value_raw") or "").strip()
        if (
            lc.get("value") is None
            and raw_val_str
            and raw_val_str.upper() not in _NON_NUMERIC_DECLARATIONS
        ):
            try:
                import re as _re

                cleaned_raw = (
                    raw_val_str.replace("\u2212", "-")
                    .replace("\u2010", "-")
                    .replace("\u2011", "-")
                    .replace("\u2012", "-")
                    .replace("\u2013", "-")
                    .replace("\u2014", "-")
                )
                if _re.fullmatch(r"[+-]?\d+,\d+[eE][+-]?\d+", cleaned_raw) or _re.fullmatch(
                    r"[+-]?\d+,\d{1,2}", cleaned_raw
                ):
                    b_dec, b_thou = ",", None
                elif "," in cleaned_raw and "." in cleaned_raw:
                    if cleaned_raw.rfind(",") > cleaned_raw.rfind("."):
                        b_dec, b_thou = ",", "."
                    else:
                        b_dec, b_thou = ".", ","
                else:
                    b_dec, b_thou = None, None
                backfilled = _reconcile_raw_decimal(
                    cleaned_raw,
                    None,
                    decimal_separator=b_dec,
                    thousands_separator=b_thou,
                )
                if backfilled.is_finite():
                    lc = {**lc, "value": str(backfilled)}
                    any_backfilled = True
            except Exception:
                pass
        try:
            lc_obj = LifecycleClaim.model_validate(lc)
            verify_numeric_evidence(
                lc_obj,
                valid_citations_map,
                decimal_separator=profile.decimal_separator,
                thousands_separator=profile.thousands_separator,
            )
            clean_lifecycle.append(lc)
        except Exception as exc:
            quarantined_lc_notes.append(
                {
                    "code": "LIFECYCLE_CLAIM_QUARANTINED",
                    "severity": "medium",
                    "message": (
                        f"Quarantined ungrounded lifecycle claim {lc.get('value_id')} "
                        f"({lc.get('indicator_raw')}/{lc.get('module_raw')}): {exc}"
                    ),
                    "affected_field_paths": ["/lifecycle_values"],
                    "citation_ids": [
                        cid for cid in lc.get("citation_ids", []) if cid in valid_citations_map
                    ],
                }
            )

    def _has_unresolved(items: list[Any]) -> bool:
        for item in items:
            if isinstance(item, dict):
                for cid in item.get("citation_ids") or []:
                    if cid not in valid_citations_map:
                        return True
        return False

    has_unresolved_refs = any(
        _has_unresolved(list(selected.get(field, [])))
        for field in (
            "lifecycle_values",
            "conversion_properties",
            "declared_units",
            "product_variants",
            "uncertainties",
        )
    )

    if (clean_lifecycle or not orig_lifecycle) and (
        bad_citation_ids or quarantined_lc_notes or has_unresolved_refs
    ):
        selected["citations"] = valid_citations_raw

        def _filter_cited_items(items: list[Any]) -> list[Any]:
            kept: list[Any] = []
            for item in items:
                if not isinstance(item, dict):
                    kept.append(item)
                    continue
                cids = item.get("citation_ids")
                if cids is None:
                    kept.append(item)
                    continue
                valid_cids = [cid for cid in cids if cid in valid_citations_map]
                if valid_cids:
                    patched = dict(item)
                    patched["citation_ids"] = valid_cids
                    kept.append(patched)
            return kept

        selected["lifecycle_values"] = _filter_cited_items(clean_lifecycle)
        selected["conversion_properties"] = _filter_cited_items(
            list(selected.get("conversion_properties", []))
        )
        selected["product_variants"] = _filter_cited_items(
            list(selected.get("product_variants", []))
        )
        selected["declared_units"] = _filter_cited_items(list(selected.get("declared_units", [])))
        # Also sanitize any LLM-emitted uncertainties referencing quarantined citations
        sanitized_unc: list[Any] = []
        for unc in extra_uncertainties:
            if isinstance(unc, dict) and unc.get("citation_ids"):
                patched = dict(unc)
                patched["citation_ids"] = [
                    cid for cid in unc["citation_ids"] if cid in valid_citations_map
                ]
                sanitized_unc.append(patched)
            else:
                sanitized_unc.append(unc)
        extra_uncertainties = sanitized_unc
        for cid in sorted(bad_citation_ids):
            extra_uncertainties.append(
                {
                    "code": "CITATION_QUARANTINED",
                    "severity": "low",
                    "message": f"Quarantined ungrounded auxiliary citation {cid}",
                    "affected_field_paths": ["/citations"],
                    "citation_ids": [],
                }
            )
        extra_uncertainties.extend(quarantined_lc_notes)
    elif any_backfilled and clean_lifecycle:
        selected["lifecycle_values"] = clean_lifecycle

    selected["uncertainties"] = extra_uncertainties

    result = EPDExtractionResult.model_validate(
        {
            "extraction_id": str(
                uuid5(
                    NAMESPACE_URL,
                    f"{document.document_sha256}:{profile.content_hash()}:{skill.sha256}:{model_config.model_id}",
                )
            ),
            "document_id": document.document_id,
            "document_sha256": document.document_sha256,
            "category": expected,
            "decision_purpose": profile.purpose,
            "extraction_profile_id": profile.profile_id,
            "extraction_profile_version": profile.version,
            "extraction_profile_sha256": profile.content_hash(),
            "skill_id": skill.skill_id,
            "skill_version": skill.version,
            "skill_sha256": skill.sha256,
            "schema_version": "1.0.0",
            "model_provider": model_config.provider,
            "model_id": model_config.model_id,
            "model_version_or_digest": model_config.model_version,
            "prompt_sha256": prompt_hash(),
            "inference_parameters": {
                "temperature": Decimal("0"),
                "seed": model_config.seed,
                "reasoning_effort": model_config.reasoning_effort,
            },
            "generated_at": datetime.now(UTC),
            "attempt_number": 1,
            **selected,
        }
    )
    validate_grounding(document, result, profile)
    return result
