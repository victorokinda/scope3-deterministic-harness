"""Stage graph for orchestration and its decision gates."""

STAGES = ("ingest", "parse", "extract", "validate_judge", "calculation_or_hitl", "replay")
EDGES = {
    "ingest": ("parse",),
    "parse": ("extract",),
    "extract": ("validate_judge",),
    "validate_judge": ("calculation_or_hitl",),
    "calculation_or_hitl": ("replay",),
    "replay": (),
}


def reachable(start: str, target: str) -> bool:
    visited: set[str] = set()
    pending = [start]
    while pending:
        current = pending.pop()
        if current == target:
            return True
        if current not in visited:
            visited.add(current)
            pending.extend(EDGES.get(current, ()))
    return False
