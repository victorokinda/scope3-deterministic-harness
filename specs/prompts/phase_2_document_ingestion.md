# Phase 2 Coding Agent Prompt — Ingestion and Parsing

```markdown
# Phase 2: Document Ingestion, Fingerprinting & Layout-Aware Parsing

## @Context / Contract References
Read `specs/SPEC_00_Vision_Goals_and_Architecture.md`, `SPEC_01_Ingestion_and_Preprocessing.md`, `SPEC_02_KIE_and_Climate_Reasoning.md`, `SPEC_04_HITL_User_Interface_and_Audit_Lineage.md`, and `RESEARCH_REQUIREMENTS_TRACEABILITY.md`. Inspect Phase 0 ingestion models, Phase 1 exceptions/calculator boundaries, CLI, parse cache, and existing fixtures. Do not assume files exist: create missing modules at the paths below.

## Task & Implementation Instructions
Implement `src/ingestion/fingerprint.py`, `registry.py`, `parsers.py`, `coordinates.py`, `tables.py`, `sections.py`, `ledger.py`, and `cache.py`.

1. `sha256_file(path: Path) -> str` streams bytes and returns a lowercase SHA-256. Register immutable document metadata before parse; idempotency key is document hash + parser/config digest + OCR configuration. Parser upgrades create new runs, never overwrite old artifacts.
2. Implement Docling/PyMuPDF adapters behind a stable `DocumentParser` protocol. Preserve ordered blocks, page/table/cell IDs, multirow headers, spans, raw text, parser confidence, standard/category metadata, and source coordinates. Record exact engine/version/configuration. Keep native and OCR parse outputs as separate artifacts.
3. Normalize PDF boxes to unrotated PDF points `[x0,y0,x1,y1]`, top-left origin, retaining original frame and rotation transform. Reject out-of-page, nonfinite, inverted boxes. Normalized 0–1000 boxes are derived only.
4. Stitch a cross-page table only when repeat/header and column structure checks pass. Otherwise return separate tables and `TABLE_CONTINUATION_AMBIGUOUS`. OCR/parse uncertainty must be visible; do not accept uncertain numeric cells automatically.
5. Segment metadata, product identity/variants, declared unit, conversion properties, LCIA/PCF values, method, scenario, boundary, and validity sections without implying that segmentation verifies the claim.
6. Load CSV/JSON procurement rows using an explicit versioned header map. Preserve raw values and row number. Validate ID uniqueness, finite Decimal quantity, unit string, reporting year, spend/currency when supplied, purchase/acquisition dates, and citations. Preserve accounting classification and policy evidence; do not infer Cat1/Cat2. Return row-addressable errors; never assume an absent EPD mapping.
7. Accept captured public HTML and XLSX through safe adapters: persist retrieval time/URL/hash or workbook/sheet/cell/formula/displayed value. Never execute scripts/macros. Do not make ERP access or supplier outreach a prerequisite.
8. Add `scope3-harness ingest document|ledger` and `scope3-harness inspect` with machine-readable result modes and meaningful exit codes. Offline tests must not fetch URLs.
9. Create synthetic native/scanned layout test PDFs locally for parser behavior. Do not label them real EPDs. Use real reports only after project authorization and record provenance, access/rights status, retention, and storage controls; free-use rights are not required for evaluation. If no reviewed real reports exist, record that real parsing accuracy remains unvalidated.

## Strict Guardrails & Anti-Patterns
- Never allow LLMs to calculate, convert units, or infer table numbers during ingestion.
- Never swallow parse errors, silently select one parser output, or use fake bounding boxes as source evidence.
- Never invent product data, EPD values, boundaries, density/grammage, or real gold labels.
- Never execute source scripts/macros or silently use network access.
- Never stub parsing behavior with `pass`, `TODO`, or a happy-path constant. Unsupported formats return typed errors.

## Test-First / Verification Loop
Add focused tests first, then run `pytest tests/unit/test_fingerprint.py tests/unit/test_coordinates.py tests/unit/test_ledger.py tests/integration/test_ingestion.py -q`; `ruff check src tests`; `mypy src`; `scope3-harness ingest document tests/fixtures/synthetic/clean_epd.pdf`; `scope3-harness ingest ledger tests/fixtures/synthetic/ledger.csv`. Verify duplicate idempotency, parser version invalidation, row-specific errors, coordinate validation, and no external network dependency. Fix failures and rerun all gates.

## Phase Completion Summary
Report parsers/adapters and versions, hash/idempotency behavior, coordinate frame, fixture provenance, command results, parse exceptions, and limitations of absent real gold documents.
```
