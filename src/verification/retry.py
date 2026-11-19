"""Deterministic bounded repair orchestration; never retries unresolved ambiguity."""

from collections.abc import Callable
from dataclasses import dataclass

MAX_ATTEMPTS = 3


@dataclass(frozen=True)
class RetryAttempt:
    number: int
    repairable_issue: str | None = None
    ambiguity: str | None = None
    output: object | None = None


@dataclass(frozen=True)
class RetryResult:
    attempts: tuple[RetryAttempt, ...]
    abstention_code: str | None


def run_bounded_repairs(
    attempt: Callable[[int, str | None], RetryAttempt], *, max_attempts: int = MAX_ATTEMPTS
) -> RetryResult:
    if not 1 <= max_attempts <= MAX_ATTEMPTS:
        raise ValueError("attempt limit must be between one and three")
    history: list[RetryAttempt] = []
    repair: str | None = None
    for number in range(1, max_attempts + 1):
        result = attempt(number, repair)
        if result.number != number:
            raise ValueError("attempt callback returned an incorrect attempt number")
        history.append(result)
        if result.ambiguity:
            return RetryResult(tuple(history), result.ambiguity)
        if not result.repairable_issue:
            return RetryResult(tuple(history), None)
        repair = result.repairable_issue if number < max_attempts else None
    return RetryResult(tuple(history), None)
