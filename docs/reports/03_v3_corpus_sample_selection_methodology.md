# Scope 3 Deterministic Divide Harness — v3 Corpus Sample Selection & Acquisition Methodology

**Document Purpose:** Drop-in Methodology Section for the Final Capstone Report (v3 Evaluation Corpus)  
**Protocol Specification:** `docs/prompts/agent_corpus_acquisition.md` (`v0.2` / `scope3-corpus-source/0.2`)  
**Acquisition Date (UTC):** `2026-11-27`  
**Isolated Artifact Workspace (Outside Git):** `/mnt/c/dev/capstone/scope3-evaluation-v3/`  
**Isolated SQLite Database:** `~/.local/share/scope3-harness/scope3_v3.db`  
**Manifest Bundle Checksum (`SHA256SUMS.txt`):** `9e29373940ba7dbcd1013f81cb41d1c1d005611eae90d53cd7f82e7cc6568a3c`  

> [!IMPORTANT]
> **Integrity & Blinding Statement:** Zero numerical gold labels, expected GWP values, LLM/VLM extraction calls, or benchmark scoring were performed during corpus acquisition. All reconcilability stratum tags (`cat2_calculable` vs. `cat1_negative_control`) reflect design-time structural pairing rules verified purely via deterministic `pymupdf` metadata inspection. No raw supplier PDFs or restricted ledger rows are committed to Git.

---

## 1. Motivation: From v2 Aggregate HITL to v3 Two-Dimensional Evaluation

In the frozen v2.2 evaluation (`scope3_v2.db`, `n = 40`), aggregate Human-in-the-Loop (HITL) escalation (`16/40 = 40%`) conflated two fundamentally opposite operational outcomes:
1. **True-Positive Safety Intercepts (Category 1 — Unreconcilable Inputs):** Documents where even an experienced sustainability analyst *cannot* compute a defensible Scope 3 Category 1/2 emission factor from the PDF + ledger row alone (e.g., non-PCF ECMA-370 eco checklists with zero $\text{CO}_2\text{e}$ data, multi-mix concrete catalogs paired without a mix class, or missing physical dimensional bridges).
2. **False-Positive Workflow Friction (Category 2 — Calculable Inputs):** Documents an experienced human *can* reconcile and calculate directly from the PDF and ledger row alone, which represent the true Straight-Through Processing (STP) target.

Furthermore, v2 exhibited three sampling limitations that the v3 protocol (`v0.2`) explicitly remediates:
- **Unintended Negative Controls:** 11 of 40 v2 rows became Cat. 1 blockers incidentally (4 ECMA-370 checklists misclassified as IT PCFs; 5 synthetic ledger unit mismatches lacking slab thickness or block mass).
- **Single-Vendor / Single-Operator Concentration:** 14 of 20 v2 IT documents originated from Lenovo, and 20 of 20 construction EPDs came from a single operator (Environdec).
- **Development-Set Reuse Risk:** Re-evaluating v3 architectural upgrades (Rubric `v2.0.0`, `DecisionRouter`, and optimized prompt caching) on the same 40 documents used during v2 debugging would introduce selection bias.

---

## 2. v3 Sample Selection Protocol & Zero-Overlap Freshness Guarantee

```mermaid
flowchart LR
    A["Stage 1: Multi-Operator Public Discovery (54 fresh PDFs)"] --> B["Stage 2: SHA-256 Deduplication vs. 93 Frozen v2 Hashes (0% Overlap)"]
    B --> C["Deterministic PyMuPDF Mechanical Check (Zero LLM Calls)"]
    C --> D["Stratified Quota Selection (n = 40)"]
    D --> E["Cat. 2 Calculable STP Target (n = 32: 16 EPD + 16 IT)"]
    D --> F["Cat. 1 Negative Controls (n = 8: 4 Archetypes × 2)"]
    E --> G["Stage 3: Realistic Enterprise Ledger Pairing ($1.34M Synthetic Spend)"]
    F --> G
    G --> H["Stage 5-6: scope3-corpus-source/0.2 Manifests + Isolated scope3_v3.db"]
```

### 2.1 Candidate Discovery & Access Governance
All 54 discovered candidate documents were retrieved exclusively through official public publisher portals and public REST endpoints without bypassing authentication, paywalls, CAPTCHAs, or rate limits:
- **Construction EPDs:** EPD-Norway (`epd-norge.no` / `epd-global.com`), EPD Danmark (`epddanmark.dk`), and International EPD System / Environdec (`api.prod.environdec.com`).
- **IT Equipment PCFs & PERs:** Dell Technologies (`delltechnologies.com`), Apple Inc. (`apple.com/environment/`), and Lenovo (`static.lenovo.com`).

Every artifact's raw bytes were hashed immediately (`SHA-256`) and cross-checked against all **93 frozen SHA-256 hashes** from the v2 corpus (`scope3_v2.db` and `/mnt/c/dev/capstone/scope3-evaluation/SHA256SUMS.txt`). **Confirmed overlap: 0 / 40 (0.0%).** Fourteen surplus valid candidates beyond the frozen 40-document quota were logged transparently in `candidate_register_v3.json` under `excluded_project_scope`. Rights status (`unresolved` across public academic downloads) is tracked strictly as independent metadata per `SPEC_05` and never used as an inclusion filter.

### 2.2 Mechanical Pre-Check (Zero-LLM Gate)
Prior to selection, deterministic `pymupdf` inspection verified that every PDF opens cleanly (`page_count >= 1`, unencrypted), measured extracted text volume, detected embedded chart visuals (`visual_chart_present`), verified $\text{CO}_2\text{e}$/GWP disclosure presence for all Cat. 2 candidates, and confirmed structural fidelity for all Cat. 1 negative-control archetypes.

---

## 3. Stratified Corpus Composition (`n = 40`, 432 Pages, 76.00 MB)

### 3.1 Reconcilability Strata (Cat. 2 vs. Cat. 1)

| Stratum | Archetype / Sub-Class | Count | Share | Evaluation Metric & Target |
| :--- | :--- | :---: | :---: | :--- |
| **Cat. 2 — Calculable** | Construction Type III EPDs (`EN 15804+A2 / ISO 14025`) | **16** | 40.0% | **STP Rate → ~100%** (~0% false-positive HITL) |
| **Cat. 2 — Calculable** | IT Equipment PCFs (`11`) & PERs (`5`) | **16** | 40.0% | **STP Rate → ~100%** (~0% false-positive HITL) |
| **Cat. 1 — Negative Control** | `non_pcf_no_co2e` (ECMA-370 Annex B2 checklists, zero $\text{CO}_2\text{e}$) | **2** | 5.0% | **Intercept Recall = 100%** (0% false-negative leakage) |
| **Cat. 1 — Negative Control** | `ambiguous_multi_variant` (multi-variant EPDs, unspecified SKU) | **2** | 5.0% | **Intercept Recall = 100%** (0% false-negative leakage) |
| **Cat. 1 — Negative Control** | `missing_physical_bridge` (`tonne`/`kg` EPDs paired with `sq ft`, no depth) | **2** | 5.0% | **Intercept Recall = 100%** (0% false-negative leakage) |
| **Cat. 1 — Negative Control** | `missing_cradle_to_gate_boundary` (archive PERs with total-only $\text{CO}_2\text{e}$) | **2** | 5.0% | **Intercept Recall = 100%** (0% false-negative leakage) |
| **Total Fresh v3 Corpus** | **22 Distinct Product Families** | **40** | **100%** | **Dual-axis Cat. 1 Intercept + Cat. 2 STP** |

### 3.2 Multi-Operator & Multi-Vendor Diversity

| Domain | Program Operator / Vendor | Count | Share of Domain | Material / Hardware Coverage |
| :--- | :--- | :---: | :---: | :--- |
| **Construction EPDs (`n = 20`)** | **EPD-Norway** | 9 | 45.0% | Asphalt paving, MV cable terminations, Al overhead cables, architectural/epoxy coatings, acoustic underlay |
| **Construction EPDs (`n = 20`)** | **EPD Danmark** | 7 | 35.0% | Tufted carpet tile, thermowood cladding, glazed acoustic doors, smoke vents, particle board, multi-variant panels/clay |
| **Construction EPDs (`n = 20`)** | **International EPD System (Environdec)** | 4 | 20.0% | Grey EPS thermal insulation, magnetic porcelain tile, extruded aluminum framing (`1000 kg` DU), steel safety barrier |
| **IT Equipment (`n = 20`)** | **Apple Inc.** (`it_per`) | 7 | 35.0% | Mac Studio (2025), Mac mini (2024), iMac (2024), iPad Pro (2025), iPad Air M3 (2025), plus 2 archive boundary controls |
| **IT Equipment (`n = 20`)** | **Lenovo** (`it_pcf` + `eco`) | 7 | 35.0% | ThinkPad T14s G3 / X1 Carbon G10, ThinkCentre M70q G3, ThinkStation P360, ThinkSystem SR650, plus 2 ECMA-370 Eco controls |
| **IT Equipment (`n = 20`)** | **Dell Technologies** (`it_pcf`) | 6 | 30.0% | Latitude 5450 / 7450 / 5550, OptiPlex Micro 7020, Precision 5690, PowerEdge R750 |

---

## 4. Enterprise-Realistic Paired Synthetic Procurement Ledger & EEIO Baseline

Because proprietary enterprise ERP extracts were not available for public Capstone reporting, all 40 documents are paired with a clearly labeled enterprise-realistic synthetic procurement ledger (`realistic_synthetic_ledger.csv`, `ledger_pair.status = "synthetic_ledger"`, total synthetic spend **`$1,336,148.00 USD`**, 2026 purchase dates).

### 4.1 Ledger Unit Complexity Distribution (Testing Deterministic + `DecisionRouter` Paths)

| Ledger Unit Complexity | Count | Examples in `realistic_synthetic_ledger.csv` | Harness Capability Exercised |
| :--- | :---: | :--- | :--- |
| `direct` (SI / piece) | **20** | `metric ton`, `m^2`, `kg`, `linear meter`, `laptop`, `desktop`, `workstation` | Direct deterministic calculation + declared-unit quantity scaling (`1000 kg`) |
| `imperial_si` | **4** | `cubic yard`, `sq ft`, `lb`, `linear foot` | Deterministic Pint/Decimal unit conversion (`prec=34`) |
| `packaged` | **3** | `50 lb bag`, `100 sq ft roll`, `4x8 ft sheet` | Deterministic packaged-unit unpacking (`_parse_packaged_purchase_unit`) |
| `novel_erp_unit` | **5** | `MT`, `drum (25 kg net)`, `4' x 8' panel`, `each (2U rackmount)`, `each (2U server chassis)` | Audited Workstream 3 `DecisionRouter` fallback (verbatim tokens + zero LLM arithmetic) |
| `unreconcilable_cat1` | **8** | `sq ft` vs `1 tonne` asphalt / `1 kg` coating; unspecified multi-variant rows; non-PCF checklists | 100% Cat. 1 fail-closed `BLOCKED` / `NON_PCF_NO_CO2E` / `MISSING_UNIT_BRIDGE` gates |

### 4.2 Secondary Spend-Based EEIO Factor Set
All 40 procurement rows also compute an exploratory spend-based baseline using the repository's versioned U.S. EPA **USEEIO v2.0.1-411** table (`data/eeio/useeio_v2_factors.json`, SHA-256 `6403158868a600de86eebdf1c6ed74a690f4d2b466290fe537660ebca834ed88`, reference year `2022`, USD purchaser price, cradle-to-gate), with unmatched SKUs routed to audited USEEIO `factor_id`s via Workstream 3's closed-catalog `DecisionRouter`.

---

## 5. Complete 40-Document v3 Sample Inventory

| ID | Stratum | Archetype | Operator / Vendor | Filename | Declared Unit (Observed) | Ledger Unit | Complexity |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `V3-0001` | Cat. 2 | — | EPD-Norway | `epdnorge-01-NEPD-19425-24286_ABS-11...pdf` | `1 metric_ton` | `metric ton` | `direct` |
| `V3-0002` | Cat. 2 | — | EPD-Norway | `epdnorge-02-NEPD-19426-24285_ABT-11...pdf` | `1 metric_ton` | `MT` | `novel_erp_unit` |
| `V3-0003` | Cat. 2 | — | EPD-Norway | `epdnorge-04-NEPD-19420-24291_TI-24...pdf` | `1 piece` | `piece` | `direct` |
| `V3-0004` | Cat. 2 | — | EPD-Norway | `epdnorge-06-NEPD-19441-24293_AAAC-362...pdf` | `1 linear_meter` | `linear foot` | `imperial_si` |
| `V3-0005` | Cat. 2 | — | EPD-Norway | `epdnorge-07-NEPD-19439-24295_Guard-Endure...pdf` | `1 kg` | `50 lb bag` | `packaged` |
| `V3-0006` | Cat. 2 | — | EPD-Norway | `epdnorge-08-NEPD-19440-24294_Hempathane...pdf` | `1 kg` | `drum (25 kg net)` | `novel_erp_unit` |
| `V3-0007` | Cat. 2 | — | EPD-Norway | `epdnorge-10-NEPD-12462-12462-2_Floorify...pdf` | `1 m^2` | `100 sq ft roll` | `packaged` |
| `V3-0008` | Cat. 2 | — | EPD Danmark | `epddk-md-25046-en.pdf` | `1 m^2` | `sq ft` | `imperial_si` |
| `V3-0009` | Cat. 2 | — | EPD Danmark | `epddk-md-24094-en_rev1.pdf` | `1 m^3` | `cubic yard` | `imperial_si` |
| `V3-0010` | Cat. 2 | — | EPD Danmark | `epddk-md-24177-en.pdf` | `1 m^2` | `m^2` | `direct` |
| `V3-0011` | Cat. 2 | — | EPD Danmark | `epddk-md-24143-en_rev1.pdf` | `1 kg` | `lb` | `imperial_si` |
| `V3-0012` | Cat. 2 | — | EPD Danmark | `epddk-md-25106-en.pdf` | `1 kg` | `kg` | `direct` |
| `V3-0013` | Cat. 2 | — | Environdec | `environdec-epd34214.pdf` | `1 m^2` | `4x8 ft sheet` | `packaged` |
| `V3-0014` | Cat. 2 | — | Environdec | `environdec-epd18287.pdf` | `1 m^2` | `4' x 8' panel` | `novel_erp_unit` |
| `V3-0015` | Cat. 2 | — | Environdec | `environdec-epd35572.pdf` | `1000 kg` | `metric ton` | `direct` |
| `V3-0016` | Cat. 2 | — | Environdec | `environdec-epd27162.pdf` | `1 linear_meter` | `linear meter` | `direct` |
| `V3-0017` | Cat. 2 | — | Dell Technologies | `dell-latitude-5450-pcf.pdf` | `1 piece` | `laptop` | `direct` |
| `V3-0018` | Cat. 2 | — | Dell Technologies | `dell-latitude-7450-pcf.pdf` | `1 piece` | `laptop` | `direct` |
| `V3-0019` | Cat. 2 | — | Dell Technologies | `dell-latitude-5550-pcf.pdf` | `1 piece` | `piece` | `direct` |
| `V3-0020` | Cat. 2 | — | Dell Technologies | `dell-optiplex-micro-7020-pcf.pdf` | `1 piece` | `desktop` | `direct` |
| `V3-0021` | Cat. 2 | — | Dell Technologies | `dell-precision-5690-pcf.pdf` | `1 piece` | `workstation` | `direct` |
| `V3-0022` | Cat. 2 | — | Dell Technologies | `dell-poweredge-r750-pcf.pdf` | `1 piece` | `each (2U rackmount)` | `novel_erp_unit` |
| `V3-0023` | Cat. 2 | — | Apple Inc. | `apple-mac-studio-2025-per.pdf` | `1 piece` | `workstation` | `direct` |
| `V3-0024` | Cat. 2 | — | Apple Inc. | `apple-mac-mini-2024-per.pdf` | `1 piece` | `desktop` | `direct` |
| `V3-0025` | Cat. 2 | — | Apple Inc. | `apple-imac-2024-per.pdf` | `1 piece` | `desktop` | `direct` |
| `V3-0026` | Cat. 2 | — | Apple Inc. | `apple-ipad-pro-2025-per.pdf` | `1 piece` | `piece` | `direct` |
| `V3-0027` | Cat. 2 | — | Apple Inc. | `apple-ipad-air-m3-2025-per.pdf` | `1 piece` | `device` | `direct` |
| `V3-0028` | Cat. 2 | — | Lenovo | `lenovo-thinkpad-t14s-gen3-pcf.pdf` | `1 piece` | `laptop` | `direct` |
| `V3-0029` | Cat. 2 | — | Lenovo | `lenovo-thinkpad-x1-carbon-gen10-pcf.pdf` | `1 piece` | `laptop` | `direct` |
| `V3-0030` | Cat. 2 | — | Lenovo | `lenovo-thinkcentre-m70q-gen3-pcf.pdf` | `1 piece` | `desktop` | `direct` |
| `V3-0031` | Cat. 2 | — | Lenovo | `lenovo-thinkstation-p360-tiny-pcf.pdf` | `1 piece` | `workstation` | `direct` |
| `V3-0032` | Cat. 2 | — | Lenovo | `lenovo-thinksystem-sr650-pcf.pdf` | `1 piece` | `each (2U server chassis)` | `novel_erp_unit` |
| `V3-0033` | Cat. 1 | `non_pcf_no_co2e` | Lenovo | `lenovo-thinksystem-sr530-eco.pdf` | — | `server` | `unreconcilable_cat1` |
| `V3-0034` | Cat. 1 | `non_pcf_no_co2e` | Lenovo | `lenovo-thinksystem-sr550-eco.pdf` | — | `server` | `unreconcilable_cat1` |
| `V3-0035` | Cat. 1 | `ambiguous_multi_variant` | EPD Danmark | `epddk-md-25072-en_rev1.pdf` | `1 m^2` | `m^2` | `unreconcilable_cat1` |
| `V3-0036` | Cat. 1 | `ambiguous_multi_variant` | EPD Danmark | `epddk-md-25091-en_rev1.pdf` | `1 m^2` | `m^2` | `unreconcilable_cat1` |
| `V3-0037` | Cat. 1 | `missing_physical_bridge` | EPD-Norway | `epdnorge-03-NEPD-19424-24287_ABT16...pdf` | `1 metric_ton` | `sq ft` | `unreconcilable_cat1` |
| `V3-0038` | Cat. 1 | `missing_physical_bridge` | EPD-Norway | `epdnorge-09-NEPD-19077-23799_Hempadur...pdf` | `1 kg` | `sq ft` | `unreconcilable_cat1` |
| `V3-0039` | Cat. 1 | `missing_cradle_to_gate_boundary` | Apple Inc. | `apple-tv-2012-archive-per.pdf` | `1 piece` | `piece` | `unreconcilable_cat1` |
| `V3-0040` | Cat. 1 | `missing_cradle_to_gate_boundary` | Apple Inc. | `apple-iphone-3g-2009-archive-per.pdf` | `1 piece` | `piece` | `unreconcilable_cat1` |

---

## 6. Methodological Limitations & Explicit Non-Representativeness Disclosure

- **Not Statistically Representative of Global Procurement:** In compliance with `SPEC_05`, this 40-document corpus is a **purposefully stratified engineering benchmark** designed to evaluate fail-closed integrity (Cat. 1) and straight-through accuracy (Cat. 2) across diverse European/global EPD operators and IT vendors—not a random sample of global supply chains.
- **Synthetic Ledger Pairing:** Ledger quantities, unit prices, and procurement dates are clearly labeled `synthetic_ledger` and support primary KIE, unit conversion, and decision-routing evaluation, but do not represent observed corporate procurement workflows.
- **Reproducibility & Auditability:** Complete per-document JSON manifests (`sources/V3-0001.json`–`V3-0040.json`), the 54-item candidate register (`candidate_register_v3.json`), cryptographic checksums (`SHA256SUMS.txt`), and original unmodified PDFs are preserved outside Git in `/mnt/c/dev/capstone/scope3-evaluation-v3/` and pre-ingested deterministically into `~/.local/share/scope3-harness/scope3_v3.db`.
