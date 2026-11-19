from src.verification.retry import RetryAttempt, run_bounded_repairs


def test_retry_limit_is_three_and_ambiguity_is_not_retried() -> None:
    calls = []

    def attempt(number: int, repair: str | None) -> RetryAttempt:
        calls.append((number, repair))
        return RetryAttempt(number=number, repairable_issue="schema" if number < 3 else None)

    result = run_bounded_repairs(attempt)
    assert [item[0] for item in calls] == [1, 2, 3]
    assert len(result.attempts) == 3


def test_irreducible_ambiguity_stops_immediately() -> None:
    result = run_bounded_repairs(
        lambda number, repair: RetryAttempt(number=number, ambiguity="AMBIGUOUS_VARIANT")
    )
    assert len(result.attempts) == 1
    assert result.abstention_code == "AMBIGUOUS_VARIANT"
