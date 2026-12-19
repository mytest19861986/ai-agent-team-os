"""Ollama adapter for local models (alternative to browser/API access)."""

from __future__ import annotations

import logging

import httpx

from packages.contracts.schemas import (
    HealthReport,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)
from providers.base import BaseProvider

log = logging.getLogger(__name__)


class OllamaProvider(BaseProvider):
    kind = "ollama"
    requires_login = False

    def __init__(self, account, box=None, manager=None, db=None) -> None:
        super().__init__(account, box, manager, db)
        self.service = "ollama"
        self.base_url = str(self.config.get("base_url") or "http://localhost:11434").rstrip("/")
        self.timeout = float(self.config.get("timeout_s", 300))

    async def health(self) -> HealthReport:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(self.base_url + "/api/tags")
            if r.status_code == 200:
                models = [m.get("name", "") for m in r.json().get("models", [])]
                if self.model and self.model not in models:
                    return HealthReport("error", f"model '{self.model}' is not pulled; available: {models}")
                return HealthReport("ok", f"Ollama reachable; models: {models}")
            return HealthReport("unavailable", f"Ollama HTTP {r.status_code}")
        except Exception as exc:
            return HealthReport("unavailable", f"Ollama is not reachable at {self.base_url}: {exc}")

    async def send(self, request: ProviderRequest) -> ProviderResult:
        if not self.model:
            return ProviderResult(status=ProviderStatus.ERROR, error="no Ollama model configured")
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "stream": False,
            "options": self.config.get("options") or {},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(self.base_url + "/api/chat", json=payload)
            if r.status_code >= 400:
                return ProviderResult(status=ProviderStatus.ERROR, error=r.text[:400])
            data = r.json()
            text = (data.get("message") or {}).get("content", "")
            return ProviderResult(
                status=ProviderStatus.OK if text else ProviderStatus.ERROR,
                text=text,
                error=None if text else "empty completion",
                raw=data,
            )
        except httpx.TimeoutException:
            return ProviderResult(status=ProviderStatus.TIMEOUT, error="Ollama request timed out")
        except Exception as exc:
            return ProviderResult(status=ProviderStatus.ERROR, error=f"{type(exc).__name__}: {str(exc)[:200]}")
