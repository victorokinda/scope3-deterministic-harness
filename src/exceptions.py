"""Stable typed contract exceptions with preserved underlying causes."""

from dataclasses import dataclass

from .models.enums import ExceptionCode


@dataclass(frozen=True)
class ExceptionMetadata:
    code: ExceptionCode
    message: str
    affected_ids: tuple[str, ...] = ()
    retryable: bool = False
    remediation: str | None = None


class ContractError(Exception):
    def __init__(self, metadata: ExceptionMetadata, *, cause: BaseException | None = None) -> None:
        self.metadata = metadata
        self.cause = cause
        super().__init__(metadata.message)
        if cause is not None:
            self.__cause__ = cause

    def as_dict(self) -> dict[str, object]:
        return {
            "code": self.metadata.code.value,
            "message": self.metadata.message,
            "affected_ids": list(self.metadata.affected_ids),
            "retryable": self.metadata.retryable,
            "remediation": self.metadata.remediation,
            "cause": repr(self.cause) if self.cause else None,
        }


class CalculatorError(ContractError):
    """A deterministic calculation failure with a stable contract error code."""


def calculation_error(
    code: ExceptionCode, message: str, *affected_ids: str, remediation: str
) -> CalculatorError:
    return CalculatorError(
        ExceptionMetadata(code, message, tuple(affected_ids), False, remediation)
    )
