# SPEC_01 — Ingestion and Preprocessing

**Version:** 1.3 (0.2 build)
**Status:** Contract baseline

**Tier 3B master mapping:** Stage 1 module; T3B-01 master specification; see [Tier 3B contract crosswalk](RESEARCH_REQUIREMENTS_TRACEABILITY.md#tier-3b-master-specifications-mapped-to-contracts).

**Supporting Tier 3A requirements:** Stage 1 module; requirements `Q01_ROLE`, `Q02_CAPACITY`, `Q02_FOLLOWUP`, `Q02_ERP`, `Q04_HETEROGENEITY`, `Q04_COMPARABILITY`, `Q07_SUPPLIER_CAPACITY`, `Q11_CONTRACT_LEVERAGE`, `Q11_DECENTRALIZED_BUYING`, `Q11_CHANGE`, `Q06_WORKLOAD`, `Q12_REGULATION`, `Q12_ACTION`.

## 1. Scope

Ingest construction/industrial EPD PDFs, equipment PCF/Product Environmental Report PDFs, and supported HTML/XLSX reports, plus procurement activity ledgers in CSV/JSON. Preserve original bytes, parsing metadata, table structure, and evidence locations. Parsing success never implies environmental-data validity.

## 2. Input contracts

### 2.1 Source document

Required registry fields: `document_id` (stable UUID/ULID), `sha256` (64 lowercase hex), `original_filename`, `media_type`, `byte_length`, `ingested_at` (UTC), `source_uri` or upload actor, `document_category` (`construction_epd`, `it_equipment_pcf`, `unknown`), `parser_name`, `parser_version`, `parse_status`, and `artifact_uri`. Optional metadata: issuer, program operator, report title/ID, manufacturer, manufacturing site, product/model, geography, publication/validity dates, standard/method, language, and supersedes relation. Unknown metadata is null, never guessed.

### 2.2 Procurement ledger row

CSV uses UTF-8; JSON is an array of objects. Header names map through an explicit versioned mapping file. Required logical fields: `ledger_row_id`, `project_id`, `supplier_id` (nullable), `description`, `quantity` (decimal string), `purchase_unit` (raw string), `purchase_date` (nullable ISO date), and `currency` (nullable ISO 4217 code). Required for Cat1/2 calculation: reporting year. Preserve purchase date and capture acquisition date/year when available. Optional: manufacturer, product/model/SKU, site, PO/invoice reference, mapped document IDs, parent row, category, allocation percentage, spend amount/currency where available, source file/row citation, and accounting classification/policy reference. Category 1 versus Category 2 must follow the reporting entity’s own financial-accounting procedure and be approved in a linked decision; do not infer capitalization from item text. Keep purchase, invoice, and acquisition dates distinct when they differ. Preserve raw row values and original row number. Reject duplicate IDs, non-finite quantities, and unparseable records; report row-specific errors. Do not assume a missing document mapping.

### 2.3 Supported input and idempotency

Fingerprint raw document bytes with SHA-256 before parsing. Re-ingestion of the same hash under the same parser/configuration returns the existing immutable parse artifact and links the new intake event. A different parser version/configuration creates a new parse run linked to the same document hash. HTML is captured with retrieval time, canonical URL, and content hash; XLSX retains workbook hash, sheet/cell coordinates, and formulas plus displayed values where relevant. Reject unsupported or unsafe files with typed errors; never execute macros or embedded scripts.

## 3. Parsing pipeline

1. Validate file type/size and calculate source hash.
2. Register immutable document and intake event.
3. Extract native text/layout using Docling and/or PyMuPDF; record exact versions/configuration.
4. For scanned pages or unreliable table structure, run configured OCR/layout fallback. Record fallback engine, version, page, and confidence. Preserve all competing parse artifacts.
5. Serialize page blocks and tables to structured JSON; retain row/column spans and multi-level headers. Do not flatten tables as the only representation.
6. Detect page rotation and normalize evidence coordinates into the canonical unrotated PDF-point page frame. Preserve original parser frame and transformation metadata.
7. Detect possible cross-page table continuations using header/column congruence. Stitch only when deterministic checks pass; otherwise keep page tables separate and raise `TABLE_CONTINUATION_AMBIGUOUS` for review.
8. Segment likely metadata, product description, declared unit, technical properties, LCIA/impact results, methodology, scenario, and validity sections. Segmentation is a retrieval aid, not a claim that a value is verified.

Cache parse artifacts by document hash + parser/configuration digest + OCR configuration. Cache invalidates on parser/model/config changes; skill changes do not force document reparsing.

Intake must fit mixed data-access conditions: permit direct ledger uploads, user-supplied supplier documents, and captured public supplier disclosure URLs; do not make ERP connectivity or supplier follow-up a precondition. ERP connectors are optional adapters against the same ledger contract and must record connector/version, mapping configuration, and operational cost when used in a pilot. A public source may substitute for an internal relationship handoff only when its identity, retrieval date, content hash, and applicable product/site are retained. Missing supplier data is an explicit gap, not a reason to invent values.

The project/user context may include `intended_user_role`, `decision_purpose`, `reporting_framework`, `jurisdiction`, `industry_profile`, `procurement_owner`, `supplier_relationship_context`, and `source_access_route`. These are optional contextual fields with provenance; they do not enter calculator arithmetic. Business relationship, supplier capacity, cost allocation, and regulatory momentum are not inferred from the document.

## 4. Evidence coordinate contract

Canonical PDF coordinates are points in the unrotated page coordinate frame with origin at top-left, x increasing right, y increasing down. Each box is `[x0, y0, x1, y1]`, finite, nonnegative, `x1 > x0`, `y1 > y0`, and within page bounds after normalization. Preserve the raw parser box/frame and any affine rotation transform. Normalized `[0,1000]` coordinates may be derived for UI transport but are never the sole stored evidence.

```json
{
  "document_id": "uuid",
  "sha256": "64-hex",
  "page_number": 4,
  "coordinate_space": "pdf_points_unrotated_top_left",
  "page_width": 612.0,
  "page_height": 792.0,
  "bbox": [72.0, 144.0, 210.0, 161.0],
  "source_artifact_id": "parse-run-or-artifact-id",
  "element_id": "table-4-cell-r7-c3",
  "text_excerpt": "GWP-total 1.42E+02 kg CO2 eq.",
  "table_id": "table-4",
  "row": 7,
  "column": 3
}
```

HTML evidence references canonical URL, captured content hash, DOM selector or text offsets, and visible table/row/cell indices when available. XLSX evidence references workbook hash, sheet name, cell/range, formula, displayed value, and number format.

## 5. Quality and exception behavior

`PARSE_UNSUPPORTED_FORMAT`, `PARSE_ENCRYPTED_DOCUMENT`, `PARSE_FAILED`, `OCR_REQUIRED`, `OCR_LOW_CONFIDENCE`, `TABLE_STRUCTURE_UNRELIABLE`, `TABLE_CONTINUATION_AMBIGUOUS`, `COORDINATE_INVALID`, `SOURCE_CHANGED`, `LEDGER_ROW_INVALID`, `LEDGER_DUPLICATE_ID`. Errors retain source hash and location where available. Parse warnings do not mutate source data. Low-quality parsing blocks automatic acceptance of numeric table values until reviewed or supported by a separately validated source citation.

## 6. Acceptance criteria

- Source bytes hash deterministically; duplicate intake is idempotent.
- Every parsed element links to document hash, parser run, page/sheet, and location.
- Table structure retains headers, spans, and cell identity.
- Coordinate transformations are replayable and validate against page bounds.
- Ledger errors are row-addressable; raw quantity and unit strings remain intact.
- Parser/config upgrades produce new runs and do not overwrite prior artifacts.

## 7. Category 1/2 calculation metadata

Ledger normalization must retain reporting year, purchase/acquisition timing, line-level accounting classification basis and decision-event reference, and spend/currency values where supplied. These fields support method selection and Cat2 acquisition-year recognition; ingestion records evidence and does not determine accounting treatment. For Cat1, the activity basis is purchased/acquired quantity in the reporting year. If an operationally consumed quantity is used as a proxy, preserve its period and inventory/stock reconciliation; flag it when it does not represent reporting-year purchases. Missing or contradictory category/year evidence is explicit and routes for review.

## 8. Phase 2 adapter serialization decisions

The concrete local adapter, cache, header-map, coordinate, and persistence choices for this implementation are recorded in [`INGESTION_ADAPTER_DECISIONS.md`](INGESTION_ADAPTER_DECISIONS.md). Structured parser, captured HTML, workbook, and header-map wire formats are versioned under `specs/contracts/`. Those serialization choices preserve this specification's invariants: no remote fetch, no source-code execution, immutable artifacts, raw-value retention, explicit versioning, and review on uncertainty. They do not relax evidence or calculation gates.

## 9. Evaluation source retention

Evaluation eligibility does not depend on a document having free-use or redistribution rights. The project may process a source only through an authorized access route and must record the source/terms status, access basis, hash, and restrictions. Keep local source copies in a project-configured access-controlled workspace when needed for parsing and replay; keep that workspace outside Git. Store the retention rule and export policy with the project/run metadata. Do not bundle raw source files into reports or comparison archives by default; include content hashes and local/content-addressed references. Retain the source while its run is designated replayable, and require a configured retention period or explicit project-owner disposition before purging it. A missing source after purge must be reported as unavailable; deterministic replay from a stored validated handover may still proceed.
