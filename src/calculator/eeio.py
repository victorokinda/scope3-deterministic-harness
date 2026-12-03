"""Deterministic USEEIO factor lookup and spend-based baseline wrapper."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from ..models.calculation import ActivityInput, LineCalculationResult, SpendBasedInput
from ..models.enums import CalculationMethod, ScopeCategory
from .engine import calculate_line

DEFAULT_EEIO_PATH = Path(__file__).resolve().parents[2] / "data" / "eeio" / "useeio_v2_factors.json"


@dataclass(frozen=True)
class EEIOFactor:
    factor_id: str
    sector_code: str
    sector_name: str
    category: str
    kg_co2e_per_usd: Decimal
    keywords: tuple[str, ...]
    reference_year: int
    currency: str
    geography: str
    boundary_status: str
    factor_unit: str
    source: str


@dataclass(frozen=True)
class EEIOMatch:
    factor: EEIOFactor
    match_basis: str
    matched_keyword: str | None


def load_eeio_table(path: Path | None = None) -> tuple[EEIOFactor, ...]:
    table_path = path or DEFAULT_EEIO_PATH
    payload = json.loads(table_path.read_text(encoding="utf-8"))
    factors: list[EEIOFactor] = []
    for entry in payload["factors"]:
        factors.append(
            EEIOFactor(
                factor_id=str(entry["factor_id"]),
                sector_code=str(entry["sector_code"]),
                sector_name=str(entry["sector_name"]),
                category=str(entry["category"]),
                kg_co2e_per_usd=Decimal(str(entry["kg_co2e_per_usd"])),
                keywords=tuple(str(k).casefold() for k in entry.get("keywords", [])),
                reference_year=int(payload["reference_year"]),
                currency=str(payload["currency"]),
                geography=str(payload["geography"]),
                boundary_status=str(payload["boundary_status"]),
                factor_unit=str(payload["factor_unit"]),
                source=str(payload["source"]),
            )
        )
    return tuple(factors)


def match_eeio_factor(
    description: str,
    sector_hint: str | None = None,
    *,
    factors: tuple[EEIOFactor, ...] | None = None,
) -> EEIOMatch:
    """Match a ledger item to a curated USEEIO factor with explicit match rationale."""
    catalog = factors or load_eeio_table()
    if sector_hint:
        hint_clean = sector_hint.strip().casefold()
        for factor in catalog:
            if (
                factor.factor_id.casefold() == hint_clean
                or factor.sector_code.casefold() == hint_clean
                or hint_clean in factor.sector_name.casefold()
            ):
                return EEIOMatch(
                    factor=factor, match_basis="explicit_sector_hint", matched_keyword=sector_hint
                )

    text = description.casefold()
    best: tuple[int, EEIOFactor, str] | None = None
    for factor in catalog:
        for kw in factor.keywords:
            if re.search(rf"\b{re.escape(kw)}\b", text):
                score = len(kw)
                if best is None or score > best[0]:
                    best = (score, factor, kw)
    if best is not None:
        return EEIOMatch(factor=best[1], match_basis="keyword_match", matched_keyword=best[2])

    fallback = catalog[-1]
    return EEIOMatch(
        factor=fallback, match_basis="general_construction_fallback", matched_keyword=None
    )


def calculate_spend_baseline(
    *,
    ledger_row_id: str,
    description: str,
    spend_amount: Decimal,
    currency: str = "USD",
    reporting_year: int = 2022,
    scope_category: ScopeCategory = ScopeCategory.CATEGORY_1,
    sector_hint: str | None = None,
    fx_rate_to_usd: Decimal | None = None,
    fx_rate_date: str | None = None,
    deflator_to_factor_year: Decimal | None = None,
    factors: tuple[EEIOFactor, ...] | None = None,
) -> tuple[LineCalculationResult, EEIOMatch]:
    """Calculate spend-based baseline emissions strictly through deterministic engine.calculate_line."""
    match = match_eeio_factor(description, sector_hint, factors=factors)
    factor = match.factor
    effective_year = (
        reporting_year if deflator_to_factor_year is not None else factor.reference_year
    )
    spend_input = SpendBasedInput(
        baseline_id=f"eeio-baseline-{ledger_row_id}",
        ledger_row_id=ledger_row_id,
        spend_amount=spend_amount,
        currency=currency.upper(),
        spend_activity_year=effective_year,
        spend_category=f"{factor.sector_code}:{factor.sector_name}",
        spend_factor_id=factor.factor_id,
        spend_factor=factor.kg_co2e_per_usd,
        factor_unit=factor.factor_unit,
        factor_currency=factor.currency,
        factor_reference_year=factor.reference_year,
        factor_source_citation_ids=(factor.source,),
        spend_category_mapping_event_id=f"eeio-map-{ledger_row_id}-{match.match_basis}",
        currency_rate_id=f"fx-{currency.upper()}-USD"
        if currency.upper() != factor.currency
        else None,
        currency_rate=fx_rate_to_usd if currency.upper() != factor.currency else None,
        currency_rate_date=fx_rate_date if currency.upper() != factor.currency else None,
        spend_currency_rate_source_citation_ids=(
            ("user-provided-fx-rate",) if currency.upper() != factor.currency else ()
        ),
        deflator_id=(
            f"deflator-{effective_year}-{factor.reference_year}"
            if effective_year != factor.reference_year
            else None
        ),
        deflator_value=deflator_to_factor_year if effective_year != factor.reference_year else None,
        deflator_from_year=effective_year if effective_year != factor.reference_year else None,
        deflator_to_year=factor.reference_year if effective_year != factor.reference_year else None,
        inflation_index_source_citation_ids=(
            ("user-provided-deflator",) if effective_year != factor.reference_year else ()
        ),
        method_decision_event_id=f"method-spend-{ledger_row_id}",
        reporting_year=effective_year,
        factor_geography=factor.geography,
        factor_boundary_status=factor.boundary_status,
    )
    activity = ActivityInput(
        ledger_row_id=ledger_row_id,
        quantity_raw=str(spend_amount),
        quantity=spend_amount,
        purchase_unit_raw=currency.upper(),
        purchase_unit_canonical=currency.upper(),
        scope_category=scope_category,
        scope_category_event_id=f"cat-{ledger_row_id}",
        calculation_method=CalculationMethod.SPEND_BASED,
        calculation_method_event_id=f"method-spend-{ledger_row_id}",
        reporting_year=effective_year,
        method_rationale=f"Spend-based EEIO baseline via {factor.factor_id} ({match.match_basis})",
        method_policy_version="v2-eeio-baseline-1.0",
        factor_id=factor.factor_id,
        factor_boundary_status=factor.boundary_status,
        factor_geography=factor.geography,
        factor_source_type="secondary_eeio",
        factor_assurance_status="published_government_factor",
        spend_based_input=spend_input,
        included_module_ids=("A1-A3",),
        inclusion_event_ids=(f"inc-{ledger_row_id}",),
    )
    return calculate_line(activity), match
