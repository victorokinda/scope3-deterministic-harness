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
        raw = OpenAI(api_key=api_key, base_url=config.endpoint, timeout=60.0)
        self.client = instructor.from_openai(raw)
        self.config = config

    def extract(self, *, request: dict[str, Any], system_prompt: str) -> dict[str, Any]:
        inference_options: dict[str, Any] = {
            "model": self.config.model_id,
            "temperature": 0,
            "max_retries": 2,
            "strict": False,
            "response_model": ExtractionPayload,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(request, sort_keys=True)},
            ],
        }
        is_gemini_compat = bool(
            self.config.endpoint and "generativelanguage.googleapis.com" in self.config.endpoint
        )
        if self.config.seed is not None and not is_gemini_compat:
            inference_options["seed"] = self.config.seed
        try:
            response = self.client.chat.completions.create(**inference_options)
        except Exception as exc:
            if "seed" in inference_options and "seed" in str(exc).casefold():
                inference_options.pop("seed", None)
                response = self.client.chat.completions.create(**inference_options)
            else:
                raise
        return response.model_dump(mode="json")


def extract(
    document: ParsedDocument,
    profile: ExtractionProfile,
    skill: ClimateSkill,
    model_config: ModelConfig,
    *,
    client: StructuredExtractionClient | None = None,
    repair_instruction: str | None = None,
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
    payload = active_client.extract(
        request={
            "document": request.document,
            "profile": request.profile,
            "skill": request.skill,
            "model": request.model,
            "repair_instruction": request.repair_instruction,
        },
        system_prompt=SYSTEM_PROMPT,
    )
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
    # Quarantine any conversion_properties where the LLM performed unauthorized unit conversion
    # (e.g. raw='1.10' g/cm3 converted to value=1100 kg/m3) into uncertainties rather than
    # silently trusting it or discarding valid grounded lifecycle_values.
    from .grounding import _reconcile_raw_decimal

    clean_props = []
    extra_uncertainties = list(selected.get("uncertainties", []))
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
            "inference_parameters": {"temperature": Decimal("0"), "seed": model_config.seed},
            "generated_at": datetime.now(UTC),
            "attempt_number": 1,
            **selected,
        }
    )
    validate_grounding(document, result, profile)
    return result
