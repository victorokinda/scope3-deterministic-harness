"""Explicit-action local project evaluation across configured model tiers."""

from __future__ import annotations

import ipaddress
import json
import os
import platform
import time
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from ..extraction.client import MockExtractionClient, extract
from ..extraction.profiles import ExtractionProfile
from ..extraction.prompts import prompt_hash
from ..extraction.skills import select_skill
from ..ingestion.parsers import (
    LayoutBlock,
    LayoutTable,
    ParsedDocument,
    ParsedPage,
    TableCell,
)
from ..models.config import ModelConfig
from ..models.enums import DocumentCategory
from ..models.extraction import EPDExtractionResult
from ..pipeline.runner import RunInput, run_case
from ..ui.workspace import REPOSITORY_ROOT, _atomic_json, append_event, load_project, save_project
from .cache import RunCache
from .configs import AblationConfig, get_config
from .metrics import field_metrics
from .reporting import generate_comparison, generate_run_reports

ANNOTATION_FIELDS = (
    "identity",
    "product_variants",
    "declared_units",
    "conversion_properties",
    "lifecycle_values",
    "citations",
    "scenario",
)


def _pkg_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not-installed"


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _document_from_saved(root: Path, record: dict[str, Any]) -> ParsedDocument:
    artifact_path = root / str(record["parse_artifact"])
    payload = json.loads(artifact_path.read_text(encoding="utf-8"))
    if "pages" not in payload:
        capture = payload.get("capture", {})
        cells = capture.get("cells", [])
        spans = capture.get("text_spans", [])
        if cells:
            blocks = tuple(
                LayoutBlock(
                    f"{cell.get('sheet', 'sheet')}!{cell.get('coordinate', 'cell')}",
                    "spreadsheet_cell",
                    " ".join(
                        str(cell.get(key) or "")
                        for key in ("formula", "displayed_value")
                        if cell.get(key)
                    ),
                    1,
                )
                for cell in cells
                if cell.get("formula") or cell.get("displayed_value")
            )
        elif spans:
            blocks = tuple(
                LayoutBlock(
                    f"html-{span.get('line_number', 0)}-{span.get('column_offset', 0)}",
                    "text",
                    str(span.get("text", "")),
                    1,
                )
                for span in spans
            )
        else:
            text = str(capture.get("text", ""))
            blocks = (LayoutBlock("capture-1", "text", text, 1),)
        return ParsedDocument(
            record["document_id"],
            record["sha256"],
            record["parser_name"],
            record["parser_version"],
            {},
            (ParsedPage(1, "0", "0", 0, blocks),),
        )
    pages = []
    for page in payload["pages"]:
        blocks = tuple(
            LayoutBlock(
                block["block_id"],
                block["kind"],
                block["text"],
                int(block["page_number"]),
                tuple(block["bbox"]) if block.get("bbox") else None,
                block.get("confidence"),
                tuple(block["original_bbox"]) if block.get("original_bbox") else None,
                block.get("original_frame", "pymupdf_unrotated_pdf_points"),
            )
            for block in page.get("blocks", [])
        )
        tables = []
        for table in page.get("tables", []):
            cells = tuple(
                TableCell(
                    cell["cell_id"],
                    cell["text"],
                    int(cell["row_index"]),
                    int(cell["column_index"]),
                    int(cell.get("row_span", 1)),
                    int(cell.get("column_span", 1)),
                    tuple(cell["bbox"]) if cell.get("bbox") else None,
                    cell.get("confidence"),
                    tuple(cell["original_bbox"]) if cell.get("original_bbox") else None,
                    cell.get("original_frame", "pymupdf_unrotated_pdf_points"),
                )
                for cell in table.get("cells", [])
            )
            tables.append(
                LayoutTable(
                    table["table_id"],
                    int(table["page_number"]),
                    cells,
                    tuple(tuple(row) for row in table.get("header_rows", [])),
                    tuple(table["bbox"]) if table.get("bbox") else None,
                    table.get("confidence"),
                    tuple(table["original_bbox"]) if table.get("original_bbox") else None,
                    table.get("original_frame", "pymupdf_unrotated_pdf_points"),
                )
            )
        pages.append(
            ParsedPage(
                int(page["page_number"]),
                page["width"],
                page["height"],
                int(page["rotation"]),
                blocks,
                tuple(tables),
                page.get("coordinate_space", "pdf_points_unrotated_top_left"),
                page.get("original_frame", "pymupdf_unrotated_pdf_points"),
                tuple(page["rotation_transform"]) if page.get("rotation_transform") else None,
            )
        )
    return ParsedDocument(
        record["document_id"],
        record["sha256"],
        record["parser_name"],
        record["parser_version"],
        payload.get("configuration", {}),
        tuple(pages),
        payload.get("metadata", {}),
        tuple(payload.get("warnings", [])),
    )


def _annotation_labels(root: Path, case_id: str) -> dict[str, Any] | None:
    case_key = sha256(case_id.encode()).hexdigest()[:24]
    records = list((root / "annotations" / "records" / case_key).glob("*.json"))
    if not records:
        return None
    records.sort(
        key=lambda path: max(
            item["pass_number"] for item in json.loads(path.read_text(encoding="utf-8"))["passes"]
        )
    )
    record = json.loads(records[-1].read_text(encoding="utf-8"))
    labels_path = (
        root / "annotations" / "labels" / f"{case_key}-{record['annotation_version']}.json"
    )
    payload = json.loads(labels_path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else None


def _prediction_projection(prediction: dict[str, Any]) -> dict[str, Any]:
    return {
        "identity": {
            key: prediction.get(key) for key in ("report_title", "report_id", "manufacturer")
        },
        "product_variants": prediction.get("product_variants", []),
        "declared_units": prediction.get("declared_units", []),
        "conversion_properties": prediction.get("conversion_properties", []),
        "lifecycle_values": prediction.get("lifecycle_values", []),
        "citations": prediction.get("citations", []),
        "scenario": {
            key: value
            for key, value in prediction.get("reported_metadata", {}).items()
            if "scenario" in key.casefold()
        },
    }


def _score(
    predictions: list[dict[str, Any]],
    labels: list[dict[str, Any] | None],
    evidence: str,
    *,
    latency_seconds: Decimal,
    run_id: str,
) -> dict[str, Any]:
    by_field: dict[str, Any] = {}
    case_scores: list[dict[str, Any]] = []
    for prediction, gold in zip(predictions, labels, strict=True):
        if gold is None:
            continue
        for field in ANNOTATION_FIELDS:
            if field in gold:
                case_scores.append(
                    {
                        "case_id": prediction["case_id"],
                        "field": field,
                        "exact_match": int(
                            gold[field] == prediction["prediction_projection"][field]
                        ),
                        "source_format": prediction.get("source_format", "unknown"),
                        "complexity_class": prediction.get("complexity_class", "unclassified"),
                        "complexity_taxonomy_version": prediction.get(
                            "complexity_taxonomy_version"
                        ),
                        "sample_count": 1,
                        "evidence_class": evidence,
                    }
                )
    for field in ANNOTATION_FIELDS:
        pairs = [
            (gold[field], prediction["prediction_projection"][field])
            for prediction, gold in zip(predictions, labels, strict=True)
            if gold is not None and field in gold
        ]
        if not pairs:
            by_field[field] = {
                "status": "not_run",
                "value": None,
                "numerator": None,
                "denominator": 0,
                "sample_count": 0,
                "evidence_class": evidence,
            }
            continue
        metrics = field_metrics([pair[0] for pair in pairs], [pair[1] for pair in pairs])
        exact_match = Decimal(metrics.true_positive) / Decimal(len(pairs))
        by_field[field] = {
            "status": "observed",
            "value": str(exact_match),
            "exact_match": str(exact_match),
            "precision": str(metrics.precision) if metrics.precision is not None else None,
            "recall": str(metrics.recall) if metrics.recall is not None else None,
            "f1": str(metrics.f1) if metrics.f1 is not None else None,
            "precision_numerator": metrics.true_positive
            if metrics.true_positive + metrics.false_positive
            else None,
            "precision_denominator": metrics.true_positive + metrics.false_positive,
            "recall_numerator": metrics.true_positive
            if metrics.true_positive + metrics.false_negative
            else None,
            "recall_denominator": metrics.true_positive + metrics.false_negative,
            "numerator": metrics.true_positive,
            "denominator": len(pairs),
            "sample_count": len(pairs),
            "evidence_class": evidence,
            "confidence_interval_95": "NA — no cluster bootstrap implemented",
        }
    scored = sum(item["sample_count"] for item in by_field.values())
    exact = sum(int(item.get("numerator") or 0) for item in by_field.values())
    referred = sum(item.get("triage_state") != "AUTO_PASSED" for item in predictions)
    referral_denominator = len(predictions)
    critical_pairs = [
        (bool(gold.get("requires_review")), item.get("triage_state") == "AUTO_PASSED")
        for item, gold in zip(predictions, labels, strict=True)
        if gold is not None and isinstance(gold.get("requires_review"), bool)
    ]
    critical_denominator = sum(expected for expected, _ in critical_pairs)
    false_auto = sum(expected and auto_pass for expected, auto_pass in critical_pairs)
    by_document_class_indices: dict[str, list[int]] = {}
    by_document_type_indices: dict[str, list[int]] = {}
    by_complexity_indices: dict[str, list[int]] = {}
    by_format_indices: dict[str, list[int]] = {}
    lineage_required = (
        "source_id",
        "source_sha256",
        "tier_id",
        "model_provider",
        "model_id",
        "model_version_or_digest",
        "skill_sha256",
        "prompt_sha256",
        "schema_version",
        "triage_state",
        "triage_reason",
    )
    lineage_present = 0
    lineage_missing_by_item = {key: 0 for key in lineage_required}
    for index, item in enumerate(predictions):
        category = str(item.get("document_class", "unknown"))
        by_document_class_indices.setdefault(category, []).append(index)
        file_type = Path(str(item.get("source_filename", "unknown"))).suffix or "unknown"
        by_document_type_indices.setdefault(file_type, []).append(index)
        complexity = str(item.get("complexity_class") or "unclassified")
        by_complexity_indices.setdefault(complexity, []).append(index)
        source_format = str(item.get("source_format") or file_type.lstrip(".") or "unknown")
        by_format_indices.setdefault(source_format, []).append(index)
        extraction = item.get("prediction", {})
        extraction = extraction if isinstance(extraction, dict) else {}
        lineage_values = {
            "source_id": item.get("source_id"),
            "source_sha256": item.get("source_sha256"),
            "tier_id": item.get("tier_id"),
            "model_provider": extraction.get("model_provider"),
            "model_id": extraction.get("model_id"),
            "model_version_or_digest": extraction.get("model_version_or_digest"),
            "skill_sha256": extraction.get("skill_sha256"),
            "prompt_sha256": extraction.get("prompt_sha256"),
            "schema_version": extraction.get("schema_version"),
            "triage_state": item.get("triage_state"),
            "triage_reason": item.get("triage_reason"),
        }
        for key, value in lineage_values.items():
            if value is None or value == "":
                lineage_missing_by_item[key] += 1
            else:
                lineage_present += 1
    lineage_denominator = len(lineage_required) * len(predictions)

    def grouped_quality(indices: list[int]) -> dict[str, Any]:
        fields: dict[str, Any] = {}
        for field in ANNOTATION_FIELDS:
            pairs = []
            for index in indices:
                gold = labels[index]
                if gold is not None and field in gold:
                    pairs.append((gold[field], predictions[index]["prediction_projection"][field]))
            exact_count = sum(expected == observed for expected, observed in pairs)
            scores = field_metrics(
                [expected for expected, _ in pairs], [observed for _, observed in pairs]
            )
            fields[field] = {
                "status": "observed" if pairs else "not_run",
                "value": str(Decimal(exact_count) / Decimal(len(pairs))) if pairs else None,
                "numerator": exact_count if pairs else None,
                "denominator": len(pairs),
                "sample_count": len(pairs),
                "precision": str(scores.precision) if scores.precision is not None else None,
                "recall": str(scores.recall) if scores.recall is not None else None,
                "f1": str(scores.f1) if scores.f1 is not None else None,
                "precision_numerator": scores.true_positive
                if scores.true_positive + scores.false_positive
                else None,
                "precision_denominator": scores.true_positive + scores.false_positive,
                "recall_numerator": scores.true_positive
                if scores.true_positive + scores.false_negative
                else None,
                "recall_denominator": scores.true_positive + scores.false_negative,
                "evidence_class": evidence,
                "confidence_interval_95": "NA — no cluster bootstrap implemented",
            }
        denominator = sum(item["denominator"] for item in fields.values())
        numerator = sum(item["numerator"] or 0 for item in fields.values())
        return {
            "sample_count": len(indices),
            "by_field": fields,
            "overall_exact_fields": {
                "status": "observed" if denominator else "not_run",
                "value": str(Decimal(numerator) / Decimal(denominator)) if denominator else None,
                "numerator": numerator if denominator else None,
                "denominator": denominator,
                "sample_count": denominator,
                "evidence_class": evidence,
            },
        }

    by_document_class = {
        key: grouped_quality(indices) for key, indices in by_document_class_indices.items()
    }
    by_document_type = {
        key: grouped_quality(indices) for key, indices in by_document_type_indices.items()
    }
    auxiliary = [
        {
            "name": "citation_fidelity",
            "status": "not_run",
            "value": None,
            "numerator": None,
            "denominator": 0,
            "sample_count": len(predictions),
            "evidence_class": evidence,
        },
        {
            "name": "numeric_fidelity",
            "status": "not_run",
            "value": None,
            "numerator": None,
            "denominator": 0,
            "sample_count": len(predictions),
            "evidence_class": evidence,
        },
        {
            "name": "critical_false_auto_pass",
            "status": "observed" if critical_denominator else "not_run",
            "value": str(Decimal(false_auto) / Decimal(critical_denominator))
            if critical_denominator
            else None,
            "numerator": false_auto if critical_denominator else None,
            "denominator": critical_denominator,
            "sample_count": len(critical_pairs),
            "evidence_class": evidence,
        },
        {
            "name": "referral_rate",
            "status": "observed" if referral_denominator else "not_run",
            "value": str(Decimal(referred) / Decimal(referral_denominator))
            if referral_denominator
            else None,
            "numerator": referred,
            "denominator": referral_denominator,
            "sample_count": referral_denominator,
            "evidence_class": evidence,
        },
        {
            "name": "latency_seconds",
            "status": "observed",
            "value": str(latency_seconds),
            "numerator": None,
            "denominator": None,
            "sample_count": len(predictions),
            "evidence_class": evidence,
        },
    ]
    return {
        "case_scores": case_scores,
        "metrics": [{"name": field, **stats} for field, stats in by_field.items()]
        + auxiliary
        + [
            {
                "name": "calculation_replay",
                "status": "not_run",
                "value": None,
                "numerator": None,
                "denominator": 0,
                "sample_count": 0,
                "evidence_class": evidence,
            },
            {
                "name": "active_labor_seconds",
                "status": "not_run",
                "value": None,
                "numerator": None,
                "denominator": None,
                "sample_count": 0,
                "evidence_class": evidence,
            },
            {
                "name": "model_cost",
                "status": "observed"
                if predictions and all(item.get("model_cost") is not None for item in predictions)
                else "na",
                "value": str(
                    sum((Decimal(str(item["model_cost"])) for item in predictions), Decimal(0))
                )
                if predictions and all(item.get("model_cost") is not None for item in predictions)
                else None,
                "numerator": None,
                "denominator": None,
                "sample_count": len(predictions),
                "evidence_class": evidence,
            },
            {
                "name": "lineage_completeness",
                "status": "observed" if lineage_denominator else "not_run",
                "value": str(Decimal(lineage_present) / Decimal(lineage_denominator))
                if lineage_denominator
                else None,
                "numerator": lineage_present if lineage_denominator else None,
                "denominator": lineage_denominator,
                "sample_count": len(predictions),
                "evidence_class": evidence,
                "missing_by_item": lineage_missing_by_item,
            },
        ],
        "breakdowns": {
            "by_field": by_field,
            "by_document_class": by_document_class,
            "by_document_type": by_document_type,
            "by_format": {
                key: grouped_quality(indices) for key, indices in by_format_indices.items()
            },
            "by_complexity": {
                key: grouped_quality(indices) for key, indices in by_complexity_indices.items()
            },
            "by_run": {run_id: grouped_quality(list(range(len(predictions))))},
        },
        "overall_exact_fields": {
            "numerator": exact,
            "denominator": scored,
            "sample_count": scored,
            "value": str(Decimal(exact) / Decimal(scored)) if scored else None,
            "status": "observed" if scored else "not_run",
            "evidence_class": evidence,
        },
    }


def _configured_model(profile: dict[str, Any]) -> ModelConfig:
    provider = str(profile["provider"])
    key_name = profile.get("api_key_env")
    api_key = os.environ.get(str(key_name)) if key_name else None
    if provider in {"openai", "openai-compatible"} and not api_key:
        raise ValueError(f"credential environment variable {key_name!r} is missing")
    if provider in {"local"} and not profile.get("endpoint"):
        raise ValueError("local provider endpoint is missing")
    from pydantic import SecretStr

    return ModelConfig(
        provider=provider,
        model_id=str(profile["model_id"]),
        model_version=str(profile["model_version"]),
        temperature=Decimal("0"),
        seed=profile.get("controls_configured", {}).get("seed"),
        api_key=SecretStr(api_key) if api_key else None,
        endpoint=profile.get("endpoint"),
    )


def _mock_fixture_case(
    root: Path, profile: dict[str, Any], case_id: str, tier: str
) -> tuple[Any, Any, str | None]:
    fixture_ref = profile.get("mock_fixture")
    if not fixture_ref:
        return {}, {}, None
    fixture_path = (root / str(fixture_ref)).resolve()
    if root.resolve() not in fixture_path.parents or not fixture_path.is_file():
        raise ValueError("mock fixture must be a project-local file")
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    case_value = fixture.get("cases", {}).get(case_id, {})
    if "tiers" in case_value:
        case_value = case_value["tiers"].get(tier, {})
    if not isinstance(case_value, dict):
        raise ValueError("mock fixture case entry must be an object")
    response = case_value.get("responses", case_value.get("response", {}))
    usage = case_value.get("usage_by_attempt", case_value.get("usage", {}))
    error = case_value.get("failure")
    if not isinstance(response, (dict, list)) or not isinstance(usage, (dict, list)):
        raise ValueError("mock fixture responses and usage must be objects or attempt lists")
    return response, usage, str(error) if error else None


def _attributed_cost(profile: dict[str, Any], usage: dict[str, Any]) -> str | None:
    schedule = profile.get("cost_schedule")
    if not isinstance(schedule, dict):
        return None
    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    input_rate = schedule.get("input_per_million")
    output_rate = schedule.get("output_per_million")
    if any(value is None for value in (input_tokens, output_tokens, input_rate, output_rate)):
        return None
    if not schedule.get("effective_date") or not schedule.get("source_sha256"):
        return None
    total = (
        Decimal(str(input_tokens)) * Decimal(str(input_rate))
        + Decimal(str(output_tokens)) * Decimal(str(output_rate))
    ) / Decimal(1_000_000)
    return str(total)


def _load_validated_handover(
    root: Path, project: dict[str, Any], case_id: str, source_sha256: str
) -> tuple[Any | None, dict[str, str] | None, dict[str, bool]]:
    record = project.get("validated_handovers", {}).get(case_id)
    if not isinstance(record, dict) or record.get("status") != "validated":
        return None, None, {}
    if record.get("source_sha256") != source_sha256:
        raise ValueError("validated handover source hash does not match the evaluation case")
    reference = record.get("path")
    expected = record.get("sha256")
    if not reference or not expected:
        raise ValueError("validated handover requires a path and content hash")
    path = root / str(reference)
    if not path.is_file() or _file_sha256(path) != expected:
        raise ValueError("validated handover artifact is missing or its hash does not verify")
    from ..models.calculation import ValidatedCalculationInput

    handover = ValidatedCalculationInput.model_validate_json(path.read_text(encoding="utf-8"))
    if handover.project_id != project["project_id"]:
        raise ValueError("validated handover belongs to another project")
    facts = record.get("validation_facts", {})
    if not isinstance(facts, dict) or any(not isinstance(value, bool) for value in facts.values()):
        raise ValueError("validated handover requires explicit boolean validation facts")
    return handover, {"reference": str(reference), "sha256": str(expected)}, facts


def _extract_attempt(
    number: int,
    repair_instruction: str | None,
    *,
    cache: RunCache,
    project_root: Path,
    identities: dict[str, str],
    references: list[dict[str, str]],
    mock_usages: Any,
    usage_total: dict[str, int],
    provider: str,
    mock_client: MockExtractionClient | None,
    model_config: ModelConfig | None,
    parsed: ParsedDocument,
    extraction_profile: ExtractionProfile,
    skill: Any,
    profile: dict[str, Any],
    expected_source_sha256: str,
) -> Any:
    from ..verification.judge import judge_extraction
    from ..verification.retry import RetryAttempt
    from ..verification.validators import ValidationContext

    attempt_identities = {**identities, "attempt": str(number)}
    inference_key = cache.key("inference", attempt_identities)
    cached = cache.get("inference", inference_key)
    usage_item: dict[str, Any] = {}
    if isinstance(mock_usages, list) and number <= len(mock_usages):
        candidate = mock_usages[number - 1]
        usage_item = candidate if isinstance(candidate, dict) else {}
    elif isinstance(mock_usages, dict):
        usage_item = mock_usages
    for token_name in usage_total:
        usage_total[token_name] += int(usage_item.get(token_name, 0) or 0)
    if cached is not None:
        result = EPDExtractionResult.model_validate(cached["extraction"])
    elif provider == "mock":
        if mock_client is None:
            raise ValueError("mock profile has no deterministic fake provider")
        result = extract(
            parsed,
            extraction_profile,
            skill,
            ModelConfig(
                provider="mock",
                model_id=str(profile["model_id"]),
                model_version=str(profile["model_version"]),
            ),
            client=mock_client,
            repair_instruction=repair_instruction,
        )
    else:
        if model_config is None:
            raise ValueError("explicit model configuration is unavailable")
        result = extract(
            parsed,
            extraction_profile,
            skill,
            model_config,
            repair_instruction=repair_instruction,
        )
    cache_path = cache.put(
        "inference",
        inference_key,
        {"extraction": result.model_dump(mode="json"), "usage": usage_item},
    )
    references.append({"stage": "inference", "path": str(cache_path.relative_to(project_root))})
    judged = judge_extraction(
        result.model_dump(mode="json"),
        context=ValidationContext(
            required_fields=("manufacturer", "citations"),
            expected_document_sha256=expected_source_sha256,
        ),
    )
    judge_path = cache.put(
        "judge", cache.key("judge", attempt_identities), judged.model_dump(mode="json")
    )
    references.append({"stage": "judge", "path": str(judge_path.relative_to(project_root))})
    ambiguity = ",".join(judged.abstention_codes) if judged.abstention_codes else None
    repairs = [item.repair_instruction for item in judged.criteria if item.repair_instruction]
    repair = (
        "; ".join(repairs)
        if repairs
        else (
            "Correct deterministic validation failures and preserve source citations."
            if judged.retryable
            else None
        )
    )
    return RetryAttempt(
        number=number,
        repairable_issue=repair if judged.retryable else None,
        ambiguity=ambiguity,
        output=result,
    )


def _endpoint_is_loopback(endpoint: str | None) -> bool:
    if not endpoint:
        return False
    hostname = (urlsplit(endpoint).hostname or "").casefold()
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def execute_project_evaluation(
    root: Path,
    *,
    mode: str,
    split: str,
    selected_tiers: list[str],
    skills: list[str],
    ablation: str | None = None,
    final_intent: bool = False,
    retry_of: str | None = None,
    case_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Run selected pinned profiles on saved project sources; call only from explicit launch."""
    project = load_project(root)
    from ..models.evaluation import AnalysisPlan
    from .project import (
        code_identity_hash,
        freeze_corpus_manifest,
        load_project_corpus,
        parser_identity_hash,
    )

    run_ids: list[str] = []
    run_dirs: list[Path] = []
    failures: list[str] = []
    old_corpus_hash = project.get("active_corpus_manifest_sha256")
    try:
        corpus_path, _corpus_manifest = freeze_corpus_manifest(root, project)
        project["corpus_manifest_path"] = str(corpus_path.relative_to(root))
        corpus_hash = _file_sha256(corpus_path)
        corpus_data_version = _corpus_manifest.data_version
        if old_corpus_hash != corpus_hash:
            save_project(
                root,
                project,
                event_type="corpus_manifest_frozen",
                summary={"corpus_manifest_sha256": corpus_hash},
            )
    except (OSError, ValueError, KeyError) as exc:
        failures.append(f"corpus snapshot failed: {exc}")
        corpus_hash = ""
        corpus_data_version = ""
    frozen_plan: AnalysisPlan | None = None
    try:
        load_project_corpus(
            root,
            project,
            split,
            inspect_labels=split != "held_out_test",
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        failures.append(str(exc))
    if split not in {"synthetic", "development", "validation", "held_out_test"}:
        failures.append("unsupported split")
    if split != "synthetic" and not project.get("split_frozen"):
        failures.append("family split is not frozen")
    if split == "held_out_test" and not final_intent:
        failures.append("held-out scoring requires explicit final intent")
    consumption_key = ""
    split_hash = str(project.get("split_manifest_sha256", ""))
    frozen_plan_hash = project.get("analysis_plan_sha256")
    if split == "held_out_test":
        plan_path = project.get("analysis_plan_path")
        if not project.get("analysis_plan_frozen") or not frozen_plan_hash or not plan_path:
            failures.append("held-out scoring requires a frozen project analysis plan")
        else:
            try:
                plan_file = root / str(plan_path)
                plan_bytes = plan_file.read_bytes()
                if sha256(plan_bytes).hexdigest() != frozen_plan_hash:
                    raise ValueError("frozen plan artifact hash does not verify")
                frozen_plan = AnalysisPlan.model_validate_json(plan_bytes)
                expected_mode = "primary" if mode.startswith("Primary") else "ablation"
                if str(frozen_plan.split) != split or frozen_plan.mode != expected_mode:
                    raise ValueError("held-out plan split or analysis mode does not match run")
                if frozen_plan.corpus_manifest_sha256 != corpus_hash:
                    raise ValueError("held-out plan corpus version does not match current corpus")
                if frozen_plan.split_manifest_sha256 != split_hash:
                    raise ValueError("held-out plan split version does not match current split")
                if set(frozen_plan.tiers) != set(selected_tiers):
                    raise ValueError("held-out plan tier matrix does not match selected tiers")
                if set(frozen_plan.skill_sha256) != set(skills):
                    raise ValueError("held-out plan skill selection does not match selected skills")
                for tier_id in selected_tiers:
                    profile = project.get("tiers", {}).get(tier_id, {})
                    heldout_profile_hash = sha256(
                        json.dumps(profile, sort_keys=True, separators=(",", ":")).encode()
                    ).hexdigest()
                    if frozen_plan.tiers[tier_id].get("profile_sha256") != heldout_profile_hash:
                        raise ValueError(f"held-out model profile changed for tier {tier_id}")
                from ..models.enums import DocumentCategory as SkillCategory

                for skill_id, expected_hash in frozen_plan.skill_sha256.items():
                    skill_category = (
                        SkillCategory.CONSTRUCTION_EPD
                        if skill_id == "construction_epd"
                        else SkillCategory.IT_EQUIPMENT_PCF
                    )
                    if select_skill(skill_category).sha256 != expected_hash:
                        raise ValueError(f"held-out skill content changed: {skill_id}")
                from ..extraction.prompts import prompt_hash as current_prompt_hash

                repository_root = REPOSITORY_ROOT
                code_digest = code_identity_hash(repository_root)
                parser_digest = parser_identity_hash(root, project, set(frozen_plan.case_ids))
                rubric_digest = _file_sha256(repository_root / "src/verification/rubric.py")
                calculator_digest = _file_sha256(repository_root / "src/calculator/engine.py")
                schema_digest = _file_sha256(
                    repository_root / "specs/contracts/evaluation-schema-digests-1.5.0.txt"
                )
                if frozen_plan.prompt_sha256 != current_prompt_hash():
                    raise ValueError("held-out prompt identity changed")
                if frozen_plan.parser_sha256 != parser_digest:
                    raise ValueError("held-out parser configuration changed")
                if frozen_plan.rubric_sha256 != rubric_digest:
                    raise ValueError("held-out rubric identity changed")
                if frozen_plan.calculator_sha256 != calculator_digest:
                    raise ValueError("held-out calculator identity changed")
                if frozen_plan.schema_sha256 != schema_digest:
                    raise ValueError("held-out schema bundle identity changed")
                if frozen_plan.code_sha256 != code_digest:
                    raise ValueError("held-out code identity changed")
            except (OSError, ValueError) as exc:
                failures.append(f"held-out plan validation failed: {exc}")
        consumption_key = sha256(
            f"{corpus_hash}:{split_hash}:{frozen_plan_hash}".encode()
        ).hexdigest()
        if consumption_key in project.get("held_out_consumptions", {}):
            failures.append("held-out split, corpus, and plan were already consumed")
    retry_attempt = 0
    retry_parent: dict[str, Any] | None = None
    ablation_definition: AblationConfig | None = None
    if mode == "A–D architecture ablation":
        try:
            if ablation is None:
                raise ValueError("an A–D configuration is required")
            ablation_definition = get_config(ablation)
            if ablation_definition.research_only:
                failures.append(
                    "Config A's unconstrained research adapter is not implemented; run blocked"
                )
        except ValueError as exc:
            failures.append(str(exc))
    if retry_of:
        if split == "held_out_test":
            failures.append("held-out attempts cannot be retried")
        if not (mode.startswith("Primary") or ablation in {"C", "D"}):
            failures.append("manual retry is available only for primary/C/D runs")
        try:
            retry_parent = json.loads(
                (root / "runs" / retry_of / "run_manifest.json").read_text(encoding="utf-8")
            )
            retry_attempt = int(retry_parent.get("retry_attempt", 0)) + 1
            if retry_attempt >= 3:
                failures.append("C/D allow at most three total attempts per case")
            if retry_parent.get("split") != split or retry_parent.get("mode") != mode:
                failures.append("retry must preserve the original mode and split")
            if retry_parent.get("tier_id") not in selected_tiers:
                failures.append("retry must use the original tier")
            if retry_parent.get("skills") != skills:
                failures.append("retry must use the original selected skills")
            if retry_parent.get("ablation") != ablation:
                failures.append("retry must use the original ablation configuration")
            if case_ids is None:
                failures.append("manual retry requires explicit case IDs")
            parent_cases = {
                str(item.get("case_id"))
                for item in retry_parent.get("retryable_cases", [])
                if isinstance(item, dict)
            }
            if case_ids is not None and not set(case_ids).issubset(parent_cases):
                failures.append("retry cases must come from the parent's saved retryable cases")
        except (OSError, ValueError, json.JSONDecodeError):
            failures.append("retry parent run is missing or invalid")
    if not skills:
        failures.append("at least one skill must be explicitly selected")
    skill_objects = {}
    for skill_id in skills:
        category_by_skill = {
            "construction_epd": DocumentCategory.CONSTRUCTION_EPD,
            "it_equipment_pcf": DocumentCategory.IT_EQUIPMENT_PCF,
        }
        if skill_id not in category_by_skill:
            failures.append(f"unsupported evaluation skill: {skill_id}")
            continue
        try:
            skill_objects[skill_id] = select_skill(category_by_skill[skill_id])
        except ValueError as exc:
            failures.append(str(exc))
    if (
        mode.startswith("Primary")
        and not retry_of
        and set(selected_tiers) != {"frontier_high", "mid", "low"}
    ):
        failures.append("primary comparison requires all three explicitly configured tiers")
    if mode == "A–D architecture ablation":
        if not ablation:
            failures.append("an explicit A–D configuration is required")
        if len(selected_tiers) != 1:
            failures.append("an ablation requires one explicitly selected reference tier")
        elif project.get("ablation_reference_tier") != selected_tiers[0]:
            failures.append("the selected reference tier was not saved for this project")
    for tier in selected_tiers:
        profile = project.get("tiers", {}).get(tier)
        if not profile:
            failures.append(f"tier profile {tier} is missing")
            continue
        provider = profile.get("provider")
        remote = provider in {"openai", "openai-compatible"} or (
            provider == "local" and not _endpoint_is_loopback(profile.get("endpoint"))
        )
        if remote and not project.get("external_processing", {}).get("enabled"):
            failures.append(f"external processing authorization is disabled for {tier}")
        if provider in {"openai", "openai-compatible"} and not os.environ.get(
            str(profile.get("api_key_env") or "")
        ):
            failures.append(f"credential environment variable for {tier} is missing")
        if provider in {"openai-compatible", "local"} and not profile.get("endpoint"):
            failures.append(f"endpoint URL for {tier} is missing")
        if provider == "mock" and profile.get("mock_fixture"):
            fixture_path = (root / str(profile["mock_fixture"])).resolve()
            if root.resolve() not in fixture_path.parents or not fixture_path.is_file():
                failures.append(f"mock fixture for {tier} must be a project-local file")
            else:
                try:
                    fixture_payload = json.loads(fixture_path.read_text(encoding="utf-8"))
                    if not isinstance(fixture_payload.get("cases"), dict):
                        failures.append(f"mock fixture for {tier} needs a cases object")
                except (OSError, json.JSONDecodeError, AttributeError):
                    failures.append(f"mock fixture for {tier} is not valid JSON")
    docs = [
        d
        for d in project.get("documents", [])
        if d.get("parse_status") == "parsed"
        and d.get("evaluation_eligible") is True
        and not d.get("source_purged")
    ]
    if not docs:
        failures.append("no successfully parsed documents")
    if any(doc.get("evidence_class") not in {"real", "synthetic"} for doc in docs):
        failures.append("every eligible document needs an explicit real/synthetic evidence class")
    if any(d.get("parse_status") == "failed" for d in project.get("documents", [])):
        # Failed sources remain visible and are not silently omitted from the saved run record.
        pass
    selected_docs = []
    split_map = {item["case_id"]: item for item in project.get("split_assignments", [])}
    for doc in docs:
        cases = [{**doc, "case_id": str(doc.get("case_id", doc["document_id"]))}]
        ledger_ref = project.get("ledger")
        pairing_ref = project.get("pairing")
        if ledger_ref and pairing_ref:
            pairing_data = json.loads((root / pairing_ref["path"]).read_text(encoding="utf-8"))
            cases = [
                {**doc, "case_id": pair["ledger_row_id"]}
                for pair in pairing_data["pairs"]
                if pair.get("document_id") == doc["document_id"] and pair.get("state") == "paired"
            ]
        for case in cases:
            assigned = split_map.get(case["case_id"])
            if split == "synthetic" and case.get("evidence_class") != "synthetic":
                continue
            if split not in {"synthetic"} and (not assigned or assigned.get("split") != split):
                continue
            selected_docs.append(case)
    if split != "synthetic" and not selected_docs:
        failures.append(f"no cases assigned to {split}")
    if case_ids is not None:
        selected_docs = [doc for doc in selected_docs if doc.get("case_id") in set(case_ids)]
        if not selected_docs:
            failures.append("no requested retry cases are eligible in this split")
    evidence_types = {str(doc.get("evidence_class", "unknown")) for doc in selected_docs}
    ledger_evidence = (project.get("ledger") or {}).get("evidence_class")
    if project.get("ledger") and ledger_evidence not in {"real", "synthetic"}:
        failures.append("ledger needs an explicit real/synthetic evidence class")
    if ledger_evidence:
        evidence_types.add(str(ledger_evidence))
    evidence_class = (
        "synthetic_only"
        if evidence_types == {"synthetic"}
        else "mixed"
        if len(evidence_types) > 1
        else next(iter(evidence_types), "unknown")
    )
    heldout_labels_allowed = split != "held_out_test"
    if split == "held_out_test" and not failures:
        missing_gold = [
            str(item.get("case_id", item["document_id"]))
            for item in selected_docs
            if _annotation_labels(root, str(item.get("case_id", item["document_id"]))) is None
        ]
        if missing_gold:
            failures.append(
                f"held-out cases are missing frozen gold annotations: {len(missing_gold)}"
            )
        heldout_labels_allowed = not failures and frozen_plan is not None and final_intent
        if frozen_plan and set(item["case_id"] for item in selected_docs) != set(
            frozen_plan.case_ids
        ):
            failures.append("held-out run case cohort does not match the frozen analysis plan")
    if split == "held_out_test" and not failures:
        consumed_dir = root / "held_out" / "consumed"
        consumed_dir.mkdir(parents=True, exist_ok=True)
        consumed_path = consumed_dir / f"{consumption_key}.json"
        try:
            with consumed_path.open("x", encoding="utf-8") as stream:
                json.dump(
                    {
                        "split_sha256": split_hash,
                        "corpus_manifest_sha256": corpus_hash,
                        "corpus_data_version": corpus_data_version,
                        "analysis_plan_sha256": frozen_plan_hash,
                        "consumed_at": datetime.now(UTC).isoformat(),
                        "run_intent": "final",
                    },
                    stream,
                    sort_keys=True,
                )
                stream.write("\n")
        except FileExistsError:
            failures.append("held-out split, corpus, and plan were already consumed")
        if not failures:
            project.setdefault("held_out_consumptions", {})[consumption_key] = {
                "split_sha256": split_hash,
                "corpus_manifest_sha256": corpus_hash,
                "corpus_data_version": corpus_data_version,
                "analysis_plan_sha256": frozen_plan_hash,
                "consumed_at": datetime.now(UTC).isoformat(),
                "run_intent": "final",
            }
            save_project(
                root,
                project,
                event_type="held_out_consumed",
                summary={"split": split, "consumption_key": consumption_key},
            )
    for tier in selected_tiers:
        profile = project.get("tiers", {}).get(tier, {})
        if retry_parent and profile:
            profile_digest = sha256(
                json.dumps(profile, sort_keys=True, default=str).encode()
            ).hexdigest()
            if retry_parent.get("tier_profile_sha256") != profile_digest:
                failures.append("retry must use the exact saved tier profile")
        run_id = str(uuid4())
        run_ids.append(run_id)
        run_dir = root / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        skill_snapshot_dir = run_dir / "snapshots" / "skills"
        skill_snapshot_dir.mkdir(parents=True, exist_ok=True)
        skill_snapshot_hashes: dict[str, str] = {}
        for skill_id, skill_object in skill_objects.items():
            snapshot_bytes = (
                json.dumps(
                    skill_object.model_dump(mode="json"),
                    sort_keys=True,
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n"
            ).encode()
            skill_snapshot = skill_snapshot_dir / f"{skill_id}.json"
            skill_snapshot.write_bytes(snapshot_bytes)
            skill_snapshot_hashes[str(skill_snapshot.relative_to(run_dir))] = sha256(
                snapshot_bytes
            ).hexdigest()
            source_skill = REPOSITORY_ROOT / "src" / "skills" / f"{skill_id}.v1.json"
            source_core = REPOSITORY_ROOT / "src" / "skills" / "climate_core.v1.json"
            for source_path in (source_core, source_skill):
                raw_path = skill_snapshot_dir / "source" / source_path.name
                raw_path.parent.mkdir(parents=True, exist_ok=True)
                raw_bytes = source_path.read_bytes()
                raw_path.write_bytes(raw_bytes)
                skill_snapshot_hashes[str(raw_path.relative_to(run_dir))] = sha256(
                    raw_bytes
                ).hexdigest()
        prompt_snapshot = run_dir / "snapshots" / "prompts" / "system_prompt.txt"
        prompt_snapshot.parent.mkdir(parents=True, exist_ok=True)
        from ..extraction.prompts import SYSTEM_PROMPT

        prompt_snapshot.write_text(SYSTEM_PROMPT, encoding="utf-8")
        mock_snapshot_hashes: dict[str, str] = {}
        if profile.get("provider") == "mock" and profile.get("mock_fixture"):
            mock_source = root / str(profile["mock_fixture"])
            if mock_source.is_file():
                mock_snapshot = run_dir / "snapshots" / "provider" / f"{tier}-mock-fixture.json"
                mock_snapshot.parent.mkdir(parents=True, exist_ok=True)
                mock_bytes = mock_source.read_bytes()
                mock_snapshot.write_bytes(mock_bytes)
                mock_snapshot_hashes[str(mock_snapshot.relative_to(run_dir))] = sha256(
                    mock_bytes
                ).hexdigest()
        run_profile = dict(profile)
        if profile.get("provider") == "mock" and mock_snapshot_hashes:
            run_profile["mock_fixture"] = str(
                (run_dir / next(iter(mock_snapshot_hashes))).relative_to(root)
            )
        errors: list[dict[str, str]] = []
        statuses = {
            name: "not_run"
            for name in (
                "parse",
                "extract",
                "validate_route",
                "hitl",
                "calculate",
                "metrics",
                "report",
            )
        }
        predictions: list[dict[str, Any]] = []
        cache = RunCache(root, run_id)
        cache_references: list[dict[str, str]] = []
        labels: list[dict[str, Any] | None] = []
        calculation_records: list[dict[str, Any]] = []
        case_pipeline_events: list[dict[str, Any]] = []
        stage_durations = {name: 0.0 for name in statuses}
        retryable_cases: list[dict[str, str]] = []
        active_document: dict[str, Any] | None = None
        started = time.perf_counter()
        blocked = list(failures)
        if profile.get("provider") in {"openai", "openai-compatible"} and not project.get(
            "external_processing", {}
        ).get("enabled"):
            blocked.append("external processing authorization is disabled")
        provider = profile.get("provider")
        if provider not in {"openai", "openai-compatible", "local", "mock"}:
            blocked.append(f"provider is unsupported: {provider or 'unset'}")
        endpoint_is_external = provider == "local" and not _endpoint_is_loopback(
            profile.get("endpoint")
        )
        if endpoint_is_external and not project.get("external_processing", {}).get("enabled"):
            blocked.append("non-loopback local endpoint requires external processing authorization")
        if blocked:
            errors.extend({"code": "RUN_BLOCKED", "message": message} for message in blocked)
        else:
            try:
                model_config = _configured_model(profile) if provider != "mock" else None
                for document in selected_docs:
                    active_document = document
                    statuses["parse"] = "complete"
                    category = DocumentCategory(str(document.get("category", "unknown")))
                    if category == DocumentCategory.UNKNOWN:
                        errors.append(
                            {
                                "code": "CATEGORY_REQUIRED",
                                "message": f"{document['document_id']}: document class is unknown",
                            }
                        )
                        statuses["validate_route"] = "blocked"
                        continue
                    if provider == "mock" and document.get("evidence_class") != "synthetic":
                        errors.append(
                            {
                                "code": "MOCK_SYNTHETIC_ONLY",
                                "message": "mock execution is limited to synthetic evidence",
                            }
                        )
                        statuses["extract"] = "blocked"
                        continue
                    if category.value not in skills:
                        errors.append(
                            {
                                "code": "SKILL_NOT_SELECTED",
                                "message": f"{category.value} was not selected",
                            }
                        )
                        statuses["extract"] = "blocked"
                        continue
                    statuses["parse"] = "running"
                    stage_started = time.perf_counter()
                    parsed = _document_from_saved(root, document)
                    stage_durations["parse"] += time.perf_counter() - stage_started
                    statuses["parse"] = "complete"
                    statuses["extract"] = "running"
                    extraction_profile = ExtractionProfile(
                        profile_id=f"project-{project['project_id']}-{category.value}",
                        version="0.2.0",
                        purpose="Scope 3 evaluation workbench extraction",
                        requested_fields=(
                            "report_title",
                            "report_id",
                            "manufacturer",
                            "product_variants",
                            "declared_units",
                            "conversion_properties",
                            "lifecycle_values",
                            "reported_metadata",
                        ),
                    )
                    skill = skill_objects[category.value]
                    cache_identities = {
                        "case": sha256(
                            str(document.get("case_id", document["document_id"])).encode()
                        ).hexdigest(),
                        "model": sha256(
                            json.dumps(profile, sort_keys=True, default=str).encode()
                        ).hexdigest(),
                        "skill": skill.sha256,
                        "prompt": prompt_hash(),
                    }
                    stage_started = time.perf_counter()
                    mock_usage_total: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}
                    if provider == "mock":
                        mock_usages: Any = {}
                        mock_client: MockExtractionClient | None = None
                        mock_responses, mock_usages, mock_failure = _mock_fixture_case(
                            root,
                            run_profile,
                            str(document.get("case_id", document["document_id"])),
                            tier,
                        )
                        if mock_failure:
                            raise RuntimeError(f"synthetic provider failure: {mock_failure}")
                        mock_client = MockExtractionClient(
                            mock_responses if isinstance(mock_responses, list) else [mock_responses]
                        )
                        model_mode = "mock_no_provider_call"
                    else:
                        mock_usages = {}
                        mock_client = None
                        assert model_config is not None
                        model_mode = "provider_call_explicit_launch"
                    from ..verification.retry import run_bounded_repairs

                    max_attempts = (
                        3
                        if mode.startswith("Primary")
                        or (ablation_definition and ablation_definition.judge_retry)
                        else 1
                    )
                    attempt_function = partial(
                        _extract_attempt,
                        cache=cache,
                        project_root=root,
                        identities=cache_identities,
                        references=cache_references,
                        mock_usages=mock_usages,
                        usage_total=mock_usage_total,
                        provider=provider,
                        mock_client=mock_client,
                        model_config=model_config,
                        parsed=parsed,
                        extraction_profile=extraction_profile,
                        skill=skill,
                        profile=profile,
                        expected_source_sha256=str(document["sha256"]),
                    )
                    retry_result = run_bounded_repairs(attempt_function, max_attempts=max_attempts)
                    attempts_used = len(retry_result.attempts)
                    case_pipeline_events.extend(
                        {
                            "event_type": "extraction_attempt",
                            "case_id": str(document.get("case_id", document["document_id"])),
                            "attempt_number": attempt.number,
                            "repair_instruction": attempt.repairable_issue,
                            "abstention": attempt.ambiguity,
                            "status": "complete",
                        }
                        for attempt in retry_result.attempts
                    )
                    if not retry_result.attempts or not isinstance(
                        retry_result.attempts[-1].output, EPDExtractionResult
                    ):
                        raise ValueError("extraction produced no typed result")
                    result = retry_result.attempts[-1].output
                    mock_usage = mock_usage_total if provider == "mock" else {}
                    stage_durations["extract"] += time.perf_counter() - stage_started
                    statuses["extract"] = "complete"
                    statuses["validate_route"] = "running"
                    stage_started = time.perf_counter()
                    projection = _prediction_projection(result.model_dump(mode="json"))
                    pipeline_id = f"{run_id}:{document.get('case_id', document['document_id'])}"
                    case_id = str(document.get("case_id", document["document_id"]))
                    handover, handover_reference, validation_facts = _load_validated_handover(
                        root, project, case_id, str(document["sha256"])
                    )
                    pipeline_result = run_case(
                        RunInput(
                            case_id=case_id,
                            project_id=str(project["project_id"]),
                            run_id=pipeline_id,
                            extraction=result.model_dump(mode="json"),
                            handover=handover,
                            source_hashes=(str(document["sha256"]),),
                            facts=validation_facts,
                            required_fields=("manufacturer", "citations"),
                            expected_source_sha256=str(document["sha256"]),
                            calculation_optional=True,
                            route_threshold=Decimal(
                                str(ablation_definition.theta)
                                if ablation_definition and ablation_definition.theta is not None
                                else "0.90"
                            ),
                        )
                    )
                    if pipeline_result.failures:
                        errors.extend(
                            {
                                "code": "PIPELINE_STAGE_FAILED",
                                "message": str(item.get("message", "pipeline stage failed")),
                                "case_id": str(document.get("case_id", document["document_id"])),
                            }
                            for item in pipeline_result.failures
                        )
                    pipeline_events = [
                        event.model_dump(mode="json") for event in pipeline_result.events
                    ]
                    case_pipeline_events.extend(pipeline_events)
                    stage_durations["validate_route"] += time.perf_counter() - stage_started
                    pipeline_state = pipeline_result.state
                    pipeline_judge_event = next(
                        (
                            event
                            for event in pipeline_events
                            if event.get("event_type") == "validation_judge"
                        ),
                        {},
                    )
                    judge_payload = pipeline_judge_event.get("new_values", {}).get(
                        "judge_result", {}
                    )
                    judge_key = cache.key("judge", cache_identities)
                    judge_path = cache.put("judge", judge_key, judge_payload)
                    cache_references.append(
                        {"stage": "judge", "path": str(judge_path.relative_to(root))}
                    )
                    triage_state = pipeline_state.value
                    triage_reason = str(pipeline_judge_event.get("reason_code", "PIPELINE_STAGE"))
                    if pipeline_state.value in {"NEEDS_REVIEW", "BLOCKED"}:
                        statuses["hitl"] = "needs_review"
                    calculated = pipeline_result.result
                    calculation_records.append(
                        {
                            "case_id": case_id,
                            "status": "complete" if calculated else "NOT RUN",
                            "result": calculated.model_dump(mode="json") if calculated else None,
                            "handover_reference": handover_reference,
                            "pipeline_events": pipeline_events,
                        }
                    )
                    statuses["validate_route"] = "complete"
                    citation_count = len(result.citations)
                    numeric_count = (
                        len(result.lifecycle_values)
                        + sum(item.value is not None for item in result.conversion_properties)
                        + sum(item.quantity is not None for item in result.declared_units)
                    )
                    prediction_record = {
                        "prediction_id": str(uuid4()),
                        "run_id": run_id,
                        "case_id": case_id,
                        "source_id": document["document_id"],
                        "source_sha256": document["sha256"],
                        "tier_id": tier,
                        "model_mode": model_mode,
                        "prediction": result.model_dump(mode="json"),
                        "prediction_projection": projection,
                        "document_class": category.value,
                        "source_filename": document.get("original_filename", "unknown"),
                        "source_format": Path(str(document.get("original_filename", "unknown")))
                        .suffix.lstrip(".")
                        .casefold()
                        or "unknown",
                        "complexity_class": document.get("complexity_class") or "unclassified",
                        "complexity_taxonomy_version": project.get("complexity_taxonomy_version"),
                        "triage_state": triage_state,
                        "triage_reason": triage_reason,
                        "citation_count": citation_count,
                        "numeric_claim_count": numeric_count,
                        "usage": mock_usage,
                        "model_cost": _attributed_cost(profile, mock_usage),
                        "attempt_count": attempts_used,
                        "generated_at": datetime.now(UTC).isoformat(),
                    }
                    predictions.append(prediction_record)
                    output_key = cache.key("output", cache_identities)
                    output_path = cache.put("output", output_key, prediction_record)
                    cache_references.append(
                        {"stage": "output", "path": str(output_path.relative_to(root))}
                    )
                    statuses["hitl"] = "not_run"
                    statuses["calculate"] = "complete" if calculated else "not_run"
                    labels.append(
                        _annotation_labels(root, case_id) if heldout_labels_allowed else None
                    )
            except Exception as exc:
                active_stage = next(
                    (
                        stage
                        for stage in ("validate_route", "extract", "parse")
                        if statuses[stage] == "running"
                    ),
                    "extract",
                )
                statuses[active_stage] = "failed"
                errors.append(
                    {
                        "code": "STAGE_FAILED",
                        "message": f"{type(exc).__name__}: evaluation stage failed",
                        "stage_id": active_stage,
                    }
                )
                if active_document is not None:
                    retryable_cases.append(
                        {
                            "case_id": str(
                                active_document.get("case_id", active_document["document_id"])
                            ),
                            "document_id": str(active_document["document_id"]),
                            "error_code": "STAGE_FAILED",
                        }
                    )
        duration = Decimal(str(round(time.perf_counter() - started, 6)))
        complete = bool(predictions) and not errors
        metrics = (
            _score(
                predictions,
                labels,
                evidence_class,
                latency_seconds=duration,
                run_id=run_id,
            )
            if complete
            else {"metrics": [], "breakdowns": {}, "limitation": "NOT RUN — run incomplete"}
        )
        if complete:
            statuses["metrics"] = "complete"
        else:
            statuses["metrics"] = "not_run"
        statuses["report"] = "complete"
        tier_profile_hash_value = (
            sha256(json.dumps(profile, sort_keys=True, default=str).encode()).hexdigest()
            if profile
            else None
        )
        manifest = {
            "run_id": run_id,
            "project_id": project["project_id"],
            "created_at": datetime.now(UTC).isoformat(),
            "status": "complete"
            if complete
            else "partial"
            if predictions
            else "failed"
            if any(e["code"] == "STAGE_FAILED" for e in errors)
            else "blocked",
            "split": split,
            "evidence_class": evidence_class,
            "claim_scope": (
                "KIE-only — synthetic ledger pairings do not support procurement workflow claims."
            )
            if ledger_evidence == "synthetic"
            else "KIE evaluation; calculation metrics require approved handovers.",
            "tier_id": tier,
            "tier_profile": profile,
            "tier_profile_sha256": tier_profile_hash_value,
            "mode": mode,
            "ablation": ablation,
            "ablation_definition": ablation_definition.model_dump(mode="json")
            if ablation_definition
            else None,
            "retry_of": retry_of,
            "retry_attempt": retry_attempt,
            "retryable_cases": retryable_cases,
            "skills": skills,
            "external_processing": project.get("external_processing", {"enabled": False}),
            "runtime": {
                "python": platform.python_version(),
                "os": platform.platform(),
                "openai": _pkg_version("openai"),
                "instructor": _pkg_version("instructor"),
            },
            "stages": [{"stage_id": name, "status": statuses[name]} for name in statuses],
            "errors": errors,
            "exclusions": len(project.get("documents", [])) - len(selected_docs),
            "source_inputs": [
                {
                    "reference": f"sources/registry/{doc.get('artifact_uri')}",
                    "sha256": doc["sha256"],
                }
                for doc in selected_docs
            ],
            "input_case_count": len(selected_docs),
            "case_ids": sorted(
                str(doc.get("case_id", doc["document_id"])) for doc in selected_docs
            ),
            "source_rights": [doc.get("rights_record", {}) for doc in selected_docs],
            "split_manifest_sha256": project.get("split_manifest_sha256", "NA"),
            "corpus_manifest_sha256": corpus_hash or "NA",
            "corpus_manifest_reference": project.get("active_corpus_manifest", "NA"),
            "ledger_sha256": (project.get("ledger") or {}).get("source_sha256"),
            "annotation_hashes": sorted(
                {
                    sha256(
                        json.dumps(
                            _annotation_labels(root, str(doc.get("case_id", doc["document_id"]))),
                            sort_keys=True,
                        ).encode()
                    ).hexdigest()
                    for doc in selected_docs
                    if heldout_labels_allowed
                    and _annotation_labels(root, str(doc.get("case_id", doc["document_id"])))
                    is not None
                }
            ),
            "input_manifest_sha256": sha256(
                json.dumps(
                    [
                        {
                            "document_id": d["document_id"],
                            "sha256": d["sha256"],
                            "case_id": d.get("case_id"),
                            "complexity_class": d.get("complexity_class", "unclassified"),
                            "complexity_taxonomy_version": project.get(
                                "complexity_taxonomy_version"
                            ),
                        }
                        for d in selected_docs
                    ],
                    sort_keys=True,
                ).encode()
            ).hexdigest(),
            "complexity_taxonomy_version": project.get("complexity_taxonomy_version"),
            "complexity_classes": project.get("complexity_classes", []),
            "complexity_taxonomy_sha256": sha256(
                json.dumps(
                    {
                        "version": project.get("complexity_taxonomy_version"),
                        "classes": project.get("complexity_classes", []),
                    },
                    sort_keys=True,
                ).encode()
            ).hexdigest(),
            "parser_hashes": sorted(
                {
                    sha256(
                        json.dumps(
                            {
                                "name": d.get("parser_name"),
                                "version": d.get("parser_version"),
                                "configuration": json.loads(
                                    (root / str(d["parse_artifact"])).read_text(encoding="utf-8")
                                ).get("configuration", {}),
                            },
                            sort_keys=True,
                        ).encode()
                    ).hexdigest()
                    for d in selected_docs
                }
            ),
            "parser_configuration_sha256": parser_identity_hash(
                root,
                project,
                {str(d.get("case_id", d["document_id"])) for d in selected_docs},
            ),
            "skill_hashes": sorted(
                {
                    select_skill(DocumentCategory(str(d["category"]))).sha256
                    for d in selected_docs
                    if d.get("category") in skills
                }
            ),
            "analysis_plan_sha256": frozen_plan_hash or "NA",
            "rubric_source_sha256": _file_sha256(REPOSITORY_ROOT / "src/verification/rubric.py"),
            "calculator_source_sha256": _file_sha256(REPOSITORY_ROOT / "src/calculator/engine.py"),
            "schema_bundle_sha256": _file_sha256(
                REPOSITORY_ROOT / "specs/contracts/evaluation-schema-digests-1.5.0.txt"
            ),
            "extraction_profile_sha256": sha256(
                json.dumps(
                    {
                        "profile_version": "0.2.0",
                        "requested_fields": [
                            "report_title",
                            "report_id",
                            "manufacturer",
                            "product_variants",
                            "declared_units",
                            "conversion_properties",
                            "lifecycle_values",
                            "reported_metadata",
                        ],
                    },
                    sort_keys=True,
                ).encode()
            ).hexdigest(),
            "prompt_sha256": prompt_hash(),
            "annotation_limitation": (
                "Owner delayed second pass and additional annotators are self-review unless "
                "independent annotator IDs are used."
            ),
            "limitations": (
                "Citation/numeric fidelity, routing error, calculation/replay, and active labor "
                "require separately saved adjudication/handover evidence; they remain NOT RUN."
            ),
            "latency_seconds": str(duration),
            "source_bytes_included": False,
            "cache_references": cache_references,
        }
        manifest["skill_snapshots"] = skill_snapshot_hashes
        manifest["mock_fixture_snapshots"] = mock_snapshot_hashes
        manifest["code_sha256"] = {
            relative: _file_sha256(REPOSITORY_ROOT / relative)
            for relative in (
                "src/evaluation/project_runner.py",
                "src/evaluation/metrics.py",
                "src/pipeline/runner.py",
                "src/extraction/client.py",
                "src/extraction/parsers.py",
                "src/verification/rubric.py",
                "src/calculator/engine.py",
            )
        }
        manifest["code_identity_sha256"] = code_identity_hash(REPOSITORY_ROOT)
        stage_events = [
            {
                "event_type": "stage_state",
                "stage_id": stage_id,
                "status": status,
                "duration_seconds": str(Decimal(str(round(stage_durations[stage_id], 6)))),
            }
            for stage_id, status in statuses.items()
        ] + case_pipeline_events
        stage_events_payload = "".join(
            json.dumps(item, sort_keys=True) + "\n" for item in stage_events
        )
        predictions_payload = "".join(
            json.dumps(item, sort_keys=True) + "\n" for item in predictions
        )
        calculations_payload = (
            json.dumps(
                {
                    "status": "complete"
                    if any(item["status"] == "complete" for item in calculation_records)
                    else "NOT RUN",
                    "cases": calculation_records,
                },
                sort_keys=True,
                indent=2,
            )
            + "\n"
        )
        metrics_payload = json.dumps(metrics, sort_keys=True, indent=2) + "\n"
        manifest["artifact_hashes"] = {
            "metrics.json": sha256(metrics_payload.encode()).hexdigest(),
            "predictions.jsonl": sha256(predictions_payload.encode()).hexdigest(),
            "calculations.json": sha256(calculations_payload.encode()).hexdigest(),
            "stage_events.jsonl": sha256(stage_events_payload.encode()).hexdigest(),
            str(prompt_snapshot.relative_to(run_dir)): _file_sha256(prompt_snapshot),
            **skill_snapshot_hashes,
            **mock_snapshot_hashes,
        }
        manifest["cache_hashes"] = {
            str(item["path"]): _file_sha256(root / str(item["path"])) for item in cache_references
        }
        (run_dir / "metrics.json").write_text(metrics_payload, encoding="utf-8")
        (run_dir / "predictions.jsonl").write_text(predictions_payload, encoding="utf-8")
        (run_dir / "stage_events.jsonl").write_text(stage_events_payload, encoding="utf-8")
        for item in predictions:
            _atomic_json(root / "predictions" / f"{item['prediction_id']}.json", item)
        (run_dir / "calculations.json").write_text(calculations_payload, encoding="utf-8")
        (run_dir / "run_manifest.json").write_text(
            json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        report_paths = generate_run_reports(run_dir)
        for name, path in report_paths.items():
            manifest["artifact_hashes"][name] = _file_sha256(path)
        manifest_without_hash = dict(manifest)
        manifest_without_hash.pop("manifest_sha256", None)
        manifest["manifest_sha256"] = sha256(
            json.dumps(
                manifest_without_hash,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
        (run_dir / "run_manifest.json").write_text(
            json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        run_dirs.append(run_dir)
        append_event(
            root,
            "evaluation_run_saved",
            {
                "run_id": run_id,
                "status": manifest["status"],
                "tier_id": tier,
                "split": split,
                "evidence_class": evidence_class,
            },
        )
    comparison_paths: dict[str, Path] = {}
    if len(run_dirs) > 1:
        comparison_id = str(uuid4())
        comparison_paths = generate_comparison(root / "comparisons" / comparison_id, run_dirs)
        project.setdefault("comparisons", []).append(
            {"comparison_id": comparison_id, "run_ids": run_ids}
        )
    project.setdefault("runs", []).extend(
        {
            "run_id": run_id,
            "status": json.loads((run_dir / "run_manifest.json").read_text())["status"],
            "path": str(run_dir.relative_to(root)),
        }
        for run_id, run_dir in zip(run_ids, run_dirs, strict=True)
    )
    save_project(
        root,
        project,
        event_type="evaluation_batch_saved",
        summary={"run_ids": run_ids, "split": split, "mode": mode},
    )
    return {"run_ids": run_ids, "run_dirs": run_dirs, "comparison": comparison_paths}
