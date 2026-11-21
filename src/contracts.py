"""Deterministic JSON Schema generation for extraction and calculation contracts."""

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from .extraction.parsers import ExtractionPayload
from .extraction.profiles import ExtractionProfile
from .extraction.skills import ClimateSkill
from .models.calculation import (
    ActivityInput,
    CalculationResult,
    CalculationTrace,
    HybridComponentInput,
    ProjectResult,
    SelectedMetric,
    SpendBasedInput,
    ValidatedCalculationInput,
)
from .models.evaluation import (
    AnalysisDimensions,
    AnalysisPlan,
    AnnotationPass,
    AnnotationProtocol,
    AnnotationRecord,
    CapstoneArtifactReference,
    ComparisonManifest,
    CorpusManifest,
    CostSchedule,
    DeterministicResultReference,
    EvaluationError,
    EvaluationProject,
    EvaluationRunManifest,
    ExternalProcessingAuthorization,
    HeldOutScoringState,
    MetricValue,
    ModelPredictionRecord,
    OperationalHITLDecision,
    PlanAmendment,
    RetentionPolicy,
    SourceRightsRecord,
    SplitPermission,
    StageOutput,
    TierProfile,
    TierRegistry,
)
from .models.extraction import (
    ConversionProperty,
    EPDExtractionResult,
    ExtractionUncertainty,
    LifecycleClaim,
    LifecycleValue,
    ProductVariantClaim,
    SourceCitation,
)

SCHEMA_VERSION = "1.5.0"
MODELS: tuple[type[BaseModel], ...] = (
    ConversionProperty,
    LifecycleValue,
    SourceCitation,
    LifecycleClaim,
    ProductVariantClaim,
    ExtractionUncertainty,
    EPDExtractionResult,
    ExtractionProfile,
    ClimateSkill,
    ExtractionPayload,
    SelectedMetric,
    HybridComponentInput,
    SpendBasedInput,
    ActivityInput,
    ValidatedCalculationInput,
    CalculationTrace,
    CalculationResult,
    ProjectResult,
    EvaluationProject,
    CorpusManifest,
    AnalysisPlan,
    PlanAmendment,
    AnalysisDimensions,
    RetentionPolicy,
    SourceRightsRecord,
    ExternalProcessingAuthorization,
    TierProfile,
    TierRegistry,
    SplitPermission,
    AnnotationRecord,
    AnnotationProtocol,
    AnnotationPass,
    CostSchedule,
    ModelPredictionRecord,
    OperationalHITLDecision,
    StageOutput,
    EvaluationError,
    MetricValue,
    DeterministicResultReference,
    EvaluationRunManifest,
    HeldOutScoringState,
    ComparisonManifest,
    CapstoneArtifactReference,
)


def _schema(model: type[BaseModel]) -> dict[str, object]:
    schema = model.model_json_schema(mode="serialization", ref_template="#/$defs/{model}")
    schema["$id"] = f"urn:scope3:contracts:{SCHEMA_VERSION}:{model.__name__}"
    schema["x-schema-version"] = SCHEMA_VERSION
    return schema


def build_json_schemas(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for model in MODELS:
        path = output_dir / f"{model.__name__}.schema.json"
        path.write_text(
            json.dumps(_schema(model), sort_keys=True, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        paths.append(path)
    return paths


@dataclass(frozen=True)
class ContractValidationReport:
    valid: bool
    checked_schemas: tuple[str, ...]
    errors: tuple[str, ...]


def validate_contract_bundle(schema_dir: Path) -> ContractValidationReport:
    checked, errors = [], []
    for model in MODELS:
        path = schema_dir / f"{model.__name__}.schema.json"
        checked.append(path.name)
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"invalid or missing schema {path.name}: {exc}")
            continue
        if parsed != _schema(model):
            errors.append(f"schema drift: {path.name}")
    return ContractValidationReport(not errors, tuple(checked), tuple(errors))
