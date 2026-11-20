# SPEC_02 — KIE and Climate Reasoning

**Version:** 1.3 (0.2 build)
**Status:** Contract baseline

**Tier 3B master mapping:** Stage 2 and Stage 3 modules; T3B-02 and T3B-03 master specifications; see [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

**Supporting Tier 3A requirements:** Stage 2 semantic extraction and Stage 3 judge/repair; requirements `Q09_PILOT_SCOPE`, `Q09_USER_PURPOSE`, `Q10_BENCHMARKS` and shared category reasoning .

**Implementation serialization decisions:** See [`EXTRACTION_CONTRACT_DECISIONS.md`](EXTRACTION_CONTRACT_DECISIONS.md) for the Phase 3 model split, pinned provider configuration, versioned skill files, and traceability links. Those choices implement this contract and do not replace it.

## 1. Purpose and stage boundary

KIE turns source layout and user context into evidence-grounded typed claims. It may transcribe, normalize unambiguous notation, classify indicators/boundaries/units, propose product matches, and abstain. It must not perform arithmetic or silently choose among variants, scenarios, or incompatible boundaries. It passes only validated extraction plus explicit decision references to SPEC_03.

Extraction schemas are purpose-bound: the user/use case profile names the decision and required fields before extraction. Preserve `epistemic_status` for each claim (`reported`, `inferred_mapping`, `reviewer_confirmed`, `unknown`) so a reported supplier claim is not presented as independently established. A pilot's supported reports, products, and data access are recorded; successful extraction does not imply transferability to other sectors or report types.

## 2. Climate reasoning skill architecture

The KIE selects a versioned skill based on document category, with shared core rules and category-specific guidance:

- `climate_core`: preserve raw strings, evidence-first extraction, canonical mapping policy, confidence/judge rubric, abstention, no arithmetic, provenance and event requirements.
- `construction_epd`: ISO 14025/EN 15804+A1/A2 terminology; GWP-total and sub-indicators; lifecycle modules; declared/functional units; construction product variants; density/grammage/piece mass bridges; A1–A3 aggregation rules.
- `it_equipment_pcf`: manufacturer report vocabulary and formats; model/configuration and product-family applicability; stated PCF method, functional unit, geography, time period, scenarios, life-cycle stages, and reported GHG metric; mapping to canonical fields only where evidence supports it.

Each skill package includes semantic version, content hash, applicable schema versions, rules, examples, prohibited inferences, structured judge rubric, and regression fixture IDs. Skill selection is itself a lineage event. Shared rules always apply. Skill refinement is offline, reviewed, and regression-tested; no automatic mutation. The 0.2 evaluation CLI supports an agent/user-controlled iteration loop on development and validation splits: the caller edits a skill, launches a new immutable run, and compares results by case and skill hash. The runner never edits skills or labels and never exposes held-out labels to iteration. A final held-out run is permitted once after the skill, model, and analysis plan are frozen. A PCF that does not fit a canonical field remains preserved as reported with `mapping_status=unmapped` or `needs_review`.

## 3. Canonical extraction data contracts

The following Pydantic v2 models are normative starting contracts; additional fields require a versioned schema change. Unknown fields are forbidden. Decimals are serialized as strings in JSON to avoid binary representation drift.

```python
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Id = Annotated[str, StringConstraints(min_length=1, max_length=128)]
Hash256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=False)

class DocumentCategory(StrEnum):
    CONSTRUCTION_EPD = "construction_epd"
    IT_EQUIPMENT_PCF = "it_equipment_pcf"
    UNKNOWN = "unknown"

class CanonicalUnit(StrEnum):
    KG = "kg"
    METRIC_TON = "metric_ton"
    G = "g"
    M2 = "m^2"
    M3 = "m^3"
    EACH = "piece"
    LINEAR_M = "linear_meter"
    KWH = "kWh"
    UNKNOWN = "unknown"

class GWPIndicator(StrEnum):
    GWP_TOTAL = "GWP-total"
    GWP_FOSSIL = "GWP-fossil"
    GWP_BIOGENIC = "GWP-biogenic"
    GWP_LULUC = "GWP-luluc"
    GWP = "GWP"
    PCF_REPORTED = "PCF-reported"
    OTHER = "other"
    UNKNOWN = "unknown"

class LifecycleModule(StrEnum):
    A1 = "A1"; A2 = "A2"; A3 = "A3"
    A1_A3_COMBINED = "A1_A3_combined"
    A4 = "A4"; A5 = "A5"
    B1_B7 = "B1_B7"; C1_C4 = "C1_C4"; D = "D"
    PCF_BOUNDARY_REPORTED = "PCF_boundary_reported"
    UNKNOWN = "unknown"

class EpistemicStatus(StrEnum):
    REPORTED = "reported"
    INFERRED_MAPPING = "inferred_mapping"
    REVIEWER_CONFIRMED = "reviewer_confirmed"
    UNKNOWN = "unknown"

class SourceCitationBoundingBox(StrictModel):
    citation_id: Id
    document_id: Id
    document_sha256: Hash256
    source_artifact_id: Id
    page_number: int | None = Field(default=None, ge=1)
    coordinate_space: str
    page_width: Decimal | None = None
    page_height: Decimal | None = None
    bbox: tuple[Decimal, Decimal, Decimal, Decimal] | None = None
    element_id: Id | None = None
    table_id: Id | None = None
    row_index: int | None = Field(default=None, ge=0)
    column_index: int | None = Field(default=None, ge=0)
    html_url: str | None = None
    html_content_sha256: Hash256 | None = None
    xlsx_sheet: str | None = None
    xlsx_range: str | None = None
    text_excerpt: str

class DeclaredUnitSpec(StrictModel):
    raw_text: str
    quantity: Decimal | None = None
    canonical_unit: CanonicalUnit
    unit_mapping_status: str  # mapped | unknown | needs_review
    functional_or_declared: str  # functional | declared | reported | unknown
    epistemic_status: EpistemicStatus
    citation_ids: tuple[Id, ...] = ()

class ConversionProperty(StrictModel):
    property_id: Id
    property_name_raw: str
    property_name_canonical: str
    value_raw: str
    value: Decimal | None = None
    unit_raw: str
    numerator_unit: CanonicalUnit | None = None
    denominator_unit: CanonicalUnit | None = None
    product_scope: str | None = None
    variant_scope: str | None = None
    method_or_source_type: str | None = None
    citation_ids: tuple[Id, ...]
    mapping_status: str
    epistemic_status: EpistemicStatus

class LifecycleModuleValue(StrictModel):
    value_id: Id
    indicator_raw: str
    indicator_canonical: GWPIndicator
    module_raw: str
    module_canonical: LifecycleModule
    value_raw: str
    value: Decimal | None = None
    unit_raw: str
    unit_canonical: str | None = None
    product_variant_id: Id | None = None
    scenario_id: Id | None = None
    reported_method: str | None = None
    reporting_period: str | None = None
    geography: str | None = None
    technology_representativeness: str | None = None
    assurance_status: str | None = None
    assurance_type: str | None = None
    primary_data_share: Decimal | None = None
    secondary_data_share: Decimal | None = None
    allocation_basis: str | None = None
    boundary_raw: str | None = None
    citation_ids: tuple[Id, ...]
    mapping_status: str  # mapped | unmapped | needs_review
    epistemic_status: EpistemicStatus
    parse_notes: tuple[str, ...] = ()

class ProductVariant(StrictModel):
    variant_id: Id
    product_name_raw: str
    manufacturer_raw: str | None = None
    model_or_sku_raw: str | None = None
    attributes: dict[str, str] = {}
    citation_ids: tuple[Id, ...]

class ProductMatch(StrictModel):
    ledger_row_id: Id
    candidate_variant_ids: tuple[Id, ...]
    selected_variant_id: Id | None = None
    match_basis: tuple[str, ...]
    match_status: str  # selected | ambiguous | unmatched | needs_review
    confidence: Decimal | None = Field(default=None, ge=0, le=1)
    decision_event_id: Id | None = None
    citation_ids: tuple[Id, ...] = ()

class Uncertainty(StrictModel):
    code: str
    severity: str  # info | yellow | red
    message: str
    affected_field_paths: tuple[str, ...]
    citation_ids: tuple[Id, ...] = ()
    alternatives: tuple[str, ...] = ()

class EPDExtractionResult(StrictModel):
    extraction_id: Id
    document_id: Id
    document_sha256: Hash256
    category: DocumentCategory
    decision_purpose: str
    extraction_profile_id: Id
    extraction_profile_version: str
    skill_id: Id
    skill_version: str
    skill_sha256: Hash256
    schema_version: str
    model_provider: str
    model_id: str
    model_version_or_digest: str
    inference_parameters: dict[str, str | int | Decimal | bool | None]
    generated_at: datetime
    report_title: str | None = None
    report_id: str | None = None
    manufacturer: str | None = None
    product_variants: tuple[ProductVariant, ...] = ()
    declared_units: tuple[DeclaredUnitSpec, ...] = ()
    conversion_properties: tuple[ConversionProperty, ...] = ()
    lifecycle_values: tuple[LifecycleModuleValue, ...] = ()
    citations: tuple[SourceCitationBoundingBox, ...]
    uncertainties: tuple[Uncertainty, ...] = ()
    confidence_components: dict[str, Decimal]
    composite_confidence: Decimal = Field(ge=0, le=1)
    validation_status: str
    attempt_number: int = Field(ge=1, le=3)
```

The implementation must add cross-field validation: every citation ID resolves; every accepted numeric value has a citation; `mapping_status=mapped` requires canonical fields; a selected variant exists; bounding boxes meet SPEC_01 constraints; parsed values reconcile with raw strings under locale rules. The example model is not permission to omit these validators.

## 4. Climate mapping rules

For Cat1/2 suitability, extract factor-quality metadata (time, geography, technology, completeness/reliability signals, source type, assurance, primary/secondary share, and allocation) when stated. Preserve unknowns; do not infer assurance or data shares. Classify a factor as suitable for cradle-to-gate only with evidence of the included lifecycle stages. A full lifecycle total without separable cradle-to-gate values is retained as a claim but is not calculation-ready for Cat1/2. KIE may suggest a method-quality gap for HITL, but method selection and Cat1/Cat2 accounting classification require explicit documented decisions under SPEC_03/SPEC_04.

### Construction EPD

- Preserve standard edition, indicator label, unit, module labels, declared unit, product/variant, program operator, validity, and geography when available.
- Under EN 15804+A2, do not substitute GWP-fossil, GWP-biogenic, or GWP-luluc for GWP-total. Under A1, do not infer that a value labeled GWP is semantically identical to A2 GWP-total without recording the standard/version and mapping basis.
- A1–A3 may be reported as a combined module or separate A1/A2/A3; preserve exactly what is reported. If both forms appear, do not add them together. SPEC_03 defines reconciliation and tolerance behavior.
- Keep A4, A5, B, C, and D distinct. Module D is never silently included in A1–A3 or an A–C total.

### IT equipment PCF

- Accept manufacturer reports with varied methods; extract reported product/model, configuration, geography, reporting period, technology representativeness, unit, indicator name, system boundary/lifecycle coverage, scenarios, allocation/method assumptions, assurance status/type, and primary/secondary data share where stated.
- Preserve report's named metric, method, and boundary verbatim. Map to a canonical indicator/boundary only when evidence supports it. If method or boundary is absent/ambiguous, retain the raw PCF claim and mark `needs_review`; never fabricate an EPD module mapping.
- Multiple scenarios, product configurations, or subtotals are separate records. No headline/total scenario is implicitly selected.

### Multi-product and ledger matching

Use stable identifiers first (SKU/model, product code, manufacturer), then corroborating attributes (thickness, density, capacity, configuration, geography/site). Description similarity alone cannot authorize an automatic selection. Require explicit selected variant or send candidate set to HITL. Record candidates, evidence, rule/skill version, selection actor, rationale, and allocated quantity. Missing/contradictory identifiers produce abstention.

## 5. Verification, confidence, and bounded retry

The judge returns structured criterion outcomes, evidence references, error codes, and repair instructions; no prose-only score is accepted. Validate in this order:

1. **3A Metadata and source integrity:** document/product identity, declared unit, required fields, citations, schema validity, source/document integrity.
2. **3B Claim support and boundary/unit grounding:** indicator and standard edition; module/boundary interpretation; unit dimensional plausibility; product/variant relevance; direct evidence support.
3. **3C Variable fidelity and coverage:** verbatim numeric/text support, sign/exponent/decimal separator, row/column linkage, required-field coverage, table variation, and evidence geometry.
4. **3D Distinction and contextual-use check:** ensure claims/scenarios/products are not conflated and identify where a human must determine contextual suitability. This criterion implements the dossier's coverage/variation/distinction emphasis; it does not authorize the judge to select a product or scenario.

Use a deterministic rubric score (logprobs are not used): `theta = 0.30*M + 0.35*B + 0.35*F`, where M=source integrity/metadata, B=claim support/boundary/unit grounding, and F=variable fidelity. Each component is the mean of fixed binary checks in its versioned rubric. Include coverage, variation, and distinction checks in the applicable rubric and also report them separately, as required by the dossier. Threshold: theta >= 0.90 may pass only if all hard gates pass and no ambiguity flag is present; otherwise HITL. This is an engineering routing rule, not a statistically calibrated probability until benchmark calibration establishes calibration evidence. Record criteria and formula inputs.

Retry at most three total extraction/judge attempts (initial + at most two repairs). Retry only repairable schema/grounding defects; do not retry an irreducible ambiguous source in an attempt to force a choice. Every attempt stores raw output, critique, changed fields, model/skill/schema versions, and citations. After exhaustion or an abstention condition, route to HITL.

## 6. Abstention codes

Examples: `AMBIGUOUS_VARIANT`, `AMBIGUOUS_SCENARIO`, `BOUNDARY_UNCLEAR`, `INDICATOR_UNCLEAR`, `UNIT_UNPARSEABLE`, `NUMBER_FORMAT_AMBIGUOUS`, `TABLE_CELL_LINK_UNCERTAIN`, `MISSING_SOURCE_CITATION`, `PRODUCT_SCOPE_MISMATCH`, `PCF_METHOD_UNMAPPED`, `CONFLICTING_VALUES`, `LOW_CONFIDENCE`. Each has severity, affected path, source evidence, and calculation impact.

## 7. Acceptance criteria

No calculation-ready extraction is accepted without resolved citations, selected product/variant and scenario, supported indicator/boundary mapping, parseable value/unit, and passed hard validators. Ambiguous PCF evidence remains available but blocked from incompatible aggregation. Skill/model/judge versions and all repair decisions are replayable.
