# Build Progress

| Phase | Status | Branch/commit/tag | Gate evidence | Open items |
|---|---|---|---|---|
| 0 — Foundation | Implemented; gate evidence incomplete | `build/phase-0-foundation` / `9f1b8ce` / `v0.1-phase0` | Foundation/model/config changes are committed and tagged. Required command outputs and fixture inventory are not recorded in Git. | The Phase 0 commit is not an ancestor of the current branch. Reconcile its contracts with the calculator branch; commit the Phase 0 manifests/tests/schemas currently in the working tree; record required gate results and reviewer sign-off. |
| 1 — Calculator | Implemented; gate evidence incomplete | `build/phase-2-ingestion` / `e9c0aec` | Calculator, unit/bridge/module logic, schemas, and tests are committed. Required command outputs, 100% line/branch coverage, and 100-run replay/hash evidence are not recorded in Git. | Record the Phase 1 gate results and reviewer sign-off; resolve any failures before treating the gate as passed. |
| 2 — Ingestion | Implemented; automated gates passed | `build/phase-2-ingestion` / working tree based on `9309fa9` | Phase 2 focused tests: 15 passed; full suite: 57 passed; Ruff and mypy clean; offline document/ledger ingest and contract CLI gates passed. | Docling/OCR adapter is implemented but was not runtime-exercised because the optional Docling stack is not installed; no reviewed real EPD/PCF corpus exists, so real parsing accuracy remains unvalidated. |
| 3 — KIE and skills | Not started | — | — | — |
| 4 — Judge and triage | Not started | — | — | — |
| 5 — Pipeline and lineage | Not started | — | — | — |
| 6 — HITL and evaluation | Not started | — | — | — |

## Phase decision and evidence log

### Phase 0 — Foundation

- **Date / reference:** 2026-11-17; commit `9f1b8ce7d91b198914cef34652996f12c706d447`, tagged `v0.1-phase0` on `build/phase-0-foundation`.
- **Implemented interfaces:** expanded configuration and Pydantic model contracts for calculation, extraction, ingestion, and lineage. The commit also updates the fixture provenance guidance. Its seven-file diff does not include the full Phase 0 deliverable list (for example, generated schemas, fixture manifests, and the specified Phase 0 test files).
- **History note:** this commit is based on `130f44c` but is not in the ancestry of the current `build/phase-2-ingestion` branch. The current branch has a separate evolution of the contracts; compare/reconcile before relying on the Phase 0 tag as the contract baseline for later phases.
- **Fixtures / limitations:** fixture guidance says there is no reviewed real EPD/PCF gold set and requires synthetic labeling and provenance/adjudication for future real data. The tagged commit does not contain the five specified synthetic fixture manifests.
- **Gate / review:** the Phase 0 prompt requires focused model/config/CLI pytest, Ruff, mypy, `scope3-harness --version`, and `scope3-harness contracts validate`. No output for these commands or reviewer sign-off is present in the inspected Git history. The tag establishes a release point, not proof of those checks.
- **Next gate:** reconcile contract versions and commit the outstanding Phase 0 artifacts; attach exact command results and reviewer sign-off before declaring the Phase 0 gate evidenced.

### Phase 1 — Deterministic calculator

- **Date / reference:** 2026-11-18; commit `e9c0aecf94bc017cc5bb6facfd3b0ae276af1266` on `build/phase-2-ingestion`, based on `130f44c`.
- **Implemented interfaces:** added Decimal/Pint unit handling, physical conversion bridges, lifecycle aggregation, calculator engine/results, CLI, calculation contracts and JSON Schemas, plus unit and property test files. The commit message is “feat: add deterministic Scope 3 calculator and count bridges.”
- **Fixture provenance:** calculation tests and fixtures are synthetic by project policy; no reviewed real EPD/PCF benchmark is included. The commit does not add a fixture manifest set proving the full Phase 1 acceptance scenarios.
- **Gate / review:** the Phase 1 prompt requires focused tests with calculator line and branch coverage, Ruff, mypy, `scope3-harness calc fixture clean-a1-a3`, and 100 identical executions with canonical result/hash equality. These outputs and reviewer sign-off are not recorded in the inspected history. Do not infer a passing gate from the presence of test files or the commit.
- **Next gate:** preserve the exact test, coverage, lint, typecheck, CLI, and replay outputs with reviewer sign-off; address any failures before treating Phase 1 as gate-complete.

### Phase 2 — Ingestion

- **Date / reference:** 2026-11-18; working tree on `build/phase-2-ingestion`, based on commit `9309fa9` (Phase 2 changes are not committed).
- **Implemented files:** `src/ingestion/fingerprint.py`, `registry.py`, `parsers.py`, `coordinates.py`, `tables.py`, `sections.py`, `ledger.py`, and `cache.py`; `src/ingestion/sources.py`; `src/models/ingestion.py`; `src/cli.py`; Phase 2 unit/integration tests and local fixtures. Added PyMuPDF and `openpyxl` to the `ingestion` extra, isolated Docling in the separate `docling` extra, added `pycountry` as a core dependency for ISO 4217 checking, and added `jsonschema` to dev dependencies for contract validation tests. CI installs `dev` plus `ingestion` so its test suite exercises the native parser and XLSX adapter.
- **Contracts and decisions:** added versioned schemas for parsed layout artifacts, captured HTML/XLSX, and ledger header maps; updated DocumentRegistry, PageSpanBox, and ProcurementRow schemas to v1.1.0. `specs/INGESTION_ADAPTER_DECISIONS.md` records PyMuPDF as default native parser, Docling as explicit local OCR/layout adapter, no-network captured-source policy, exact-match header mapping, table stitching rules, 100 MiB file cap, artifact digests, and UUIDv5 document IDs. SPEC_01 and the T3B-01 traceability row link to these decisions.
- **Fixture provenance / limitations:** `tests/fixtures/synthetic/clean_epd.pdf`, `scanned_layout.pdf`, and `ledger.csv` are synthetic adapter fixtures, not real EPD/PCF evidence or gold labels. PyMuPDF native parsing, OCR-required abstention on the scan, HTML script/hidden content filtering, and XLSX formula/displayed-value preservation were exercised. The Docling dependency was unavailable, so its engine integration was not runtime-tested. No rights-cleared reviewed real reports exist; real parsing accuracy remains unvalidated.
- **Gate evidence:** `uv sync --extra dev --extra ingestion` — passed; CI-equivalent `uv run ruff check src tests` and `uv run ruff format --check src tests` — passed; `uv run python -m mypy src` — passed (36 source files); `uv run pytest -q` — 57 passed. Previously recorded Phase 2 checks: focused ingestion tests — 15 passed; `scope3-harness --version` — `0.1.0`; `scope3-harness contracts validate` — 10 schemas validated; synthetic PDF and ledger ingest commands — exit 0; `scope3-harness inspect --json` — exit 0 with cached artifact listing. Phase 2 JSON Schemas are checked with `jsonschema` in integration tests.
- **Open work:** run a Docling/OCR smoke test in an environment with the optional Docling runtime; add real parsing benchmark reports only after rights review and independent adjudication. Phase 0/1 gate evidence remains open as recorded above.
