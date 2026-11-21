# Scope 3 Deterministic Divide Harness

## What problem this project addresses

Construction product declarations and IT equipment product reports describe emissions in different formats, units, lifecycle boundaries, product variants, and scenarios. A procurement ledger usually describes what was purchased in yet another format. Turning those sources into a Scope 3 estimate requires a person to locate evidence, decide whether the product matches, interpret the reported unit and boundary, reconcile quantities, calculate emissions, and retain an audit trail.

This project is a local Python workbench for that process. It is designed to reduce repetitive document review while making unsupported claims and calculations visible. It is an evaluation prototype and accounting aid, not an autonomous verifier or assurance opinion.

## How the system works

The core design is the **Deterministic Divide**: language models can locate and classify source claims, but the approved calculation is performed by versioned Python code using validated inputs, decimal arithmetic, and dimensional checks.

```mermaid
flowchart LR
    L[Procurement ledger] --> I[Ingest and hash]
    D[EPD / PCF / PER] --> I
    I --> P[Parse pages, tables, citations]
    P --> K[Extract claims with evidence]
    K --> V[Validate, judge, route]
    V -->|clear and supported| C[Deterministic calculator]
    V -->|ambiguous or unsupported| H[Human review]
    H -->|new versioned decision| V
    C --> R[Result and calculation trace]
    I --> A[Append-only run lineage]
    K --> A
    V --> A
    H --> A
    C --> A
```

In practice, the pipeline hashes and parses source documents and ledger rows; extracts product, unit, indicator, lifecycle, boundary, scenario, and bridge claims with citations; validates those claims; and routes hard failures or ambiguity to review. Only an eligible, typed handover reaches the calculator. Each material decision and calculation is recorded in a run manifest for verification and replay.

The calculator does not receive an LLM client and must not depend on network access. Missing or unsupported physical bridges remain exceptions or abstentions; the system must not invent a density or convert between incompatible dimensions.

## Current status

Phases 1–6 are implemented; see [BUILD_PROGRESS.md](BUILD_PROGRESS.md) for gate evidence and history caveats. Phase 0.2-A is merged to `main`. The 0.2-B branch/tag exists separately; current `main` now exposes project `evaluate run` and `list` through the C project runner. B still has material open requirements, so the [as-built record](docs/09_0.2_As_Built.md) remains DRAFT. The 0.2-C workbench and D reporting features are committed in current `main` history (PR #13; implementation commit `8de5f17`). The Phase 0 tag exists, but its commit is not in current `main` history.

The workbench supports local project creation, supported document intake and parsing, CSV/JSON ledger validation and pairing, append-only gold annotation passes, tier profile setup, explicit evaluation launch, review and validated calculation, metrics, run history, verification, and source-free report downloads. Model-backed execution requires complete pinned profiles, configured credentials, and an explicit launch; no provider was contacted for this build. Synthetic tests are workflow evidence, not real performance evidence. There is no reviewed real corpus, and held-out scoring remains gated.

## Get started

### Requirements and installation

- Python `>=3.11,<3.14` (the project declares Python 3.11–3.13).
- [`uv`](https://docs.astral.sh/uv/).
- Git and a shell at the repository root.

Install the core project and the extras used for development, native PDF/XLSX ingestion, the optional extraction adapter, and the Streamlit UI:

```sh
uv sync --extra dev --extra ingestion --extra extraction --extra ui
```

If local OCR/layout parsing through Docling is needed, install all extras instead:

```sh
uv sync --all-extras
```

Validate the checked-in contracts and see the available CLI commands:

```sh
uv run scope3-harness contracts validate
uv run scope3-harness --help
```

### Run the synthetic pipeline end to end

These commands use a bundled synthetic case. They make no model or network calls. Use a new run ID each time because run records are immutable and IDs cannot be overwritten.

```sh
RUN_ID="synthetic-smoke-$(date -u +%Y%m%d%H%M%S)"
MANIFEST="/tmp/${RUN_ID}.json"

uv run scope3-harness calc fixture clean-a1-a3
uv run scope3-harness extract fixture clean-a1-a3 --offline
uv run scope3-harness run --offline \
  --case clean-a1-a3 \
  --run-id "$RUN_ID" \
  --output "$MANIFEST"
uv run scope3-harness verify "$MANIFEST"
uv run scope3-harness replay "$RUN_ID"
```

The pipeline command should report `state=CALCULATED`; verification should report `manifest verified`; replay should print the stored handover hash and a result hash. The run is also saved under ignored `data/runs/`. The manifest above is written to `/tmp`. Both contain synthetic data only.

To inspect the evaluation plumbing, run one configuration or all four:

```sh
uv run scope3-harness evaluate --offline --config D --split synthetic
make ablation
```

These legacy commands inspect the registered synthetic fixtures and do not run a benchmark. For project-scoped evaluation, use the CLI or UI:

```sh
uv run scope3-harness evaluate run --project PATH --split development \
  --tier frontier_high --tier mid --tier low --skill construction_epd
uv run scope3-harness evaluate list --project PATH
```

The CLI uses the same runner as the UI. Caller-supplied skill snapshots and a frozen project-specific analysis plan remain open requirements; see the [A–D traceability checklist](docs/10_0.2_Requirement_Traceability.md).

### Open the local review workbench

For a headless launch check:

```sh
uv run scope3-harness ui-smoke
```

To launch the interactive local workbench:

```sh
make ui
```

The `ui` extra is required. Reviewer IDs in this local prototype provide event attribution; they are not authenticated identities or access controls.

The default project directory is `~/.local/share/scope3-harness/projects/default`, outside the repository. The UI accepts an editable local workspace path and offers native OS pickers for workspace and document folders and CSV/JSON ledger files. New workspaces include `raw_documents/` for source documents and `ledger/` for ledger inputs. Existing workspaces use `raw_documents/` when present, otherwise source documents in the workspace root; likely ledger files under `ledger/` are detected automatically, skipping generated `ledger/source/` and `ledger/rows/` artifacts. The document and ledger paths can be changed independently. A blank document folder inventories nothing (it does not fall back to the repository working directory). Native pickers open on the machine running Streamlit and require that machine to have a desktop session; paths and files are local to the Streamlit process. Source files are retained in the project workspace; exports omit source bytes and ledger rows by default. Complexity classes are project-configured after discovery, versioned, and locked when the family split is frozen.

## Optional provider configuration

The workbench supports OpenAI, OpenAI-compatible endpoints, local OpenAI-compatible endpoints, and explicit mock profiles. It stores only API-key environment-variable names, never credential values. Set the referenced variables in the launching shell; do not put secrets in project files. Remote processing requires project authorization and a separate explicit launch action. Provider/model IDs have not been exercised in this build.

## Common development commands

| Task | Command |
|---|---|
| Install every optional extra | `make setup` |
| Lint and format check | `make lint` |
| Type check | `make typecheck` |
| Run test suite | `make test` |
| Check deterministic-divide architecture guard | `make test-arch` |
| Run A–D synthetic evaluation inventory | `make ablation` |
| Run interactive UI | `make ui` |

The optional Docling parser has not been runtime-exercised according to the current progress record. A real-data parser or model evaluation has not been run.

## Repository map and data handling

| Location | What belongs there |
|---|---|
| `specs/` | Normative contracts, traceability, schemas, historical Phase 7 decisions, and 0.2 build decisions. Start with [specs/README.md](specs/README.md). |
| `specs/prompts/` | v0.1 implementation/readiness prompts. The 0.2 build prompts are linked from the build playbook. |
| `docs/` | Project background, architecture/orchestration guides, evaluation protocol, 0.2 build playbook, and corpus-agent instructions. |
| `src/` | Runtime code: ingestion, extraction, verification, triage, calculator, pipeline, lineage, UI, and evaluation plumbing. |
| `tests/` | Unit, integration, property, architecture-guard tests, and labeled synthetic fixtures. |
| `data/raw_epds/` | Local source-document area; keep raw/restricted documents out of Git unless separately approved. |
| `data/procurement_ledgers/` | Local ledger area; minimize and protect supplier or project data. |
| `data/ground_truth/` | Local annotation/label area; access-control real labels and preserve their version history. |
| `data/parsed_cache/` | Parser artifacts; cache identity depends on source and parser configuration. |
| `data/audit_manifests/` | Manifests or review artifacts; do not place credentials or unrestricted personal/supplier data here. |
| `data/runs/` | Local immutable pipeline runs; ignored by Git. |

The repository ignores local data by default. Evaluation does not require free-use rights, but source provenance, access basis, project authorization, restrictions, retention, and export handling must be recorded. Keep raw files in a project-configured access-controlled local workspace outside Git; reports do not include source bytes by default. See the [corpus acquisition instructions](docs/prompts/agent_corpus_acquisition.md) and [0.2 build decisions](specs/PHASE_8_0_2_BUILD_DECISIONS.md). Provider credentials and unminimized ledger rows should not be committed.

## Evaluation: where to start

Read the [evaluation protocol](docs/07_Evaluation_and_Ablation_Playbook.md) before acquiring or labeling cases. The [0.2 build playbook](docs/08_0.2_Evaluation_Build_Playbook.md) documents implementation and gates; the [as-built draft](docs/09_0.2_As_Built.md) and [A–D traceability checklist](docs/10_0.2_Requirement_Traceability.md) record actual behavior and remaining blockers. Reports and comparisons are generated only from saved artifacts. Metrics without suitable gold or calculation evidence remain `NA` or `NOT RUN`.
