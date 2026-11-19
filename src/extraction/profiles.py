"""Purpose-bound extraction profiles."""

import hashlib
import json

from pydantic import model_validator

from ..models.common import Hash256, Id, StrictModel


class ExtractionProfile(StrictModel):
    profile_id: Id
    version: str
    purpose: str
    requested_fields: tuple[str, ...]
    sha256: Hash256 | None = None
    decimal_separator: str | None = None
    thousands_separator: str | None = None

    @model_validator(mode="after")
    def valid_locale_separators(self) -> "ExtractionProfile":
        if self.decimal_separator not in {None, ".", ","}:
            raise ValueError("decimal_separator must be '.' or ','")
        if self.thousands_separator not in {None, ".", ","}:
            raise ValueError("thousands_separator must be '.' or ','")
        if (
            self.decimal_separator is not None
            and self.decimal_separator == self.thousands_separator
        ):
            raise ValueError("decimal and thousands separators must differ")
        if (self.decimal_separator is None) != (self.thousands_separator is None):
            raise ValueError("declare both numeric separators or leave both unspecified")
        return self

    def content_hash(self) -> str:
        payload = self.model_dump(mode="json", exclude={"sha256"})
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
