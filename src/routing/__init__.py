"""Audited, zero-arithmetic decision and routing fallbacks outside src/calculator."""

from .decision_router import (
    CANONICAL_PURCHASE_UNITS,
    CategoryRoutingOutcome,
    DecisionModelClient,
    DecisionRouter,
    EEIORoutingOutcome,
    OpenAIDecisionClient,
    PrescreenOutcome,
    UnitRoutingOutcome,
)

__all__ = [
    "CANONICAL_PURCHASE_UNITS",
    "CategoryRoutingOutcome",
    "DecisionModelClient",
    "DecisionRouter",
    "EEIORoutingOutcome",
    "OpenAIDecisionClient",
    "PrescreenOutcome",
    "UnitRoutingOutcome",
]
