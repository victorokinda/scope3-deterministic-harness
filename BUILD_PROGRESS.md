# Build Progress

| Phase | Status | Branch/commit/tag | Gate evidence | Open items |
|---|---|---|---|---|
| 0 — Foundation | Implemented; gate evidence incomplete | `build/phase-0-foundation` / `9f1b8ce` / `v0.1-phase0` | Foundation/model/config changes are committed and tagged. Required command outputs and fixture inventory are not recorded in Git. | The Phase 0 commit is not an ancestor of the current branch. Reconcile its contracts with the calculator branch; commit the Phase 0 manifests/tests/schemas currently in the working tree; record required gate results and reviewer sign-off. |
| 1 — Calculator | Implemented; gate evidence incomplete | `build/phase-2-ingestion` / `e9c0aec` | Calculator, unit/bridge/module logic, schemas, and tests are committed. Required command outputs, 100% line/branch coverage, and 100-run replay/hash evidence are not recorded in Git. | Record the Phase 1 gate results and reviewer sign-off; resolve any failures before treating the gate as passed. |
| 2 — Ingestion | Not started | `build/phase-2-ingestion` (current branch) | — | Implement ingestion per the Phase 2 prompt and record its gate evidence. |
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

### Phase 2 — Ingestion (next)

- **Decision:** proceed to ingestion after reconciling the foundation contracts and recording the outstanding Phase 0/1 gate evidence. Keep ingestion offline by default and use checked-in synthetic fixtures as specified in `specs/prompts/phase_2_document_ingestion.md`.
- **Current boundary:** the current branch is named `build/phase-2-ingestion`, but its latest commit is the Phase 1 calculator commit. Branch naming alone does not establish Phase 2 implementation or gate completion.
