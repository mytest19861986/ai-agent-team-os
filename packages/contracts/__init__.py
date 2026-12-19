"""Cross-module contracts: DTOs shared between core, providers, services and the API.

This package must stay dependency-light: only stdlib + pydantic/dataclasses.
It must never import core/providers/services (no cycles).
"""

from packages.contracts.schemas import (
    ConversationRef,
    FilePatch,
    HealthReport,
    PhaseOutcome,
    ProviderCapabilities,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
    TaskSpec,
)

__all__ = [
    "ConversationRef",
    "FilePatch",
    "HealthReport",
    "PhaseOutcome",
    "ProviderCapabilities",
    "ProviderRequest",
    "ProviderResult",
    "ProviderStatus",
    "TaskSpec",
]
