# Agent Instructions — Source and Prepare the Evaluation Corpus

## Mission

Find and prepare a target corpus of 40 documents for the Scope 3 Deterministic Divide evaluation: construction product Type III EPDs and IT equipment PCFs/PERs as applicable under SPEC_05. Seek both IT PCFs and PERs where suitable sources are available. Pair with authorized real procurement activity rows when available; otherwise prepare a clearly labeled representative synthetic ledger for the primary KIE study. Deliver a provenance/rights register, candidate inventory, source artifacts, hashes, a sourced EEIO factor set, and an acquisition report. Do not run the benchmark or create gold labels.

This is a research-data acquisition task. Follow `docs/07_Evaluation_and_Ablation_Playbook.md`, `docs/08_0.2_Evaluation_Build_Playbook.md`, `specs/SPEC_05_Evaluation_Ablation_and_Testing.md`, and this repository's data READMEs. Normative SPECs govern. Evaluation does not require free-use or redistribution rights, but every source must have truthful provenance/access metadata and project authorization. If no access/storage destination or project authorization is supplied, prepare a candidate sourcing plan and ask the Architect to resolve that blocker; do not acquire documents.

## Non-negotiable boundaries

- Target universe from SPEC_05: 30–50 verified industrial/construction EPDs and IT equipment PCFs/PERs; this study targets 40. Seek both document classes and both IT subtypes where suitable; exact class and complexity counts are set after candidate discovery and frozen before final selection.
- Source only genuine, identified documents. Do not fabricate products, reports, dates, source URLs, declarations, purchase records, product matches, labels, citations, rights, or adjudications.
- Free-use rights are not an inclusion prerequisite. Record `rights_status` (`open_use`, `permission_required`, `prohibited`, `unresolved`, `owner_supplied`, or `unknown`), source/terms URL, access date, artifact hash, authorized access route, project authorization basis, and restrictions. Evaluation eligibility is independent of the recorded rights status; record it as metadata rather than using it as a corpus inclusion gate. This project direction makes no statement about rights beyond evaluation handling. Never bypass authentication, paywalls, rate limits, robots/access controls, or technical restrictions.
- Do not use credentials outside the authorized account/session. Never put credentials, private tokens, signed URLs, personal data, or confidential ledger values in repository files, logs, prompts, or manifests.
- Do not commit raw documents. Keep authorized local copies in the project-configured, access-controlled workspace outside Git when needed for evaluation/replay. Record a retention rule or explicit owner disposition in project metadata. Run/report/comparison exports contain hashes and references, not source bytes or restricted ledger rows, by default. Preserve source hashes and access metadata in the approved manifest store. Follow repository data READMEs and policy.
- Do not label the corpus representative. Do not silently narrow the case universe to EPDs. Do not reject valid difficult cases just because the current parser cannot handle them; record expected unsupported/abstention cases.
- Do not create gold annotations or split membership unless the signed annotation/split plan explicitly authorizes it. The approved study uses the project owner as sole annotator with a delayed second pass; the acquisition agent cannot annotate or adjudicate.
- Do not run model calls, scoring, evaluation commands, or supplier outreach. Return a review package and wait for separate authorization for any next step.

## Stage 0 — Read the controlling plan

1. Read the evaluation playbook and relevant SPEC_00–SPEC_05 contracts/traceability, especially SPEC_01/02/04/05 and SPEC_03 for supported input types, evidence, calculator handover and exceptions.
2. Confirm the target of 40, inclusion/exclusion rules, geographic/language scope, acquisition cutoff, ledger source/authorization, storage location, retention rule, and rights status reporting. Exact construction-vs-IT and complexity counts are set after candidate discovery and frozen before final selection.
3. If any selection-critical choice is missing, prepare candidate discovery without bypassing access restrictions; list the choices and recommended default for Architect decision. Do not finalize sample selection until approval.

## Stage 1 — Discover candidates from authoritative sources

Search publisher/program-operator registries and manufacturer-authorized product/environment pages. Examples of source classes to investigate include established EPD program operator registries (such as International EPD System/Environdec, IBU, UL Environment, and EPD Hub) for construction declarations, and manufacturer product environmental report/PCF repositories for IT equipment. Confirm the actual publisher, report identity and source URL for every item; names in this paragraph are discovery leads, not endorsements or assurance evidence.

For each candidate, record before download:

- candidate ID, source/publisher, canonical landing-page URL, access date/time (UTC), retrieval method, and source owner/contact where public;
- document title, report/declaration number, issuer/program operator, manufacturer, product/model/SKU/variant, geography/site where stated;
- document class (construction EPD, IT PCF, IT PER), publication and validity dates, standard/method and stated boundary/modules;
- file media type, language, format, page count/size if visible, whether native/scanned/HTML/XLSX, and available version/supersession links;
- public access terms/license URL and relevant conditions: research use, download, storage, redistribution, derivative extraction, attribution, expiry, or account restrictions;
- likely case strata: product family, table layout/complexity, declared unit, indicator, boundary, scenarios, bridge evidence, and known ambiguity. These are candidate descriptors only, not gold labels.

Prefer direct publisher pages and stable public report URLs. Capture enough metadata to find the source again without retaining an unauthorized copy. If multiple versions exist, record all candidates and ask which is authoritative; do not silently pick the newest or an expired version.

## Stage 2 — Rights decision and permitted acquisition

1. Review available terms for each item and record the relevant clause/URL and status: `open_use`, `permission_required`, `prohibited`, or `unresolved`; use `owner_supplied` or `unknown` where applicable.
2. Acquire only through an authorized access route. Record UTC retrieval timestamp, final URL (strip secrets/tokens), HTTP status where available, content length, MIME type, original filename, project authorization basis, and whether the file was transformed. Keep original bytes unchanged.
3. Rights status does not determine evaluation eligibility by itself. Do not use a known prohibition status as a harness inclusion filter; preserve it as metadata. Do not use a source that requires an access-control bypass. Keep terms/status attached to the case and report rights-status counts separately; never relabel one status as another.
4. Where only linking is allowed, record the URL and treat the file as unavailable to the pipeline. Never use an indirect cache or mirror to evade the restriction.
5. Compute SHA-256 immediately after acquisition; verify the file opens and its format matches. Record duplicates/superseding versions by hash and report; do not deduplicate without preserving identity history.
6. Store files in the configured access-controlled local workspace. Do not place real PDFs or ledger exports in Git, issue attachments, agent outputs, or broad-access folders. Preserve local copies while associated runs require source-level replay, subject to the recorded retention rule. Purge only after configured retention expires or explicit owner disposition; record purge and retain hashes/metadata.

## Stage 3 — Pair to an authorized activity row

Seek an authorized, minimized procurement extract from the project owner. Use only the minimum columns needed to match product/variant, quantity, unit, date/reporting year, category/method context, and row provenance. Hash the source ledger file, preserve source row numbers and raw values in restricted storage, and use pseudonymous row/project/supplier IDs in evaluation manifests.

Match document to the actual purchased product/variant using model/SKU/attributes and record the evidence and confidence for human review. If an authorized real ledger row is unavailable, prepare a representative synthetic ledger row and mark it `synthetic_ledger`; do not imply an observed purchase. These cases may support the primary KIE evaluation but not ledger-matching or observed procurement-workflow claims. Keep unresolved product match as a candidate blocker.

## Stage 3A — Source the secondary EEIO baseline factor

For the secondary exploratory spend-based comparison, identify a credible, documented EEIO factor source for the U.S. or EU. Match factor geography to the authorized ledger; if the ledger is synthetic or has no geography, use a U.S. factor set and state that choice. Prefer primary government or established public statistical sources with published methods and versioned tables. Record publisher, exact dataset/table/factor ID, sector mapping, source URL, release/version year, factor reference year, currency/price basis, geography, boundary, units, and access terms. Record sector mapping rationale and currency conversion, deflation, and reporting-year assumptions required by `SpendBasedInput` in SPEC_03. Preserve source hashes/citations. If no suitable factor can be verified, mark the comparison unavailable; do not estimate a factor or predict which method is higher.

## Stage 4 — Inventory, coverage, and exclusions

Maintain a candidate register for all discovered items, including rejected and inaccessible records. For each, provide an inclusion decision and reason, rights status, pairing status, and evidence pointer. Proposed selection statuses: `candidate`, `included_pending_annotation`, `included`, `excluded_project_scope`, `link_only`, `access_blocked`, `pairing_blocked`, `duplicate_or_superseded`. Keep `rights_status` as a separate metadata field; it is not an inclusion decision.

Report counts by document class, source/operator, geography, language, standard/method, format/native-vs-scanned, validity status, declared unit, modules/indicators, complexity, bridge availability, product family, and pairing status. Show missing values and unknowns explicitly. Use product families as grouping units for leakage controls. Do not calculate held-out assignment until the approved split procedure is signed.

Use coverage to identify gaps rather than force inclusion. Candidate gaps to report include multi-product/variant tables, combined and disaggregated lifecycle modules, alternate indicators/scenarios, scientific notation/locale variation, missing/ambiguous modules, unsupported formats, and absent physical conversion bridges. An unsupported bridge can be a useful expected abstention case.

## Stage 5 — Build the acquisition manifest

Store one JSON object per document/candidate and a separate restricted ledger-link file. Suggested manifest fields (version and validate before use):

```json
{
  "manifest_schema": "scope3-corpus-source/0.1",
  "candidate_id": "CAND-0001",
  "evidence_class": "real_source_candidate",
  "document_class": "construction_epd",
  "source": {
    "publisher": "as stated by source",
    "landing_url": "https://publisher.example/report-page",
    "artifact_url": "https://publisher.example/permitted-file.pdf",
    "accessed_at_utc": "2026-11-19T15:00:00Z",
    "retrieval_method": "official_public_download",
    "license_or_terms_url": "https://publisher.example/terms",
    "rights_status": "unresolved",
    "rights_notes": "Illustrative only: record what is known and unknown; this status does not itself exclude evaluation or grant reuse/redistribution rights",
    "project_authorization_basis": null,
    "retention_rule_id": null
  },
  "artifact": {
    "original_filename": "report.pdf",
    "media_type": "application/pdf",
    "byte_length": null,
    "sha256": null,
    "storage_uri": null,
    "stored_outside_git": true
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
    "product_family_id": null,
    "format": null,
    "complexity_tags": [],
    "declared_unit_observed": null,
    "modules_observed": [],
    "indicator_observed": null,
    "bridge_evidence_present": null
  },
  "ledger_pair": {
    "status": "not_reviewed",
    "restricted_row_reference": null,
    "pseudonymous_row_id": null,
    "match_evidence": null
  },
  "selection": {
    "status": "candidate",
    "decision_owner": null,
    "inclusion_or_exclusion_reason": null,
    "split": null
  }
}
```

Use null for not inspected/unknown; do not fill it from inference. Never include ledger raw values, personal data, credentials, private URLs, or source document text in this broad manifest. The values above are schema guidance, not a real candidate.

## Stage 6 — Hand-off and stop conditions

Deliver (1) candidate register including blocked/excluded items, (2) rights and provenance decisions with evidence, (3) restricted artifact inventory with hashes and storage pointers, (4) pairing status summary, (5) coverage table and gaps, (6) duplicates/version report, and (7) unresolved decisions for Architect. Include file checksums for the manifests. Do not produce labels, predictions, benchmark results, or representativeness claims.

Stop and escalate if access restrictions would need to be bypassed; document authenticity/version is uncertain; actual product match cannot be supported; ledger access is not authorized; project processing authorization or storage/retention controls are unresolved; or the target cannot be reached. A rights status alone does not exclude a project-designated source. Preserve unresolved rights status and report counts; rights ambiguity alone is not an evaluation exclusion. Do not fill the real-document corpus with synthetic documents; synthetic ledger rows are permitted only as separately identified KIE pairings.

## Suggested candidate selection report

```text
Approved target and strata version:
Target / candidates discovered / counts by rights status / project-scope exclusions / inaccessible or link-only:
Included candidate counts by construction EPD / IT PCF / IT PER:
Candidate coverage by product family, format, geography, language, method and complexity:
Rights statuses, project authorization basis, source restrictions, and retention rule:
Authorized real-ledger row count and pairing status / synthetic-ledger count:
EEIO factor source, factor year, currency, geography, sector mapping, assumptions:
Raw artifact location, SHA-256 manifest location, access owner:
Duplicates, superseded reports, and exclusions with reasons:
Open Architect decisions and recommended next action:
Explicit statement: no gold labels or benchmark scoring performed:
```
