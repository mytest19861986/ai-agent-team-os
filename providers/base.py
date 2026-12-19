"""Provider adapter contract.

Every AI service is reached through one adapter implementing this contract.
The workflow engine, messaging and UI never depend on a specific vendor.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from packages.contracts.schemas import (
    HealthReport,
    ProviderCapabilities,
    ProviderRequest,
    ProviderResult,
)


class ProviderError(RuntimeError):
    """Adapter-level failure that is not a normal provider status."""


class BaseProvider(ABC):
    kind: str = "base"
    service: str = "unknown"
    simulated: bool = False
    supports_files: bool = False
    requires_login: bool = False

    def __init__(self, account: Any, box: Any = None, manager: Any = None, db: Any = None) -> None:
        self.account = account
        self.box = box
        self.manager = manager
        self.db = db

    @property
    def account_id(self) -> str:
        return getattr(self.account, "id", "")

    @property
    def config(self) -> dict:
        return dict(getattr(self.account, "config", {}) or {})

    @property
    def model(self) -> str:
        return getattr(self.account, "model", "") or self.config.get("model", "")

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            service=self.service,
            kind=self.kind,
            supports_files=self.supports_files,
            requires_login=self.requires_login,
            simulated=self.simulated,
        )

    @abstractmethod
    async def health(self) -> HealthReport: ...

    @abstractmethod
    async def send(self, request: ProviderRequest) -> ProviderResult: ...

    async def aclose(self) -> None:
        return None

    # helpers -------------------------------------------------------------
    def _secret(self) -> str:
        if getattr(self.account, "secret_enc", None):
            if not self.box:
                raise ProviderError("secret box unavailable")
            return self.box.decrypt(self.account.secret_enc)
        env_var = self.config.get("env_var")
        if env_var:
            import os

            value = os.environ.get(env_var)
            if value:
                return value
        return ""

    def __repr__(self) -> str:  # pragma: no cover
        return f"<{self.__class__.__name__} {self.service} kind={self.kind} simulated={self.simulated}>"
