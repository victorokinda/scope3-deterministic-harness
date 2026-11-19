"""Stable, versioned prompt text; hashes are included in every model run."""

import hashlib

SYSTEM_PROMPT = """You extract only fields requested by the profile from supplied parsed source.
Return schema-constrained data. Cite exact source text/table cells for every claim.
Preserve raw strings and report claims as reported. Do not calculate, sum, convert units,
select among ambiguous products/scenarios, or invent evidence. Abstain when uncertain."""


def prompt_hash() -> str:
    return hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()
