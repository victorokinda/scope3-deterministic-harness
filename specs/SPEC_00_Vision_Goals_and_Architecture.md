# SPEC_00 — Vision, Goals, and Architecture

**Version:** 1.3 (0.2 build)
**Status:** Contract baseline  
**Related:** `SDD_METHODOLOGY.md`, SPEC_01–SPEC_05, `RESEARCH_REQUIREMENTS_TRACEABILITY.md`.

**Tier 3B master mapping:** Cross-cutting architecture and operating constraints implement T3B-01–T3B-07; see the [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

## 1. Executive summary

Build a replayable Scope 3 product-data harness for a datacenter builder. It ingests construction and industrial Type III EPDs plus IT equipment PCF/Product Environmental Reports and procurement activity. It extracts product, unit, indicator, lifecycle boundary, and physical conversion evidence; matches purchased lines to the relevant product/variant; calculates only through deterministic code; and routes ambiguity to a human reviewer. Every accepted value and every decision that affects a reported result must be traceable to evidence and recorded in an append-only lineage history.

The system is an accounting workbench and assurance aid. It is not an autonomous verifier, a substitute for an EPD program operator, or a legal compliance determination engine.

## 2. Regulatory and assurance context

Design for evidence and calculation traceability relevant to GHG Protocol Scope 3 Category 1 (purchased goods and services) and Category 2 (capital goods). Follow the entity’s own financial-accounting policy for the Cat1/Cat2 distinction; construction materials and IT equipment are not assigned by product type alone. Cat2 cradle-to-gate emissions are recognized in the acquisition year without depreciation/amortization; prevent Cat1/Cat2 double counting. EPD inputs target ISO 14025 and EN 15804 construction declarations; equipment reports may use other stated methods and must retain their original method, system boundary, unit, and assumptions. Never imply that unlike methods are equivalent merely because they expose a CO2e value.

Relevant reporting/assurance contexts include ESRS E1, IFRS S2, California SB 253, ISSA 5000, and ISO 14064-3. Applicability, effective dates, jurisdictional adoption, and amendments are deployment-time configuration and require review against current authoritative sources. The application records reporting context but does not determine an entity's legal obligations or certify compliance. As of this specification's 2026 baseline, the registry must store the standard edition stated by each source: ISO published a new ISO 14025 edition in 2026, while the project baseline also includes EN 15804+A1/A2 declarations. The skill registry must therefore be version-aware and must not silently apply one edition's mapping rules to another. References: [ESRS delegated regulation (EU) 2023/2772](https://eur-lex.europa.eu/eli/reg_del/2023/2772/oj); [IFRS S2](https://www.ifrs.org/issued-standards/ifrs-sustainability-disclosure-standards-navigator/ifrs-s2-climate-related-disclosures/); [California Air Resources Board, SB 253](https://ww2.arb.ca.gov/2023-senate-bill-253-wiener-scott-climate-corporate-data-accountability-act-chaptered); [IAASB ISSA 5000](https://www.iaasb.org/publications/international-standard-sustainability-assurance-5000-general-requirements-sustainability-assurance); [ISO 14025](https://www.iso.org/standard/14025?browse=tc); [ISO 14064-3:2019](https://www.iso.org/standard/66455.html).

## 3. Vision, goals, and non-goals

### Vision

Make product-level Scope 3 calculations explainable from purchased quantity through product evidence to the final tCO2e value, across datacenter construction and IT equipment.

### Goals

1. Preserve original documents, ledger data, and source coordinates.
2. Extract values without LLM arithmetic and preserve verbatim evidence beside canonical interpretations.
3. Support category-specific, versioned climate reasoning skills with a shared evidence/provenance core.
4. Calculate and aggregate only through deterministic, dimensionally checked Python code.
5. Expose ambiguity, incompatibility, and missing evidence as typed exceptions and HITL tasks.
6. Record every material decision and calculation version for replay.
7. Evaluate construction and IT equipment separately as well as in a combined view; compare frontier/high, mid, and low model tiers through the same full pipeline; combine values only under explicit compatibility and inclusion rules.
8. Fit a configurable workflow for sustainability, procurement, and assurance users with varied data access, capacity, and authority; measure operational benefit rather than claiming it.

### Non-goals

- Guaranteeing that a supplier report is accurate or independently verified.
- Automatically repairing unsupported or ambiguous source claims.
- Treating all PCFs, EPD indicators, lifecycle boundaries, or scenarios as interchangeable.
- Replacing corporate inventory controls, assurance procedures, or regulatory interpretation.
- Fine-tuning model weights as part of the default MVP.

## 4. Success measures and evidence status

Hard invariants: zero unauthorized arithmetic by the LLM; no accepted value without source evidence; no undocumented selection; dimensional correctness; reproducible calculations for fixed validated inputs; complete event lineage for material decisions.

Candidate study targets: field-level precision/recall/F1 >=95%; arithmetic drift 0%; HITL referral <=20%; median extraction latency <=30 seconds per document; manual-effort reduction >=40%. These targets are **unverified hypotheses**, not achieved results. The Step 4 dossier had no EPD gold benchmark or prototype runs and did not measure accuracy, latency, labor reduction, or referral rates. It also notes only seven informants (five corporate preparers, two climate advisors), no external assurance informants, and sampling/version limitations. Do not cite those qualitative findings as validation of engineering thresholds.

## 5. Deterministic Divide contract

The semantic layer may identify, transcribe, normalize, classify, link, and abstain. It may not sum lifecycle modules, scale quantities, convert physical units, apply conversion bridges, multiply activity by an emission factor, round intermediate calculations, or output calculated emissions. The handover is typed, validated data plus explicit decisions and evidence. The deterministic layer performs all arithmetic with Decimal/Pint (or an equivalently specified exact-decimal approach) and emits formula-level traces. Only a versioned calculator may create a calculated result.

## 6. Six-stage architecture and cross-cutting evaluation module

```mermaid
flowchart LR
  A[1 Ingest PDF / HTML / XLSX + ledger] --> B[2 Parse layout, tables, hashes, evidence]
  B --> C[3 KIE with shared core + category skill]
  C --> D[4 Validate, judge, match, abstain or retry]
  D -->|validated handover| E[5 Deterministic Pint + Decimal calculator]
  D -->|ambiguous / invalid| F[HITL review workbench]
  F -->|versioned decision| D
  E --> G[6 Results + JSON-LD lineage + replay]
  X[Cross-cutting evaluation and benchmarking harness] -. observes .-> B
  X -. observes .-> C
  X -. observes .-> D
  X -. observes .-> E
  X -. observes .-> F
  X -. observes .-> G
  G --> F
```

```mermaid
sequenceDiagram
  participant U as User
  participant I as Ingestion
  participant K as KIE / skills
  participant V as Validators and judge
  participant H as HITL
  participant C as Calculator
  participant L as Lineage store
  U->>I: Submit document and ledger row
  I->>L: Hash, registry record, parse artifacts, citations
  I->>K: Structured source regions and category context
  K->>V: Extraction with verbatim spans and proposed mappings
  V->>L: Validation/judge/retry events and skill/model versions
  alt eligible and unambiguous
    V->>C: ValidatedCalculationInput + decision references
    C->>L: Deterministic trace, result, exceptions
  else requires review
    V->>H: Evidence, alternatives, uncertainty and impact
    H->>L: Reviewer decision, reason, evidence, actor
    H->>C: New versioned validated handover
    C->>L: Recalculation linked to prior result
  end
  L-->>U: Replayable result and manifest
```

## 7. System boundaries and interfaces

Components: source registry/parser; ledger loader; shared KIE core; skill registry (`construction_epd`, `it_equipment_pcf`); deterministic validators and bounded judge/retry; product matcher; calculator; Streamlit end-to-end evaluation workbench; JSON-LD manifest/event store; and a cross-cutting evaluation harness. Components exchange versioned JSON contracts defined in SPEC_01–SPEC_05. Storage may be local for the MVP; secrets and external model credentials are never written to manifests. The evaluation harness is the dossier's seventh canonical module; it observes the six runtime stages rather than becoming a seventh production processing step. Evaluation inputs, outputs, and capstone snippets are immutable and versioned to a run ID.

### 7.1 Stakeholder-derived workflow requirements and scope limits

The technical design follows the dossier's 37 requirement records and seven canonical module specifications; the full ID-by-ID mapping is in `RESEARCH_REQUIREMENTS_TRACEABILITY.md`. These requirements add workflow context around the core carbon calculation:

- Capture the intended user, decision, reporting context, jurisdiction, industry, supplier/product relationships, method, and source availability where relevant. These context fields explain workflow choices; they do not become emission factors. Category classification and method choices require documented decision events.
- Support available-data pilots and flexible intake (ledger imports, uploaded documents, public disclosures, and optional ERP adapters). ERP integrations and supplier outreach are optional adapters, not MVP prerequisites. Record their source routes and operational costs when evaluated.
- Do not require a sustainability contact to obtain data through a specific relationship or supplier follow-up process. If data is absent, mark the gap and route/retain it; do not fabricate it.
- Route procurement ledger lines through an explicit policy: product-specific supplier documentation plus purchased/acquired quantity where suitable; average-data factor plus physical quantity where product-specific factor data is unavailable or unsuitable; and spend-based EEIO factor plus product-type spend where physical/product-factor methods are infeasible. Method selection must account for significance, business goals, and data quality; product-specific is preferred by this project policy, not assumed universally more accurate. Sum each non-overlapping line result into its category while retaining method strata. Reserve “hybrid method” for component-level supplier data plus secondary data within one product calculation. Spend normalization, split coverage, boundary/GWP compatibility, and source provenance follow SPEC_03.
- Treat supplier capacity, commercial leverage, decentralized purchasing, supplier value proposition, cost allocation, business case, and product readiness as stakeholder-derived workflow/evaluation context. Do not use them to infer product emissions or claim financial/market benefit.
- Anomaly detection and intervention scenarios are expert-vetted decision support only. The prototype does not autonomously contact suppliers, change purchasing, approve supplier targets, or recommend decarbonization actions without evidence and user review.
- Capture the user's requested output/use case so extraction is limited to relevant fields. Do not generalize pilot results beyond the represented categories, sources, industries, and benchmark split.

### 7.2 Skill package contract

Each skill is a versioned, hashed package containing scope, accepted report patterns, terminology/indicator mappings, boundary and scenario rules, product-variant matching guidance, abstention conditions, examples, judge rubric, and linked regression fixtures. Shared core rules cover evidence citations, raw-versus-normalized values, parsing, provenance, and no-arithmetic restrictions. A skill can be refined without changing calculation code. Candidate changes require regression and held-out evaluation. No automatic online skill mutation. Fine-tuning is out of baseline scope.

## 8. Operating invariants

- Raw source values and normalized values coexist; normalization never overwrites evidence.
- Every selected product, variant, scenario, indicator, boundary, quantity allocation, bridge, override, and aggregation inclusion has an event with actor/system, rationale, evidence, time, version, and downstream impact.
- No silent default for an unknown or ambiguous field. A default is allowed only when this specification explicitly defines it and the system records it.
- Construction and IT subtotals remain separate. A combined project total requires compatible units, indicators, boundaries, and explicit inclusion decisions; excluded/non-comparable records remain visible.
- Human decisions append new state versions; prior extraction and calculation records remain immutable.
- Deterministic errors block calculation; low confidence or uncertain meaning routes to HITL.

## 9. Terminology

**EPD:** environmental product declaration. **PCF:** product carbon footprint. **KIE:** key information extraction. **HITL:** human-in-the-loop. **GWP:** global warming potential indicator. **Declared unit:** reference quantity used by a declaration. **Bridge property:** source-supported physical property used to convert between dimensions, e.g. kg/m2. **Calculation version:** immutable calculation result for a specific validated input and calculator version.
