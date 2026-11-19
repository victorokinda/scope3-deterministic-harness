"""Small presentational helpers shared by Streamlit and isolated tests."""

from typing import Any


def filter_cases(
    cases: list[Any],
    *,
    project: str = "All",
    category: str = "All",
    state: str = "All",
    severity: str = "All",
    reason: str = "All",
    assignee: str = "All",
) -> list[Any]:
    result = cases
    criteria = {
        "project": project,
        "category": category,
        "state": state,
        "severity": severity,
        "reason": reason,
        "assignee": assignee,
    }
    for key, wanted in criteria.items():
        if wanted != "All":
            result = [case for case in result if str(getattr(case, key, "")) == wanted]
    return result
