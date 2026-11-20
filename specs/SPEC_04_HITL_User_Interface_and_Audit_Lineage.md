# SPEC_04 — HITL User Interface and Audit Lineage

**Version:** 1.3 (0.2 build)
**Status:** Contract baseline

**Tier 3B master mapping:** Stage 5 and Stage 6 modules; T3B-05 and T3B-06 master specifications; see [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

**Supporting Tier 3A requirements:** Stage 5 triage and Stage 6 audit lineage; requirements `Q04_PREPROCESS`, `Q08_CONFIDENCE`, `Q05_AUDIT_TRAIL`, `Q05_SUPPLIER_EVIDENCE`, `Q10_AUDIT_QC`.

## 1. Workbench goals

Provide a local Streamlit evaluation workbench for end-to-end project setup, document and ledger ingestion, annotation, evaluation, human review, calculation, results, replay, and lineage export. The interface must make source evidence, system interpretation, gold annotation, operational reviewer decision, and downstream result visibly distinct. Evaluation metrics and run state are first-class UI outputs; HITL is one stage of the workflow, not the whole application.

## 1.1 Project workflow and navigation

The workbench presents the workflow in dependency order:

1. **Project/data setup:** choose a local workspace, a folder containing supported EPD/PCF/PER files, and a supported ledger file; select the versioned ledger header map and project configuration. Inventory candidates and report unreadable/unsupported files without silently omitting them.
2. **Ingestion and pairing:** register and hash source files, parse each document, validate ledger rows, and review document-to-row links. Preserve source IDs and hashes. Synthetic ledgers are visibly marked and cannot be presented as observed procurement evidence.
3. **Annotation:** create or review gold labels from source evidence with field citations, expected abstentions/defects, and expected calculation/exception. Annotation records are separate from model predictions and operational HITL decisions. Support a project-owner delayed second pass and configurable additional annotators/adjudication; record annotator IDs, timestamps, versions, and disagreements.
4. **Evaluation setup/run:** display the configured frontier/high, mid, and low model profiles, exact provider/model identifiers, costs/controls where known, split, skill/prompt versions, and external-processing authorization. Launch only on an explicit user action. Show progress, stage timings, failures, and partial/blocked state.
5. **Review and calculation:** inspect extraction evidence and uncertainties; route review cases through existing controls; validate calculation handovers; execute only the deterministic calculator; show formula trace, typed blockers, and result versions.
6. **Results and artifacts:** compare model tiers and runs, expose the metrics in SPEC_05, navigate from metric/result to case evidence, and download run reports/metadata without embedding source files by default.

Use local filesystem access for this build. A deployed multi-user or hosted workspace requires a separate authorization and identity design; the current local reviewer ID is attribution, not authentication.

## 2. Triage states and gates

- `AUTO_PASSED`: theta >=0.90 and all deterministic gates pass, no unresolved ambiguity, eligible for calculation.
- `NEEDS_REVIEW`: confidence below threshold, uncertain match/scenario/indicator/boundary, or a reviewable parse issue.
- `BLOCKED`: hard validation/calculation error or missing mandatory evidence; cannot calculate until resolved.
- `IN_REVIEW`: assigned reviewer has opened the case; no data mutation implied.
- `REVIEWED_APPROVED`: reviewer resolved required decisions and a new validation pass is complete.
- `REVIEWED_ABSTAINED`: reviewer confirms insufficient evidence; case remains excluded from calculation.
- `CALCULATED`: a calculation version has completed from an approved handover.

Transitions are explicit and evented. New cases may enter `AUTO_PASSED`, `NEEDS_REVIEW`, `BLOCKED`, or `IN_REVIEW` according to the validation and review gates. `AUTO_PASSED` may proceed to calculation; `NEEDS_REVIEW` enters reviewer handling before approval; `BLOCKED` cannot transition directly to `CALCULATED`. A review action creates new state/version; the AI extraction is immutable. Human override requires authenticated actor, reason enum, free-text rationale, evidence citation (or explicit `no_additional_evidence` rationale), timestamp, and changed field path. Review reason examples: `SOURCE_CORRECTION`, `VARIANT_SELECTION`, `SCENARIO_SELECTION`, `UNIT_MAPPING`, `BOUNDARY_MAPPING`, `INDICATOR_MAPPING`, `BRIDGE_PROPERTY`, `CATEGORY_CLASSIFICATION`, `METHOD_SELECTION`, `ALLOCATION_BASIS`, `INCLUSION_EXCLUSION`, `OTHER`.

## 3. Wireframe and component contract

```text
+---------------------------+----------------------------------------------+
| Case queue                | Case: row-123 / product / state             |
| filters: category, status |                                              |
| risk, project, assignee   | [Source viewer]       [Evidence / fields]    |
|                           | PDF page + crop      raw -> proposed mapping |
|                           | bounding-box overlay citations and confidence|
|                           |                                              |
|                           | [Decision panel]      [Calculation impact]   |
|                           | accept / edit /       blocked reason, affected|
|                           | abstain + reason      tCO2e and prior version |
+---------------------------+----------------------------------------------+
| Event timeline / extraction attempts / skill and schema versions        |
| Recalculate (new version) | Replay | Export JSON-LD | Compare versions     |
+-------------------------------------------------------------------------+
```

Required components:

1. **Queue:** filter by project, document category, severity/state, reason, and assignment; show case age and impact.
2. **Source viewer:** original page/document, cited crop and box overlay; HTML/XLSX equivalent source location; zoom and page navigation.
3. **Evidence panel:** raw text/value, parsed value, canonical mapping, unit, indicator, boundary/scenario, match candidates, citation, parser and skill versions.
4. **Decision panel:** accept, edit, select alternative, or abstain; required reason enum and justification; edits validated against schema.
5. **Impact panel:** why blocked/referred, affected ledger rows, current and prospective calculation values, compatibility warnings.
6. **Event timeline:** extraction attempts, validation/judge findings, reviewer actions, calculations, exports, hashes.
7. **Replay controls:** recalculate from a selected immutable state version; compare results; never overwrite prior versions.
8. **Project/data flow:** folder and ledger selectors, ingestion inventory, row validation, pairing queue, and explicit stage status/blockers.
9. **Annotation workspace:** source-grounded field labeling, expected abstention/exception, annotation version/pass history, and separation from prediction/review events.
10. **Evaluation controls:** model-tier registry selection, external-processing authorization display, split/configuration selection, explicit start/cancel/retry actions, and immutable run IDs.
11. **Metrics and run comparison:** tier, field, document class/type, and run breakdowns for quality, critical safety errors/referrals, calculation/replay, latency, active review labor, model cost, and lineage completeness; show denominators, evidence class, and `NA`/`NOT RUN` explicitly.
12. **Results/calculation:** deterministic formula trace, category/method strata, exceptions, project totals where compatible, and source-to-result navigation.

Any source folder change, ledger change, annotation edit, skill/prompt change, model setting change, or analysis-plan change creates a new versioned input/run identity. Do not launch model work as an implicit consequence of rendering or changing a widget. Review corrections and gold labels use distinct actors, event types, stores, and permissions.

## 4. Decision/event record

For every Cat1/2 result, event lineage must include the reporting-year basis; Cat1/Cat2 accounting-policy classification and approver; method-selection rationale/alternatives, screening or significance basis, source-data-quality evidence and method-policy version; any line quantity split, extrapolation coverage, category subtotal membership, and boundary/GWP compatibility decision; factor suitability/boundary; allocation and component exclusions for hybrid results; and any spend inflation/FX normalization factors. Never hide a choice in defaults or derived code. Each decision event contains `event_id`, `event_type`, `case_id`, `project_id`, `actor_type` (`system`, `model`, `reviewer`, `importer`), `actor_id`, UTC timestamp, prior state hash, new state hash, field paths, prior/new values, reason code, rationale, evidence/citation IDs, model/provider/version if applicable, prompt/skill/schema hashes, calculation impact references, and parent event IDs. Secrets and credentials are prohibited.

Events are append-only. Corrections to an event are new events referencing the corrected event; storage policy must protect prior bytes from ordinary application writes. Each event is canonicalized and hashed; periodic manifest roots may chain event hashes. This is tamper-evident application lineage, not a claim of legally qualified electronic signature or external timestamping.

Input quality control and manipulation limits are first-class timeline items: parser/OCR warnings, missing or contradictory evidence, normalization transformations, excluded fields, unresolved uncertainty, and any reviewer cleanup are recorded with before/after values and citations. Supplier targets, plans, baseline years, verification/assurance claims, and supporting documents may be stored as separate contextual evidence records. The application can expose their provenance and stated verification status, but it does not attest that supplier targets are credible or assurance-ready.

## 5. JSON-LD assurance manifest

The export uses JSON-LD 1.1 with a controlled, versioned context. Minimum top-level fields:

```json
{
  "@context": {"@version": 1.1, "@vocab": "urn:scope3:vocab:v1#"},
  "@id": "urn:scope3:calculation:uuid",
  "@type": "CalculationRun",
  "manifestVersion": "1.0",
  "createdAt": "ISO-8601 UTC",
  "projectId": "project-id",
  "sourceDocuments": [{"documentId": "id", "sha256": "...", "mediaType": "application/pdf"}],
  "ledgerRows": [{"ledgerRowId": "id", "sourceHash": "...", "sourceLocation": "row/cell"}],
  "parseRuns": [{"parser": "Docling/PyMuPDF/OCR", "version": "...", "artifactHash": "..."}],
  "modelRuns": [{"provider": "...", "modelDigest": "...", "temperature": "0", "seed": null, "promptHash": "..."}],
  "skillRuns": [{"skillId": "construction_epd", "version": "...", "sha256": "..."}],
  "rawExtraction": {"extractionId": "...", "contentHash": "..."},
  "judgeAndValidation": [{"attempt": 1, "rubricVersion": "...", "criteria": [], "result": "..."}],
  "decisions": [{"eventId": "...", "actor": "...", "reason": "...", "rationale": "...", "evidenceIds": []}],
  "categoryAndMethodDecisions": [{"category": "...", "reportingYear": 0, "method": "...", "rationale": "...", "policyVersion": "...", "eventId": "..."}],
  "calculation": {"handoverHash": "...", "calculatorVersion": "...", "unitRegistryHash": "...", "formulaTrace": [], "resultKgCO2e": "...", "resultTCO2e": "..."},
  "priorManifest": null,
  "manifestSha256": "..."
}
```

The real context is pinned locally or by content hash; the illustrative context URI above is not an instruction to depend on a mutable remote context during replay. Include complete extraction and evidence records or immutable content-addressed references. Include inference settings actually available; represent unavailable seed/logprobs as null, never fabricate them. A manifest hash must be computed over canonical JSON-LD serialization with the hash field omitted, and the canonicalization algorithm/version recorded.

## 6. Auditor replay and access

Replay resolves document/ledger bytes by hash, parser artifact, extraction and skill versions, reviewer event sequence, handover, and calculator configuration. If a source or model is unavailable, replay reports the limitation and can still recompute the deterministic calculation from the stored handover. Roles: reviewer (resolve cases), auditor (read/replay/export), administrator (configure models/skills/users). Authorization checks apply to project data and exported source evidence. Access events are logged.

## 7. Acceptance criteria

Users can navigate from result to ledger row, selected metric, citation crop, and all decisions. The app prevents mutation of original extraction and prior calculation versions. Every override has required actor/reason/rationale/evidence fields. JSON-LD export validates against the versioned context/schema and hashes reproducibly. Replay explains unavailable artifacts rather than silently substituting current versions.
