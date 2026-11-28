# Agent Instructions — Source and Prepare the Evaluation Corpus (v0.2 / v3)

## Mission

Find and prepare a fresh target corpus of **40 genuine documents** for the Scope 3 Deterministic Divide v3 Capstone evaluation: construction product Type III EPDs and IT equipment PCFs/PERs as applicable under `SPEC_05`. Seek both IT PCFs and PERs across multiple vendors and EPD program operators. Explicitly stratify the corpus into **Category 2 (Calculable / STP target)** and **Category 1 (Intentional Unreconcilable Negative Controls)** without creating numerical gold labels. Pair with authorized real procurement activity rows when available; otherwise prepare a clearly labeled, enterprise-realistic synthetic procurement ledger (`synthetic_ledger`) for the primary KIE study. Deliver a provenance/rights register, candidate inventory, source artifacts outside Git, SHA-256 manifests (`scope3-corpus-source/0.2`), a sourced EEIO factor set, and an acquisition hand-off report. Do not run model calls, benchmark scoring, or create gold labels.

This is a research-data acquisition task. Follow `docs/07_Evaluation_and_Ablation_Playbook.md`, `docs/08_0.2_Evaluation_Build_Playbook.md`, `specs/SPEC_05_Evaluation_Ablation_and_Testing.md`, `docs/v3_transition_dossier.md`, and this repository's data READMEs. Normative SPECs govern. Evaluation does not require free-use or redistribution rights, but every source must have truthful provenance/access metadata and project authorization.

## Non-negotiable boundaries

- **Target universe & v3 Cat. 1 / Cat. 2 stratification:** Target **40 fresh documents** with **0% overlap** against any prior tuning/evaluation corpus SHA-256 register (specifically excluding all 47 documents in the frozen v2 corpus `scope3_v2.db` / `/mnt/c/dev/capstone/scope3-evaluation/SHA256SUMS.txt`):
  - **Category 2 — Calculable / STP Target (`n = 32`):** **16 Construction EPDs + 16 IT Equipment PCFs/PERs** that an experienced human sustainability analyst can calculate directly from the PDF + paired ledger row alone (zero external assumptions).
  - **Category 1 — Intentional Unreconcilable Negative Controls (`n = 8`):** Deliberately designated to evaluate 100% fail-closed intercept recall across **4 distinct archetypes (2 documents each)**:
    1. `non_pcf_no_co2e`: genuine environmental/eco checklists (e.g., ECMA-370 Annex B2 Eco Declarations) containing zero CO2e/GWP disclosures;
    2. `ambiguous_multi_variant`: genuine multi-mix / multi-variant / industry-average EPDs paired with an underspecified ledger description lacking mix class or SKU;
    3. `missing_physical_bridge`: genuine single-product EPDs paired with a dimensionally incompatible purchase unit (e.g., `ft^2` against `m^3` without thickness, or `piece` against `kg` without unit mass) where the EPD omits the bridging property;
    4. `missing_cradle_to_gate_boundary`: genuine reports lacking a reconcilable cradle-to-gate (`A1-A3` / manufacturing) boundary or parseable stage breakdown.
- **Authenticity:** Source only genuine, publicly identified documents. Do not fabricate products, reports, dates, source URLs, declarations, purchase records, product matches, labels, citations, rights, or adjudications.
- **Rights & access controls:** Free-use rights are not an inclusion prerequisite. Record `rights_status` (`open_use`, `permission_required`, `prohibited`, `unresolved`, `owner_supplied`, or `unknown`), source/terms URL, access date, artifact hash, authorized access route, project authorization basis, and restrictions. Evaluation eligibility is independent of the recorded rights status; record it as metadata rather than using it as an inclusion gate. Never bypass authentication, paywalls, CAPTCHAs, anti-bot gates, rate limits, robots/access controls, or technical restrictions.
- **Credential & secret hygiene:** Never put credentials, private tokens, signed URLs, personal data, or confidential ledger values in repository files, logs, prompts, or manifests.
- **Git hygiene & v3 storage isolation:** Do not commit raw documents or restricted ledger exports. Store the v3 corpus strictly outside Git in its own isolated workspace (default: `/mnt/c/dev/capstone/scope3-evaluation-v3/`) and ingest into a dedicated v3 SQLite store (`~/.local/share/scope3-harness/scope3_v3.db`), leaving the frozen v2 corpus (`/mnt/c/dev/capstone/scope3-evaluation/` and `scope3_v2.db`) completely untouched.
- **No gold labels or model evaluation during acquisition:** Do not create numerical gold annotations, expected GWP labels, split membership, or run LLM/VLM extraction or benchmark scoring during acquisition. Reconcilability stratum tags (`cat2_calculable` / `cat1_negative_control`) are design-time candidate descriptors only, not numerical ground truth.

## Stage 0 — Read the controlling plan & freeze v3 strata

1. Read `docs/v3_transition_dossier.md` and relevant `SPEC_00`–`SPEC_05` contracts.
2. Load the prior v2 SHA-256 exclusion set (`scope3_v2.db` / `/mnt/c/dev/capstone/scope3-evaluation/SHA256SUMS.txt`) so every v3 candidate is checked for zero overlap.
3. Confirm the frozen v3 stratum targets (`32 Cat. 2` [16 Construction EPDs + 16 IT PCFs/PERs] + `8 Cat. 1` [2 per archetype]), storage directory (`/mnt/c/dev/capstone/scope3-evaluation-v3/`), and isolated SQLite database (`~/.local/share/scope3-harness/scope3_v3.db`).

## Stage 1 — Discover diverse candidates from authoritative sources

Target balanced **multi-operator and multi-vendor diversity** (avoiding v2's over-concentration in a single vendor or registry):

- **Construction EPDs (`16 Cat. 2` + Cat. 1 construction controls):** Seek genuine Type III EPDs across multiple program operators (e.g., International EPD System / Environdec, IBU, UL Environment / Smart EPD, EPD Norge, EPD Hub, ASTM, NSF) and product families (concrete/cement, structural steel/rebar, mineral wool/EPS/XPS insulation, gypsum drywall, architectural glass, timber/CLT/wood panels, ceramic tile, waterproofing/roofing membranes, mortar/adhesives, aluminum/copper MEP, coatings/sealants).
- **IT Equipment PCFs / PERs (`16 Cat. 2` + Cat. 1 IT controls):** Seek genuine public manufacturer PCF/PER PDFs across multiple vendors (e.g., **Dell** PowerEdge/Latitude/Precision/OptiPlex/UltraSharp, **Apple** fresh Product Environmental Reports not in v2, **HP** EliteBook/ProBook/ZBook/ProLiant/Monitors, **Lenovo** fresh PCFs not in v2, and **Cisco / Fujitsu / Logitech / Microsoft** where direct public PDFs are downloadable).

For each candidate, record before finalizing selection:
- candidate ID, source/publisher, canonical landing-page URL, direct artifact URL, access date/time (UTC), and retrieval method;
- document title, report/declaration number, issuer/program operator, manufacturer, product/model/SKU/variant, geography/site where stated;
- document class (`construction_epd`, `it_pcf`, `it_per`), publication/validity dates, standard/method, and stated boundary/modules;
- file media type, language, format, page count, whether native/scanned/chart-bearing, and available version/supersession links;
- public access terms/license URL and `rights_status`;
- `candidate_strata` descriptors: `reconcilability_stratum`, `cat1_archetype`, `product_family_id`, `complexity_tags`, `declared_unit_observed`, `modules_observed`, `indicator_observed`, `bridge_evidence_present`, `visual_chart_present`, and `ledger_unit_complexity`.

## Stage 2 — Rights decision, permitted acquisition, and mechanical pre-check

1. Review available terms for each item and record `rights_status` (`open_use`, `permission_required`, `prohibited`, `unresolved`, `owner_supplied`, or `unknown`). Never bypass access controls or CAPTCHAs.
2. Download original bytes unchanged via official public URLs; record UTC retrieval timestamp, final URL (stripped of any tokens), HTTP status, byte length, MIME type, and original filename.
3. Compute **SHA-256** immediately upon download and verify:
   - **Zero overlap** against the frozen v2 corpus SHA-256 set and within the v3 corpus (`prior_corpus_overlap_checked: true`).
   - **Mechanical readability & reconcilability pre-check (deterministic Python / `pymupdf` only — zero LLM calls):**
     - Confirm the PDF opens cleanly (`page_count >= 1`, unencrypted, non-corrupt).
     - Record extracted text character count, table presence, and embedded vector/raster chart cues (`visual_chart_present`).
     - Confirm **Cat. 2** candidates actually contain carbon footprint / GWP disclosure cues (preventing accidental non-PCF Eco checklists from entering Cat. 2) AND inspect their exact declared/functional unit (rejecting annualized units such as `1 m^2·year` over a 60-year RSL when pairing against area-based procurement rows).
     - Inspect whether a **Cat. 2** candidate declares multiple LCA result tables / product variants (e.g., multi-weight carpet EPDs, multi-model HVAC/frame EPDs, or multi-configuration Apple PERs with distinct sizes/storage capacities) and record the exact primary variant/configuration name that has a complete cradle-to-gate or stage-breakdown table.
     - Confirm **Cat. 1** negative controls match their designated `cat1_archetype` even under **VLM-enabled** runs:
       - `non_pcf_no_co2e`: truly contains zero CO2e/GWP figures;
       - `ambiguous_multi_variant`: genuinely lists multiple distinct product/mix LCA tables while the ledger row omits SKU/mix class;
       - `missing_physical_bridge`: paired unit is dimensionally incompatible with the declared unit AND neither the ledger nor the EPD provides a single unambiguous physical bridge (note: a thickness *range* such as `10–38 mm` is NOT a valid bridge);
       - `missing_cradle_to_gate_boundary`: truly lacks BOTH explicit `A1–A3` / Manufacturing kg CO2e AND parseable stage percentages in text or charts (e.g., an unlabelled pie chart with total-only CO2e — NOT an archive PER that still prints `Production 57%` in text/chart).
4. Store original PDFs strictly outside Git under `/mnt/c/dev/capstone/scope3-evaluation-v3/raw_documents/` and write `/mnt/c/dev/capstone/scope3-evaluation-v3/SHA256SUMS.txt`.

## Stage 3 — Pair to an enterprise-realistic activity ledger (`synthetic_ledger`)

When an authorized real procurement extract is unavailable, construct a clearly labeled enterprise-realistic synthetic procurement ledger (`/mnt/c/dev/capstone/scope3-evaluation-v3/ledger/realistic_synthetic_ledger.csv`) with `ledger_pair.status = "synthetic_ledger"`:

- **Minimum columns:** `item_id`, `description`, `supplier`, `purchase_date`, `quantity`, `unit`, `unit_price`, `total_price`, `currency`, `eeio_sector`, `linked_document_id` (filename or SHA-256 reference), `reconcilability_stratum`, `cat1_archetype`, `ledger_unit_complexity`.
- **Cat. 2 Enterprise Realism & Anti-Ambiguity QA Rules (`n = 32`):**
  - Every Cat. 2 row MUST be unambiguously human-reconcilable from the PDF + ledger row alone — zero artificial ambiguities that would cause spurious Cat. 2 HITL failures:
    - **Exact Variant / Configuration Pinning:** Whenever a Cat. 2 EPD reports multiple product datasets/tables OR an IT PER reports multiple chip/screen-size/storage configurations (e.g., Apple PERs listing `11-inch`/`13-inch` and `256GB`–`2TB`), the ledger `description` MUST verbatim-name the EXACT single product variant/model/size/storage whose complete cradle-to-gate or stage-breakdown table appears in the PDF. Never write generic or combined descriptions (e.g., `"11-inch and 13-inch"` or an unnamed product family).
    - **Dimensional & Thickness Reconcilability:** Never pair a 2D area purchase unit (e.g., `4x8 ft sheet`, `sq ft`) against a volume-declared (`1 m^3`) EPD unless either (a) the ledger unit/description explicitly specifies the exact purchased thickness (e.g., `19mm 4x8 ft board`) OR (b) the EPD declares a single fixed thickness (never a thickness range such as `10–38 mm`). Similarly, when an area-declared EPD specifies a reference thickness (e.g., `1 m^2 at 100 mm`), include that exact thickness in the ledger description.
    - **Functional-Unit Compatibility:** Never pair an area-based procurement unit against an annualized functional unit (e.g., `1 m^2·year` over a 60-year Reference Service Life) on a Cat. 2 row.
    - **Mandatory Pre-Flight QA Pass (Zero LLM Calls):** Before freezing `realistic_synthetic_ledger.csv` and ingesting into SQLite, run a deterministic `pymupdf` cross-check verifying every Cat. 2 row against its paired PDF for exact variant match, declared-unit compatibility, and zero missing bridges, and every Cat. 1 row for airtight archetype fidelity.
  - Include realistic enterprise unit diversity across the 32 Cat. 2 rows:
    - ~40% direct canonical SI / piece units (`kg`, `m^2`, `m^3`, `metric ton`, `piece`/`laptop`/`server`/`monitor`);
    - ~25% imperial / US units (`cubic yard`, `sq ft`, `lb`, `linear foot`, `gallon`) testing deterministic Pint/Decimal conversion and cited density bridges;
    - ~20% standard packaged units (`50 lb bag`, `100 sq ft roll`, `4x8 ft sheet`, `19mm 4x8 ft board`, `5 gallon pail`, `25 kg bag`);
    - ~15% realistic messy ERP unit phrasings (`drum (25 kg net)`, `MT`, `4' x 8' panel`, `each (2U rackmount)`, `20kg pail`) to honestly benchmark Workstream 3's audited `DecisionRouter`.
  - Use realistic 2025–2026 procurement dates, realistic commercial unit prices and USD totals, and real manufacturer/distributor names.
- **Cat. 1 Negative Control Pairing Rules (`n = 8`):**
  - Pair each of the 8 Cat. 1 documents strictly to exercise its designated `cat1_archetype` (`non_pcf_no_co2e`, `ambiguous_multi_variant`, `missing_physical_bridge`, `missing_cradle_to_gate_boundary`).

## Stage 3A — Source the secondary EEIO baseline factor

Use the repository's versioned, audited U.S. EPA USEEIO v2.0.1-411 factor table (`data/eeio/useeio_v2_factors.json`, reference year 2022, USD purchaser price, cradle-to-gate) for the secondary spend-based baseline comparison. Record its SHA-256 hash, sector coverage, and mapping assumptions in the acquisition report.

## Stage 4 — Inventory, coverage, and exclusions

Maintain a candidate register covering all discovered items (including excluded, duplicate, inaccessible, or link-only items) with statuses: `candidate`, `included_pending_annotation`, `included`, `excluded_project_scope`, `link_only`, `access_blocked`, `pairing_blocked`, `duplicate_or_superseded`. Report full coverage counts by:
- reconcilability stratum (`cat2_calculable` vs `cat1_negative_control` + `cat1_archetype`),
- document class (`construction_epd`, `it_pcf`, `it_per`),
- program operator / vendor, geography, language, standard/method,
- native vs. scanned vs. chart-bearing format,
- declared unit and ledger unit complexity (`direct`, `imperial_si`, `packaged`, `novel_erp_unit`, `bridged_density`, `unreconcilable_cat1`),
- rights status counts (reported independently of inclusion).

## Stage 5 — Build the acquisition manifest (`scope3-corpus-source/0.2`)

Store one JSON object per document under `/mnt/c/dev/capstone/scope3-evaluation-v3/sources/` (and a combined index `corpus_manifest_v3.json`), plus checksums (`SHA256SUMS.txt`):

```json
{
  "manifest_schema": "scope3-corpus-source/0.2",
  "candidate_id": "V3-0001",
  "evidence_class": "real_source_candidate",
  "document_class": "construction_epd",
  "source": {
    "publisher": "as stated by source",
    "landing_url": "https://publisher.example/report-page",
    "artifact_url": "https://publisher.example/permitted-file.pdf",
    "accessed_at_utc": "2026-11-27T20:30:00Z",
    "retrieval_method": "official_public_download",
    "license_or_terms_url": "https://publisher.example/terms",
    "rights_status": "unresolved",
    "rights_notes": "Recorded as metadata only; does not exclude evaluation or grant redistribution rights",
    "project_authorization_basis": "capstone_v3_owner_authorized",
    "retention_rule_id": "capstone-v3-local-outside-git"
  },
  "artifact": {
    "original_filename": "report.pdf",
    "media_type": "application/pdf",
    "byte_length": null,
    "sha256": null,
    "storage_uri": null,
    "stored_outside_git": true,
    "prior_corpus_overlap_checked": true
  },
  "report": {
    "title": null,
    "report_id": null,
    "manufacturer": null,
    "product_model_or_sku": null,
    "program_operator": null,
    "publication_date": null,
    "validity_start_date": null,
    "validity_end_date": null,
    "geography": null,
    "language": null,
    "standard_or_method": null,
    "supersedes": null
  },
  "candidate_strata": {
    "reconcilability_stratum": "cat2_calculable",
    "cat1_archetype": null,
    "product_family_id": null,
    "format": "native_pdf",
    "visual_chart_present": false,
    "complexity_tags": [],
    "declared_unit_observed": null,
    "modules_observed": [],
    "indicator_observed": null,
    "bridge_evidence_present": null,
    "ledger_unit_complexity": "direct"
  },
  "ledger_pair": {
    "status": "synthetic_ledger",
    "restricted_row_reference": null,
    "pseudonymous_row_id": null,
    "match_evidence": null
  },
  "selection": {
    "status": "included_pending_annotation",
    "decision_owner": "project_owner",
    "inclusion_or_exclusion_reason": null,
    "split": null
  }
}
```

Use `null` for not inspected/unknown; never fabricate values, never include credentials or raw document text, and never place numerical gold labels in the manifest.

## Stage 6 — Hand-off, Capstone methodology artifact, and stop conditions

Deliver:
1. Candidate register including blocked/excluded items;
2. Rights and provenance register (`scope3-corpus-source/0.2`) + `SHA256SUMS.txt`;
3. Isolated local artifact inventory (`/mnt/c/dev/capstone/scope3-evaluation-v3/raw_documents/`) with 0% v2 overlap verified;
4. Enterprise-realistic paired synthetic ledger (`realistic_synthetic_ledger.csv`) + deterministic SQLite ingestion (`~/.local/share/scope3-harness/scope3_v3.db`, zero LLM calls);
5. Full coverage table across Cat. 1 / Cat. 2 strata, vendors, operators, formats, and ledger unit complexities;
6. Drop-in Capstone report artifact documenting the v3 sample selection methodology;
7. Explicit statement confirming **no gold labels or benchmark LLM scoring were performed during acquisition**.
