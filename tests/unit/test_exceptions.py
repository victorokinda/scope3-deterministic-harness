from src.exceptions import ContractError, ExceptionMetadata
from src.models.enums import ExceptionCode


def test_exception_serialization_preserves_cause_and_metadata() -> None:
    cause = ValueError("bad source record")
    error = ContractError(
        ExceptionMetadata(
            code=ExceptionCode.LEDGER_ROW_INVALID,
            message="ledger row invalid",
            affected_ids=("row-1",),
            retryable=False,
            remediation="review source row",
        ),
        cause=cause,
    )
    payload = error.as_dict()
    assert payload["code"] == "LEDGER_ROW_INVALID"
    assert payload["affected_ids"] == ["row-1"]
    assert "bad source record" in payload["cause"]
    assert error.__cause__ is cause
