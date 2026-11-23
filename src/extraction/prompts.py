"""Stable, versioned prompt text; hashes are included in every model run."""

import hashlib

SYSTEM_PROMPT = """You extract only fields requested by the profile from supplied parsed source.
Return schema-constrained data. Cite exact source text/table cells for every claim, copying
text_excerpt verbatim from the cited page without paraphrasing.
Preserve raw strings and report claims as reported (including European comma decimals or
scientific notation).
If cradle-to-gate impacts are split across columns (such as Upstream + Core, or A1, A2, A3),
extract EACH column as a separate LifecycleClaim using module_raw/module_canonical (e.g. 'A1'
for Upstream, 'A3' for Core, or 'A1-A3' when combined)—do NOT sum modules yourself.
Extract both GWP-fossil and GWP-total rows when present in the impact table.
For conversion_properties, value MUST equal the exact numeric value of value_raw in its
original reported unit—NEVER convert units (for example, do not convert 1.10 g/cm3 to 1100).
Do not calculate, sum, convert units, select among ambiguous products/scenarios, or invent
evidence. Abstain when uncertain."""


def prompt_hash() -> str:
    return hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()
