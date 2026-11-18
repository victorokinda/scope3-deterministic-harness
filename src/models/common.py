"""Shared immutable, strict schema primitives."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)


def _sha256(value: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("must be a 64-character lowercase SHA-256 digest")
    return value


Hash256 = Annotated[str, AfterValidator(_sha256)]
Id = Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]
FiniteDecimal = Annotated[Decimal, Field()]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, use_enum_values=True)

    @field_validator("*", mode="before")
    @classmethod
    def reject_non_finite_decimal(cls, value: Any) -> Any:
        if isinstance(value, Decimal) and not value.is_finite():
            raise ValueError("decimal values must be finite")
        return value
