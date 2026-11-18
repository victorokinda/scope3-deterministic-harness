"""Evidence-grounded extraction values consumed by deterministic calculation."""

from decimal import Decimal

from pydantic import Field

from .common import Id, StrictModel
from .enums import CanonicalUnit, EpistemicStatus, LifecycleModule


class ConversionProperty(StrictModel):
    property_id: Id
    property_name_raw: str
    property_name_canonical: str
    value_raw: str
    value: Decimal | None = None
    unit_raw: str
    numerator_unit: CanonicalUnit | None = None
    denominator_unit: CanonicalUnit | None = None
    product_scope: str | None = None
    variant_scope: str | None = None
    citation_ids: tuple[Id, ...]
    mapping_status: str
    epistemic_status: EpistemicStatus


class LifecycleValue(StrictModel):
    value_id: Id
    module: LifecycleModule
    value: Decimal
    value_raw: str
    unit_raw: str
    canonical_unit: str
    indicator_canonical: str
    product_variant_id: Id
    declared_unit_id: Id
    scenario_id: Id
    method_context: str
    display_decimals: int = Field(ge=0)
    citation_ids: tuple[Id, ...]
