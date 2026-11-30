"""Cheap decision/routing model fallbacks preserving the Deterministic Divide (zero LLM math)."""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any, Literal, Protocol

from ..calculator.eeio import EEIOFactor
from ..calculator.units import DECIMAL_PRECISION, map_unit
from ..config import resolve_model_for_role
from ..exceptions import CalculatorError
from ..extraction.client import extract_usage_from_completion
from ..ingestion.parsers import ParsedDocument
from ..models.enums import CanonicalUnit, EpistemicStatus
from ..models.extraction import ConversionProperty

CANONICAL_PURCHASE_UNITS: frozenset[str] = frozenset(
    {
        "kg",
        "g",
        "lb",
        "metric_ton",
        "short_ton",
        "m^2",
        "ft^2",
        "m^3",
        "ft^3",
        "yd^3",
        "liter",
        "gallon",
        "board_foot",
        "piece",
        "linear_meter",
        "linear_foot",
        "kWh",
    }
)
ALLOWED_DIMENSION_UNITS: frozenset[str] = frozenset({"ft", "in", "m", "cm", "mm"})
ALLOWED_DOC_CATEGORIES: frozenset[str] = frozenset({"construction_epd", "it_equipment_pcf"})

_GWP_CUE_RE = re.compile(
    r"(gwp|global\s*warming|carbon\s*footprint|co2\s*e|co₂\s*e|co2\s*eq|co₂\s*eq|"
    r"kg\s*co\s*2|kg\s*co₂|a1[\s\-–—]*a3|climate\s*change|ghg\s*emissions)",
    re.IGNORECASE,
)
_NUMERIC_VALUE_RE = re.compile(r"\b\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?\b")
_CHART_OR_IMAGE_CUE_RE = re.compile(
    r"(pie\s*chart|bar\s*chart|carbon\s*footprint\s*breakdown|life\s*cycle\s*detail|"
    r"product\s*carbon\s*footprint|product\s*environmental\s*report)",
    re.IGNORECASE,
)


class DecisionModelClient(Protocol):
    model_id: str

    def complete_json(
        self, *, system_prompt: str, user_prompt: str, max_tokens: int = 256
    ) -> dict[str, Any]: ...


def _strip_json_fences(raw_text: str) -> str:
    txt = raw_text.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    return txt.strip()


class OpenAIDecisionClient:
    """Fast, low-cost OpenAI-compatible JSON classifier/router client (temperature=0, no reasoning)."""

    def __init__(
        self,
        *,
        model_id: str | None = None,
        endpoint: str | None = None,
        api_key: str | None = None,
        env_file: Path | str = ".env",
        timeout: float = 20.0,
    ) -> None:
        profile = resolve_model_for_role(
            "decision",
            model_id=model_id,
            endpoint=endpoint,
            env_file=env_file,
        )
        self.model_id = profile.model_id
        self.provider = profile.provider
        self.endpoint = profile.endpoint
        self.timeout = timeout
        self._api_key = api_key or (
            profile.api_key.get_secret_value() if profile.api_key is not None else None
        )
        self._usage_lock = threading.Lock()
        self.usage_records: list[dict[str, Any]] = []

    def drain_usage_records(self) -> list[dict[str, Any]]:
        with self._usage_lock:
            records = list(self.usage_records)
            self.usage_records.clear()
            return records

    @property
    def is_configured(self) -> bool:
        return self.provider != "offline" and (
            self._api_key is not None or self.provider == "local"
        )

    def complete_json(
        self, *, system_prompt: str, user_prompt: str, max_tokens: int = 256
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise RuntimeError("Decision router model is not configured for remote calls.")
        from openai import OpenAI

        client = OpenAI(
            api_key=self._api_key or "local-no-key",
            base_url=self.endpoint,
            timeout=self.timeout,
        )
        from openai.types.chat import ChatCompletionMessageParam

        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        is_openrouter = bool(self.endpoint and "openrouter.ai" in self.endpoint.casefold())
        extra_body: dict[str, Any] | None = (
            {"reasoning": {"effort": "none"}, "usage": {"include": True}}
            if is_openrouter
            else None
        )
        try:
            resp = client.chat.completions.create(
                model=self.model_id,
                temperature=0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                messages=messages,
                extra_body=extra_body,
            )
        except Exception as exc:
            err_low = str(exc).casefold()
            if any(k in err_low for k in ("response_format", "json_object", "reasoning", "usage")):
                resp = client.chat.completions.create(
                    model=self.model_id,
                    temperature=0,
                    max_tokens=max_tokens,
                    messages=messages,
                )
            else:
                raise
        usage = extract_usage_from_completion(resp, model_id=self.model_id)
        if usage:
            with self._usage_lock:
                self.usage_records.append(usage)
        raw = _strip_json_fences(resp.choices[0].message.content or "{}")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Decision router response must be a JSON object.")
        return parsed


@dataclass(frozen=True)
class UnitRoutingOutcome:
    accepted: bool
    effective_quantity: Decimal | None
    resolved_unit: str | None
    action: Literal["map_unit", "unpack_package", "unpack_dimensions", "abstain"]
    confidence: Decimal
    rationale: str
    routing_meta: dict[str, Any]


@dataclass(frozen=True)
class PrescreenOutcome:
    skip_kie: bool
    verdict: Literal["NON_PCF_NO_CO2E", "HAS_GWP_OR_NEEDS_KIE", "SCANNED_OR_CHART_NEEDS_VLM"]
    confidence: Decimal
    rationale: str
    called_model: bool
    model_id: str | None = None


@dataclass(frozen=True)
class CategoryRoutingOutcome:
    category: str
    confidence: Decimal
    rationale: str
    called_model: bool
    model_id: str | None = None


@dataclass(frozen=True)
class EEIORoutingOutcome:
    factor_id: str | None
    confidence: Decimal
    rationale: str
    called_model: bool
    model_id: str | None = None


@dataclass(frozen=True)
class DimensionalGap:
    purchase_unit_canonical: str
    factor_unit_canonical: str
    purchase_dimension: str
    factor_dimension: str
    missing_property_canonical: str
    missing_property_label: str
    expected_units: tuple[str, ...]
    bridge_numerator_unit: CanonicalUnit
    bridge_denominator_unit: CanonicalUnit


@dataclass(frozen=True)
class MissingBridgeOutcome:
    accepted: bool
    status: Literal["single_grounded_value", "range_or_multiple", "not_found"]
    conversion_property: ConversionProperty | None
    diagnostic: str
    confidence: Decimal
    called_model: bool
    routing_meta: dict[str, Any]


_DIMENSION_BY_CANONICAL: dict[str, str] = {
    "kg": "mass",
    "g": "mass",
    "lb": "mass",
    "metric_ton": "mass",
    "short_ton": "mass",
    "m^2": "area",
    "ft^2": "area",
    "m^3": "volume",
    "ft^3": "volume",
    "yd^3": "volume",
    "board_foot": "volume",
    "liter": "volume",
    "gallon": "volume",
    "linear_meter": "length",
    "linear_foot": "length",
    "mm": "length",
    "cm": "length",
    "in": "length",
    "piece": "count",
    "kWh": "energy",
}

_GAP_SNIPPET_PATTERNS: dict[str, re.Pattern[str]] = {
    "thickness": re.compile(
        r"(thick|depth|height|gauge|caliper|board\s*size|panel\s*size|"
        r"\b\d+(?:[.,]\d+)?\s*(?:mm|cm|in|inch|inches)\b)",
        re.IGNORECASE,
    ),
    "areal_mass": re.compile(
        r"(areal|grammage|surface\s*(?:weight|mass|density)|weight\s*per\s*(?:m2|m²|sq)|"
        r"mass\s*per\s*(?:m2|m²|unit\s*area)|kg\s*/\s*m\s*(?:2|\^2|²)|g\s*/\s*m\s*(?:2|\^2|²))",
        re.IGNORECASE,
    ),
    "density": re.compile(
        r"(density|bulk\s*density|specific\s*(?:weight|mass)|mass\s*per\s*(?:m3|m³)|"
        r"kg\s*/\s*m\s*(?:3|\^3|³))",
        re.IGNORECASE,
    ),
    "unit_mass": re.compile(
        r"(unit\s*(?:weight|mass)|weight\s*per\s*(?:unit|piece|item|door|panel|block)|"
        r"mass\s*per\s*(?:unit|piece|item|declared\s*unit)|kg\s*/\s*(?:piece|unit|pcs|ea))",
        re.IGNORECASE,
    ),
    "linear_mass": re.compile(
        r"(linear\s*(?:weight|mass)|weight\s*per\s*(?:meter|metre|m|foot|ft)|"
        r"mass\s*per\s*(?:meter|metre|m)|kg\s*/\s*m\b)",
        re.IGNORECASE,
    ),
    "count_per_length": re.compile(
        r"(piece\s*/\s*m|pieces?\s*per\s*(?:meter|metre|m)|units?\s*per\s*(?:meter|metre|m))",
        re.IGNORECASE,
    ),
}

_BRIDGE_UNIT_NORMALIZATION: dict[str, dict[str, str]] = {
    "thickness": {
        "mm": "mm",
        "millimeter": "mm",
        "millimeters": "mm",
        "millimetre": "mm",
        "millimetres": "mm",
        "cm": "cm",
        "centimeter": "cm",
        "centimeters": "cm",
        "centimetre": "cm",
        "centimetres": "cm",
        "m": "m",
        "meter": "m",
        "meters": "m",
        "metre": "m",
        "metres": "m",
        "linear_meter": "m",
        "in": "in",
        "inch": "in",
        "inches": "in",
        "ft": "ft",
        "foot": "ft",
        "feet": "ft",
        "m3/m2": "m^3/m^2",
        "m^3/m^2": "m^3/m^2",
        "m³/m²": "m^3/m^2",
    },
    "areal_mass": {
        "kg/m2": "kg/m^2",
        "kg/m^2": "kg/m^2",
        "kg/m²": "kg/m^2",
    },
    "density": {
        "kg/m3": "kg/m^3",
        "kg/m^3": "kg/m^3",
        "kg/m³": "kg/m^3",
    },
    "unit_mass": {
        "kg/piece": "kg/piece",
        "kg/unit": "kg/piece",
        "kg/pcs": "kg/piece",
        "kg/ea": "kg/piece",
        "kg": "kg/piece",
    },
    "linear_mass": {
        "kg/m": "kg/m",
        "kg/linear_meter": "kg/m",
        "kg/meter": "kg/m",
        "kg/metre": "kg/m",
    },
    "count_per_length": {
        "piece/m": "piece/m",
        "piece/linear_meter": "piece/m",
    },
}


def analyze_dimensional_gap(purchase_unit: str, factor_unit: str) -> DimensionalGap | None:
    """Deterministically identify the missing physical conversion property between incompatible units."""
    factor_denom_raw = factor_unit.split("/", 1)[1].strip() if "/" in factor_unit else factor_unit.strip()
    try:
        p_canon = map_unit(purchase_unit).canonical
        f_canon = map_unit(factor_denom_raw).canonical
    except CalculatorError:
        return None
    p_dim = _DIMENSION_BY_CANONICAL.get(p_canon)
    f_dim = _DIMENSION_BY_CANONICAL.get(f_canon)
    if not p_dim or not f_dim or p_dim == f_dim:
        return None
    pair = frozenset({p_dim, f_dim})
    if pair == frozenset({"area", "volume"}):
        return DimensionalGap(
            purchase_unit_canonical=p_canon,
            factor_unit_canonical=f_canon,
            purchase_dimension=p_dim,
            factor_dimension=f_dim,
            missing_property_canonical="thickness",
            missing_property_label="board/slab thickness",
            expected_units=("mm", "cm", "m", "in", "ft", "m^3/m^2"),
            bridge_numerator_unit=CanonicalUnit.M3,
            bridge_denominator_unit=CanonicalUnit.M2,
        )
    if pair == frozenset({"area", "mass"}):
        return DimensionalGap(
            purchase_unit_canonical=p_canon,
            factor_unit_canonical=f_canon,
            purchase_dimension=p_dim,
            factor_dimension=f_dim,
            missing_property_canonical="areal_mass",
            missing_property_label="areal mass (kg/m^2)",
            expected_units=("kg/m^2",),
            bridge_numerator_unit=CanonicalUnit.KG,
            bridge_denominator_unit=CanonicalUnit.M2,
        )
    if pair == frozenset({"volume", "mass"}):
        return DimensionalGap(
            purchase_unit_canonical=p_canon,
            factor_unit_canonical=f_canon,
            purchase_dimension=p_dim,
            factor_dimension=f_dim,
            missing_property_canonical="density",
            missing_property_label="density (kg/m^3)",
            expected_units=("kg/m^3",),
            bridge_numerator_unit=CanonicalUnit.KG,
            bridge_denominator_unit=CanonicalUnit.M3,
        )
    if pair == frozenset({"count", "mass"}):
        return DimensionalGap(
            purchase_unit_canonical=p_canon,
            factor_unit_canonical=f_canon,
            purchase_dimension=p_dim,
            factor_dimension=f_dim,
            missing_property_canonical="unit_mass",
            missing_property_label="unit mass (kg/piece)",
            expected_units=("kg/piece",),
            bridge_numerator_unit=CanonicalUnit.KG,
            bridge_denominator_unit=CanonicalUnit.PIECE,
        )
    if pair == frozenset({"length", "mass"}):
        return DimensionalGap(
            purchase_unit_canonical=p_canon,
            factor_unit_canonical=f_canon,
            purchase_dimension=p_dim,
            factor_dimension=f_dim,
            missing_property_canonical="linear_mass",
            missing_property_label="linear mass (kg/m)",
            expected_units=("kg/m",),
            bridge_numerator_unit=CanonicalUnit.KG,
            bridge_denominator_unit=CanonicalUnit.LINEAR_METER,
        )
    if pair == frozenset({"length", "count"}):
        return DimensionalGap(
            purchase_unit_canonical=p_canon,
            factor_unit_canonical=f_canon,
            purchase_dimension=p_dim,
            factor_dimension=f_dim,
            missing_property_canonical="count_per_length",
            missing_property_label="count per linear meter (piece/m)",
            expected_units=("piece/m",),
            bridge_numerator_unit=CanonicalUnit.PIECE,
            bridge_denominator_unit=CanonicalUnit.LINEAR_METER,
        )
    return None


def _norm_ws(text: str) -> str:
    return " ".join(text.strip().split())


def _excerpt_in_text(excerpt: str, source_text: str) -> bool:
    ex = _norm_ws(excerpt)
    if len(ex) < 2:
        return False
    src = _norm_ws(source_text)
    return ex in src or ex.casefold() in src.casefold()


def _value_in_range_context(value_raw: str, excerpt: str) -> bool:
    """Detect whether a claimed single value is actually an endpoint of a numeric range."""
    tok = re.escape(value_raw.strip())
    if not tok:
        return False
    range_sep = r"(?:mm|cm|in|inch|inches|m|kg|g)?\s*(?:-|–|—|~|～|to|bis)\s*"
    after = re.search(rf"(?<!\d){tok}\s*{range_sep}\d", excerpt, re.IGNORECASE)
    before = re.search(rf"\d\s*{range_sep}{tok}(?!\d)", excerpt, re.IGNORECASE)
    return bool(after or before)


def _collect_gap_snippets(
    parsed_doc: ParsedDocument, missing_property: str, *, max_snippets: int = 12
) -> tuple[list[dict[str, Any]], dict[int, str]]:
    """Collect compact candidate snippets + full page text index for verbatim grounding checks."""
    pattern = _GAP_SNIPPET_PATTERNS.get(missing_property)
    page_texts: dict[int, str] = {}
    snippets: list[dict[str, Any]] = []
    seen: set[str] = set()

    for page in parsed_doc.pages:
        parts: list[str] = []
        for blk in page.blocks:
            parts.append(blk.text)
            if pattern and pattern.search(blk.text):
                txt = _norm_ws(blk.text)[:300]
                if txt and txt not in seen and len(snippets) < max_snippets:
                    seen.add(txt)
                    snippets.append({"page": page.page_number, "text": txt})
        for tbl in page.tables:
            rows: dict[int, list[str]] = {}
            for cell in tbl.cells:
                rows.setdefault(cell.row_index, []).append(cell.text)
            for r_idx in sorted(rows):
                row_txt = " | ".join(rows[r_idx])
                parts.append(row_txt)
                if pattern and pattern.search(row_txt):
                    txt = _norm_ws(row_txt)[:300]
                    if txt and txt not in seen and len(snippets) < max_snippets:
                        seen.add(txt)
                        snippets.append({"page": page.page_number, "text": txt})
        page_texts[page.page_number] = "\n".join(parts)

    for dtbl in parsed_doc.derived_tables:
        rows_d: dict[int, list[str]] = {}
        for cell in dtbl.cells:
            rows_d.setdefault(cell.row_index, []).append(cell.text)
        pno = dtbl.page_number
        extra_parts: list[str] = []
        for r_idx in sorted(rows_d):
            row_txt = " | ".join(rows_d[r_idx])
            extra_parts.append(row_txt)
            if pattern and pattern.search(row_txt):
                txt = _norm_ws(row_txt)[:300]
                if txt and txt not in seen and len(snippets) < max_snippets:
                    seen.add(txt)
                    snippets.append({"page": pno, "text": txt})
        if extra_parts:
            page_texts[pno] = (page_texts.get(pno, "") + "\n" + "\n".join(extra_parts)).strip()

    if not snippets:
        for page in parsed_doc.pages[:3]:
            fallback = _norm_ws(page_texts.get(page.page_number, ""))[:400]
            if fallback:
                snippets.append({"page": page.page_number, "text": fallback})
    return snippets, page_texts


def _parse_confidence(raw: Any) -> Decimal:
    try:
        val = Decimal(str(raw))
        if not val.is_finite():
            return Decimal("0")
        return max(Decimal("0"), min(Decimal("1"), val))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _token_appears_verbatim(token: str, source_text: str) -> bool:
    """Verify a proposed numeric multiplier token literally appears in the ledger text."""
    tok = token.strip()
    if not tok:
        return False
    compact_tok = tok.replace(",", "")
    compact_src = source_text.replace(",", "")
    if re.search(rf"(?<!\d){re.escape(tok)}(?!\d)", source_text):
        return True
    if re.search(rf"(?<!\d){re.escape(compact_tok)}(?!\d)", compact_src):
        return True
    return False


def _parse_positive_decimal(token: str) -> Decimal | None:
    try:
        val = Decimal(token.strip().replace(",", ""))
        if val.is_finite() and val > 0:
            return val
    except (InvalidOperation, ValueError):
        pass
    return None


class DecisionRouter:
    """Audited fallback router for novel units, Cat. 1 pre-screening, categories, and EEIO sectors."""

    def __init__(self, client: DecisionModelClient) -> None:
        self.client = client

    def route_purchase_unit(
        self,
        *,
        quantity: Decimal,
        unit_raw: str,
        description: str = "",
        target_factor_unit: str | None = None,
        min_confidence: Decimal = Decimal("0.90"),
    ) -> UnitRoutingOutcome:
        """Interpret a novel ledger unit string into an audited canonical unit + verbatim unpack tokens."""
        system_prompt = (
            "You are a strict Scope 3 unit-routing classifier. You NEVER perform arithmetic and NEVER "
            "invent missing physical dimensions (like slab thickness, density, or unspecified pallet counts). "
            "Respond ONLY with a JSON object:\n"
            "{\n"
            '  "action": "map_unit" | "unpack_package" | "unpack_dimensions" | "abstain",\n'
            '  "canonical_unit": one of ["kg","g","lb","metric_ton","short_ton","m^2","ft^2","m^3","ft^3","yd^3","liter","gallon","board_foot","piece","linear_meter","linear_foot","kWh"] or null,\n'
            '  "multiplier_raw": verbatim numeric substring from the unit/description for unpack_package or null,\n'
            '  "width_raw": verbatim width numeric substring for unpack_dimensions or null,\n'
            '  "height_raw": verbatim height numeric substring for unpack_dimensions or null,\n'
            '  "dimension_unit": one of ["ft","in","m","cm","mm"] for unpack_dimensions or null,\n'
            '  "confidence": number between 0.0 and 1.0,\n'
            '  "rationale": concise explanation\n'
            "}\n"
            "Rules:\n"
            "- If the unit is an unambiguous alias (e.g., 'MT' -> 'metric_ton', 'cubic yds' -> 'yd^3', 'each (1U)' -> 'piece'), use action='map_unit'.\n"
            "- If the unit is a container with an EXPLICIT printed size (e.g., '25kg sack' -> multiplier_raw='25', canonical_unit='kg'), use action='unpack_package'.\n"
            "- If the unit is a sheet/panel with EXPLICIT printed 2D dimensions (e.g., \"4' x 8' drywall sheet\" -> width_raw='4', height_raw='8', dimension_unit='ft', canonical_unit='ft^2'), use action='unpack_dimensions'.\n"
            "- If the unit is ambiguous (e.g., bare 'ton' without US/metric cue, 'pallet'/'lot'/'box' without printed size/weight, or requires missing thickness/density), return action='abstain'."
        )
        user_prompt = json.dumps(
            {
                "purchase_unit_raw": unit_raw,
                "ledger_description": description[:240],
                "target_factor_unit": target_factor_unit,
            },
            ensure_ascii=False,
        )
        try:
            resp = self.client.complete_json(
                system_prompt=system_prompt, user_prompt=user_prompt, max_tokens=220
            )
        except Exception as exc:
            return UnitRoutingOutcome(
                accepted=False,
                effective_quantity=None,
                resolved_unit=None,
                action="abstain",
                confidence=Decimal("0"),
                rationale=f"Decision router call failed: {exc}",
                routing_meta={"decision_model_id": self.client.model_id, "error": str(exc)},
            )

        action_raw = str(resp.get("action") or "abstain").strip()
        confidence = _parse_confidence(resp.get("confidence"))
        rationale = str(resp.get("rationale") or "").strip()
        canon_raw = str(resp.get("canonical_unit") or "").strip()
        source_evidence = f"{unit_raw} {description}".strip()

        def _reject(reason: str) -> UnitRoutingOutcome:
            return UnitRoutingOutcome(
                accepted=False,
                effective_quantity=None,
                resolved_unit=None,
                action="abstain",
                confidence=confidence,
                rationale=reason,
                routing_meta={
                    "decision_model_id": self.client.model_id,
                    "raw_unit": unit_raw,
                    "proposed_action": action_raw,
                    "proposed_unit": canon_raw or None,
                    "confidence": str(confidence),
                    "rejected_reason": reason,
                },
            )

        if action_raw not in {"map_unit", "unpack_package", "unpack_dimensions"}:
            return _reject(rationale or "Decision router abstained on novel unit.")
        if confidence < min_confidence:
            return _reject(
                f"Decision router confidence {confidence} below threshold {min_confidence}."
            )
        if canon_raw not in CANONICAL_PURCHASE_UNITS:
            return _reject(f"Proposed unit {canon_raw!r} is outside audited canonical unit enum.")
        try:
            mapped_canon = map_unit(canon_raw).canonical
        except CalculatorError as exc:
            return _reject(f"Audited UnitRegistry rejected proposed unit: {exc}")

        if action_raw == "map_unit":
            return UnitRoutingOutcome(
                accepted=True,
                effective_quantity=quantity,
                resolved_unit=mapped_canon,
                action="map_unit",
                confidence=confidence,
                rationale=rationale,
                routing_meta={
                    "routed_by_decision_model": True,
                    "decision_model_id": self.client.model_id,
                    "action": "map_unit",
                    "raw_unit": unit_raw,
                    "resolved_unit": mapped_canon,
                    "confidence": str(confidence),
                    "rationale": rationale,
                },
            )

        if action_raw == "unpack_package":
            mult_raw = str(resp.get("multiplier_raw") or "").strip()
            if not _token_appears_verbatim(mult_raw, source_evidence):
                return _reject(
                    f"Proposed multiplier {mult_raw!r} does not appear verbatim in ledger text."
                )
            mult_val = _parse_positive_decimal(mult_raw)
            if mult_val is None:
                return _reject(f"Invalid package multiplier {mult_raw!r}.")
            with localcontext() as ctx:
                ctx.prec = DECIMAL_PRECISION
                eff_qty = quantity * mult_val
            return UnitRoutingOutcome(
                accepted=True,
                effective_quantity=eff_qty,
                resolved_unit=mapped_canon,
                action="unpack_package",
                confidence=confidence,
                rationale=rationale,
                routing_meta={
                    "routed_by_decision_model": True,
                    "decision_model_id": self.client.model_id,
                    "action": "unpack_package",
                    "raw_unit": unit_raw,
                    "multiplier_raw": mult_raw,
                    "resolved_unit": mapped_canon,
                    "original_quantity": str(quantity),
                    "effective_quantity": str(eff_qty),
                    "confidence": str(confidence),
                    "rationale": rationale,
                },
            )

        # unpack_dimensions: verify both width & height verbatim and compute area deterministically
        w_raw = str(resp.get("width_raw") or "").strip()
        h_raw = str(resp.get("height_raw") or "").strip()
        dim_unit = str(resp.get("dimension_unit") or "").strip().casefold()
        if dim_unit not in ALLOWED_DIMENSION_UNITS:
            return _reject(f"Unsupported dimension_unit {dim_unit!r}.")
        if not (_token_appears_verbatim(w_raw, source_evidence) and _token_appears_verbatim(h_raw, source_evidence)):
            return _reject(
                f"Proposed dimensions ({w_raw!r} x {h_raw!r}) do not appear verbatim in ledger text."
            )
        w_val = _parse_positive_decimal(w_raw)
        h_val = _parse_positive_decimal(h_raw)
        if w_val is None or h_val is None:
            return _reject("Invalid numeric width/height tokens.")
        with localcontext() as ctx:
            ctx.prec = DECIMAL_PRECISION
            if dim_unit == "ft":
                area = w_val * h_val
                out_unit = "ft^2"
            elif dim_unit == "in":
                area = (w_val * h_val) / Decimal("144")
                out_unit = "ft^2"
            elif dim_unit == "m":
                area = w_val * h_val
                out_unit = "m^2"
            elif dim_unit == "cm":
                area = (w_val * h_val) / Decimal("10000")
                out_unit = "m^2"
            else:
                area = (w_val * h_val) / Decimal("1000000")
                out_unit = "m^2"
            eff_qty = quantity * area
        return UnitRoutingOutcome(
            accepted=True,
            effective_quantity=eff_qty,
            resolved_unit=out_unit,
            action="unpack_dimensions",
            confidence=confidence,
            rationale=rationale,
            routing_meta={
                "routed_by_decision_model": True,
                "decision_model_id": self.client.model_id,
                "action": "unpack_dimensions",
                "raw_unit": unit_raw,
                "width_raw": w_raw,
                "height_raw": h_raw,
                "dimension_unit": dim_unit,
                "package_multiplier": str(area),
                "resolved_unit": out_unit,
                "original_quantity": str(quantity),
                "effective_quantity": str(eff_qty),
                "confidence": str(confidence),
                "rationale": rationale,
            },
        )

    def prescreen_non_pcf_document(
        self,
        *,
        filename: str,
        parsed_doc: ParsedDocument,
        category: str,
        min_confidence: Decimal = Decimal("0.95"),
    ) -> PrescreenOutcome:
        """Conservative fail-open Cat. 1 pre-screener to skip full KIE on non-PCF Eco checklists."""
        all_text_parts: list[str] = []
        for page in parsed_doc.pages:
            for blk in page.blocks:
                all_text_parts.append(blk.text)
            for tbl in page.tables:
                for cell in tbl.cells:
                    all_text_parts.append(cell.text)
        for dtbl in parsed_doc.derived_tables:
            for cell in dtbl.cells:
                all_text_parts.append(cell.text)
        full_text = "\n".join(all_text_parts)

        # Fail-open fast deterministic bypasses (zero LLM cost on normal EPDs/PCFs or scans)
        if len(full_text.strip()) < 400:
            return PrescreenOutcome(
                skip_kie=False,
                verdict="SCANNED_OR_CHART_NEEDS_VLM",
                confidence=Decimal("1.0"),
                rationale="Low extracted text volume; may be scanned or image-based.",
                called_model=False,
            )
        if _GWP_CUE_RE.search(full_text) and _NUMERIC_VALUE_RE.search(full_text):
            return PrescreenOutcome(
                skip_kie=False,
                verdict="HAS_GWP_OR_NEEDS_KIE",
                confidence=Decimal("1.0"),
                rationale="Deterministic text scan found GWP/CO2e terms alongside numeric values.",
                called_model=False,
            )
        if category == "it_equipment_pcf" and _CHART_OR_IMAGE_CUE_RE.search(full_text):
            return PrescreenOutcome(
                skip_kie=False,
                verdict="SCANNED_OR_CHART_NEEDS_VLM",
                confidence=Decimal("1.0"),
                rationale="IT equipment PCF/PER cue detected; route through normal VLM + KIE.",
                called_model=False,
            )

        # Text-rich PDF with ZERO GWP/CO2e cues: verify with cheap decision model
        sample_pages = []
        for page in parsed_doc.pages[:4]:
            ptxt = " ".join(b.text for b in page.blocks)[:450]
            sample_pages.append({"page": page.page_number, "excerpt": ptxt})

        system_prompt = (
            "You are a conservative document pre-screener for Scope 3 GHG accounting. "
            "Determine whether this parsed document clearly contains NO product carbon footprint / GWP / CO2e data "
            "(for example, an ECMA-370 Annex B2 eco-attributes checklist listing only legal/energy/noise specs, "
            "a safety data sheet, or a non-emissions spec sheet). "
            "Respond ONLY with JSON: "
            '{"verdict": "NON_PCF_NO_CO2E" | "HAS_GWP_OR_NEEDS_KIE" | "SCANNED_OR_CHART_NEEDS_VLM", '
            '"confidence": 0.0-1.0, "rationale": str}. '
            "When in ANY doubt, return HAS_GWP_OR_NEEDS_KIE."
        )
        user_prompt = json.dumps(
            {
                "filename": filename,
                "category": category,
                "total_pages": len(parsed_doc.pages),
                "total_text_chars": len(full_text),
                "page_excerpts": sample_pages,
            },
            ensure_ascii=False,
        )
        try:
            resp = self.client.complete_json(
                system_prompt=system_prompt, user_prompt=user_prompt, max_tokens=180
            )
        except Exception as exc:
            return PrescreenOutcome(
                skip_kie=False,
                verdict="HAS_GWP_OR_NEEDS_KIE",
                confidence=Decimal("0"),
                rationale=f"Pre-screener failed open: {exc}",
                called_model=True,
                model_id=self.client.model_id,
            )

        verdict_raw = str(resp.get("verdict") or "HAS_GWP_OR_NEEDS_KIE").strip()
        confidence = _parse_confidence(resp.get("confidence"))
        rationale = str(resp.get("rationale") or "").strip()
        if verdict_raw == "NON_PCF_NO_CO2E" and confidence >= min_confidence:
            return PrescreenOutcome(
                skip_kie=True,
                verdict="NON_PCF_NO_CO2E",
                confidence=confidence,
                rationale=rationale or "Confirmed non-PCF document with zero CO2e/GWP data.",
                called_model=True,
                model_id=self.client.model_id,
            )
        verdict: Literal["NON_PCF_NO_CO2E", "HAS_GWP_OR_NEEDS_KIE", "SCANNED_OR_CHART_NEEDS_VLM"] = (
            "SCANNED_OR_CHART_NEEDS_VLM"
            if verdict_raw == "SCANNED_OR_CHART_NEEDS_VLM"
            else "HAS_GWP_OR_NEEDS_KIE"
        )
        return PrescreenOutcome(
            skip_kie=False,
            verdict=verdict,
            confidence=confidence,
            rationale=rationale or "Failing open to full KIE.",
            called_model=True,
            model_id=self.client.model_id,
        )

    def route_document_category(
        self,
        *,
        filename: str,
        text_sample: str,
        heuristic_category: str,
        heuristic_margin: int,
        min_confidence: Decimal = Decimal("0.80"),
    ) -> CategoryRoutingOutcome:
        """Fallback category classifier when keyword heuristic margin is ambiguous (<= 1)."""
        if heuristic_margin > 1 and heuristic_category in ALLOWED_DOC_CATEGORIES:
            return CategoryRoutingOutcome(
                category=heuristic_category,
                confidence=Decimal("1.0"),
                rationale="Deterministic keyword heuristic had clear margin.",
                called_model=False,
            )
        system_prompt = (
            "Classify this supplier environmental document into exactly one category: "
            '"construction_epd" (building/industrial materials EN 15804/ISO 14025 EPD) or '
            '"it_equipment_pcf" (servers, laptops, monitors, switches, electronics PCF/PER/Eco Declaration). '
            'Respond ONLY with JSON: {"category": "construction_epd" | "it_equipment_pcf", "confidence": 0.0-1.0, "rationale": str}.'
        )
        user_prompt = json.dumps(
            {"filename": filename, "text_sample": text_sample[:1500]},
            ensure_ascii=False,
        )
        try:
            resp = self.client.complete_json(
                system_prompt=system_prompt, user_prompt=user_prompt, max_tokens=140
            )
        except Exception as exc:
            return CategoryRoutingOutcome(
                category=heuristic_category,
                confidence=Decimal("0"),
                rationale=f"Category router failed open: {exc}",
                called_model=True,
                model_id=self.client.model_id,
            )

        cat = str(resp.get("category") or "").strip()
        confidence = _parse_confidence(resp.get("confidence"))
        rationale = str(resp.get("rationale") or "").strip()
        if cat in ALLOWED_DOC_CATEGORIES and confidence >= min_confidence:
            return CategoryRoutingOutcome(
                category=cat,
                confidence=confidence,
                rationale=rationale,
                called_model=True,
                model_id=self.client.model_id,
            )
        return CategoryRoutingOutcome(
            category=heuristic_category,
            confidence=confidence,
            rationale=f"Kept heuristic '{heuristic_category}' (router confidence={confidence}).",
            called_model=True,
            model_id=self.client.model_id,
        )

    def route_eeio_sector(
        self,
        *,
        description: str,
        catalog: tuple[EEIOFactor, ...],
        min_confidence: Decimal = Decimal("0.80"),
    ) -> EEIORoutingOutcome:
        """Fallback USEEIO sector selector when deterministic keyword match hits generic fallback."""
        valid_ids = {f.factor_id for f in catalog}
        compact_catalog = [
            {"factor_id": f.factor_id, "sector": f.sector_name, "category": f.category}
            for f in catalog
        ]
        system_prompt = (
            "Select the single best USEEIO factor_id from the provided closed catalog for the procurement item. "
            'Respond ONLY with JSON: {"factor_id": str | null, "confidence": 0.0-1.0, "rationale": str}. '
            "You MUST choose only a factor_id that exists verbatim in the catalog, or null if uncertain."
        )
        user_prompt = json.dumps(
            {"item_description": description[:240], "catalog": compact_catalog},
            ensure_ascii=False,
        )
        try:
            resp = self.client.complete_json(
                system_prompt=system_prompt, user_prompt=user_prompt, max_tokens=140
            )
        except Exception as exc:
            return EEIORoutingOutcome(
                factor_id=None,
                confidence=Decimal("0"),
                rationale=f"EEIO sector router failed open: {exc}",
                called_model=True,
                model_id=self.client.model_id,
            )

        chosen = str(resp.get("factor_id") or "").strip()
        confidence = _parse_confidence(resp.get("confidence"))
        rationale = str(resp.get("rationale") or "").strip()
        if chosen in valid_ids and confidence >= min_confidence:
            return EEIORoutingOutcome(
                factor_id=chosen,
                confidence=confidence,
                rationale=rationale,
                called_model=True,
                model_id=self.client.model_id,
            )
        return EEIORoutingOutcome(
            factor_id=None,
            confidence=confidence,
            rationale=rationale or "No high-confidence USEEIO match; keeping deterministic fallback.",
            called_model=True,
            model_id=self.client.model_id,
        )

    def find_missing_bridge_property(
        self,
        *,
        gap: DimensionalGap,
        ledger_description: str,
        ledger_unit: str,
        parsed_doc: ParsedDocument,
        document_id: str,
        document_sha256: str,
        product_variant_id: str,
        min_confidence: Decimal = Decimal("0.90"),
    ) -> MissingBridgeOutcome:
        """Targeted post-judge lookup for a single missing physical conversion property (strict fail-closed)."""
        _ = document_sha256
        snippets, page_texts = _collect_gap_snippets(parsed_doc, gap.missing_property_canonical)
        ledger_text = f"{ledger_description} {ledger_unit}".strip()
        allowed_unit_map = _BRIDGE_UNIT_NORMALIZATION.get(gap.missing_property_canonical, {})

        system_prompt = (
            "You are a strict Scope 3 audit inspector resolving a missing physical unit bridge. "
            "You NEVER perform arithmetic, NEVER guess or average a range, and NEVER assume a standard "
            "thickness/density when multiple values or a range are reported. "
            "Respond ONLY with a JSON object:\n"
            "{\n"
            '  "status": "single_grounded_value" | "range_or_multiple" | "not_found",\n'
            '  "source": "ledger" | "document" | "none",\n'
            '  "value_raw": verbatim numeric substring ONLY for single_grounded_value else null,\n'
            '  "unit_raw": verbatim unit ONLY for single_grounded_value else null,\n'
            '  "range_or_options_raw": verbatim range/options substring for range_or_multiple (e.g. "10 - 38 mm") else null,\n'
            '  "page_number": integer page number if source=="document" else null,\n'
            '  "evidence_excerpt": exact verbatim substring copied from ledger or document,\n'
            '  "confidence": number between 0.0 and 1.0,\n'
            '  "rationale": concise explanation\n'
            "}\n"
            "Strict Audit Rules:\n"
            "1. First check the ledger description/unit: if the ledger explicitly specifies a single unambiguous value for the missing property, use source='ledger' and status='single_grounded_value'.\n"
            "2. Otherwise check the document snippets: ONLY return status='single_grounded_value' if the product has ONE fixed, unambiguous value for the missing property.\n"
            "3. If the document reports a RANGE (e.g., '10 - 38 mm', '2.8mm~24mm') or MULTIPLE thickness/weight variants and the ledger does NOT specify which one was purchased, you MUST return status='range_or_multiple' with the verbatim range text and page_number.\n"
            "4. Never pick an average, nominal, or single endpoint out of a range."
        )
        user_prompt = json.dumps(
            {
                "purchase_unit": gap.purchase_unit_canonical,
                "factor_unit": gap.factor_unit_canonical,
                "missing_property": gap.missing_property_canonical,
                "missing_property_label": gap.missing_property_label,
                "allowed_units": list(gap.expected_units),
                "ledger_description": ledger_description[:280],
                "ledger_unit": ledger_unit[:120],
                "document_snippets": snippets,
            },
            ensure_ascii=False,
        )
        try:
            resp = self.client.complete_json(
                system_prompt=system_prompt, user_prompt=user_prompt, max_tokens=260
            )
        except Exception as exc:
            diag = (
                f"Need {gap.missing_property_label} to convert {gap.purchase_unit_canonical} -> "
                f"{gap.factor_unit_canonical}; targeted lookup failed ({exc})."
            )
            return MissingBridgeOutcome(
                accepted=False,
                status="not_found",
                conversion_property=None,
                diagnostic=diag,
                confidence=Decimal("0"),
                called_model=True,
                routing_meta={
                    "decision_model_id": self.client.model_id,
                    "missing_property": gap.missing_property_canonical,
                    "error": str(exc),
                },
            )

        status_raw = str(resp.get("status") or "not_found").strip()
        source_raw = str(resp.get("source") or "none").strip().casefold()
        value_raw = str(resp.get("value_raw") or "").strip()
        unit_raw = str(resp.get("unit_raw") or "").strip()
        range_raw = str(resp.get("range_or_options_raw") or "").strip()
        excerpt = str(resp.get("evidence_excerpt") or "").strip()
        rationale = str(resp.get("rationale") or "").strip()
        confidence = _parse_confidence(resp.get("confidence"))
        reported_page = resp.get("page_number")
        page_num: int | None = (
            int(reported_page) if isinstance(reported_page, int) and reported_page >= 1 else None
        )

        def _locate_in_doc(needle: str, preferred_page: int | None) -> int | None:
            if not needle:
                return None
            if preferred_page is not None and _excerpt_in_text(
                needle, page_texts.get(preferred_page, "")
            ):
                return preferred_page
            for pno, ptxt in sorted(page_texts.items()):
                if _excerpt_in_text(needle, ptxt):
                    return pno
            return None

        def _make_range_outcome(range_label: str, found_page: int | None, note: str) -> MissingBridgeOutcome:
            page_clause = f" (p. {found_page})" if found_page is not None else ""
            quoted = f" '{range_label}'" if range_label else ""
            diag = (
                f"Need {gap.missing_property_label} to convert {gap.purchase_unit_canonical} -> "
                f"{gap.factor_unit_canonical}; document reports range/multiple options{quoted}{page_clause} "
                f"without a single {gap.missing_property_canonical} in the ledger — confirm purchased value in HITL."
            )
            return MissingBridgeOutcome(
                accepted=False,
                status="range_or_multiple",
                conversion_property=None,
                diagnostic=diag,
                confidence=confidence,
                called_model=True,
                routing_meta={
                    "decision_model_id": self.client.model_id,
                    "missing_property": gap.missing_property_canonical,
                    "status": "range_or_multiple",
                    "range_or_options_raw": range_label or None,
                    "evidence_excerpt": excerpt or None,
                    "page_number": found_page,
                    "confidence": str(confidence),
                    "rationale": note,
                },
            )

        if status_raw == "range_or_multiple":
            needle = range_raw or excerpt
            found_page = _locate_in_doc(needle, page_num)
            if found_page is None and excerpt:
                found_page = _locate_in_doc(excerpt, page_num)
            grounded_label = needle if (found_page is not None or _excerpt_in_text(needle, ledger_text)) else ""
            return _make_range_outcome(grounded_label, found_page, rationale)

        if status_raw == "single_grounded_value" and confidence >= min_confidence:
            norm_unit_key = "".join(unit_raw.strip().casefold().split())
            mapped_unit = allowed_unit_map.get(norm_unit_key)
            val_dec = _parse_positive_decimal(value_raw)
            if mapped_unit is not None and val_dec is not None and excerpt:
                grounded_source: str | None = None
                grounded_page: int | None = None
                if source_raw == "ledger" and _excerpt_in_text(excerpt, ledger_text):
                    grounded_source = "ledger"
                elif source_raw == "document":
                    grounded_page = _locate_in_doc(excerpt, page_num)
                    if grounded_page is not None:
                        grounded_source = "document"
                elif _excerpt_in_text(excerpt, ledger_text):
                    grounded_source = "ledger"
                else:
                    grounded_page = _locate_in_doc(excerpt, page_num)
                    if grounded_page is not None:
                        grounded_source = "document"

                if grounded_source is not None and _token_appears_verbatim(value_raw, excerpt):
                    if grounded_source == "document" and _value_in_range_context(value_raw, excerpt):
                        return _make_range_outcome(
                            excerpt[:100],
                            grounded_page,
                            "Guardrail blocked auto-selection of range endpoint from document.",
                        )
                    prop = ConversionProperty(
                        property_id="prop-decision-bridge",
                        property_name_raw=gap.missing_property_canonical,
                        property_name_canonical=gap.missing_property_canonical,
                        value_raw=value_raw,
                        value=val_dec,
                        unit_raw=mapped_unit,
                        numerator_unit=gap.bridge_numerator_unit,
                        denominator_unit=gap.bridge_denominator_unit,
                        product_scope=document_id,
                        variant_scope=product_variant_id,
                        citation_ids=("cit-decision-bridge",),
                        mapping_status="mapped",
                        epistemic_status=EpistemicStatus.INFERRED_MAPPING,
                    )
                    page_clause = f" (p. {grounded_page})" if grounded_page is not None else ""
                    diag = (
                        f"Resolved {gap.missing_property_canonical}={value_raw} {mapped_unit} "
                        f"from {grounded_source}{page_clause}."
                    )
                    return MissingBridgeOutcome(
                        accepted=True,
                        status="single_grounded_value",
                        conversion_property=prop,
                        diagnostic=diag,
                        confidence=confidence,
                        called_model=True,
                        routing_meta={
                            "routed_by_decision_model": True,
                            "decision_model_id": self.client.model_id,
                            "missing_property": gap.missing_property_canonical,
                            "status": "single_grounded_value",
                            "source": grounded_source,
                            "value_raw": value_raw,
                            "unit_raw": mapped_unit,
                            "page_number": grounded_page,
                            "evidence_excerpt": excerpt[:240],
                            "confidence": str(confidence),
                            "rationale": rationale,
                        },
                    )

        diag_not_found = (
            f"Need {gap.missing_property_label} to convert {gap.purchase_unit_canonical} -> "
            f"{gap.factor_unit_canonical}; no single grounded {gap.missing_property_canonical} "
            f"found in ledger or document."
        )
        return MissingBridgeOutcome(
            accepted=False,
            status="not_found",
            conversion_property=None,
            diagnostic=diag_not_found,
            confidence=confidence,
            called_model=True,
            routing_meta={
                "decision_model_id": self.client.model_id,
                "missing_property": gap.missing_property_canonical,
                "status": "not_found",
                "proposed_status": status_raw,
                "confidence": str(confidence),
                "rationale": rationale or "No single verbatim bridge value verified.",
            },
        )
