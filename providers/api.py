"""Official API adapters: OpenAI-compatible, Anthropic Messages, Gemini.

One adapter covers many providers via an api_style + base_url + model config:
openai, deepseek, qwen (DashScope compatible-mode), xAI/Grok, OpenRouter,
Mistral, local OpenAI-compatible servers, Anthropic, Gemini.

API keys are decrypted only inside the adapter for the HTTP call; they are
never included in prompts, messages, logs, task rows or UI responses.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx

from packages.contracts.schemas import (
    HealthReport,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)
from providers.base import BaseProvider, ProviderError

log = logging.getLogger(__name__)

DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "openai_api": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "deepseek_api": "https://api.deepseek.com/v1",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "qwen_api": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "grok": "https://api.x.ai/v1",
    "grok_api": "https://api.x.ai/v1",
    "xai": "https://api.x.ai/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "anthropic_api": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "gemini_api": "https://generativelanguage.googleapis.com/v1beta",
    "openrouter": "https://openrouter.ai/api/v1",
    "mistral": "https://api.mistral.ai/v1",
    "groq": "https://api.groq.com/openai/v1",
    "ollama_api": "http://localhost:11434/v1",
}


class APIProvider(BaseProvider):
    kind = "api"
    requires_login = False

    def __init__(self, account, box=None, manager=None, db=None) -> None:
        super().__init__(account, box, manager, db)
        self.service = getattr(account, "service", "openai")
        self.api_style = str(self.config.get("api_style") or self._default_style())
        self.base_url = str(self.config.get("base_url") or DEFAULT_BASE_URLS.get(self.service, "")).rstrip("/")
        self.timeout = float(self.config.get("timeout_s", 180))
        self.max_tokens = int(self.config.get("max_tokens", 4096))
        self.temperature = float(self.config.get("temperature", 0.2))

    def _default_style(self) -> str:
        if self.service in ("anthropic", "anthropic_api"):
            return "anthropic"
        if self.service in ("gemini", "gemini_api"):
            return "gemini"
        return "openai"

    # ------------------------------------------------------------------ health
    async def health(self) -> HealthReport:
        if not self.model:
            return HealthReport("error", "no model configured")
        if self.api_style != "openai":
            has_key = bool(self._secret())
            return HealthReport("ok" if has_key else "needs_login", "API key configured" if has_key else "API key missing")
        if not self.base_url:
            return HealthReport("error", "no base_url configured")
        if not self._secret():
            return HealthReport("needs_login", "API key missing")
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    self.base_url + "/models", headers=self._headers(), params=self._models_params()
                )
            if r.status_code in (401, 403):
                return HealthReport("needs_login", f"API rejected the key (HTTP {r.status_code})")
            if r.status_code == 429:
                return HealthReport("error", "API rate limited (not bypassed)")
            if r.status_code >= 500:
                return HealthReport("unavailable", f"API HTTP {r.status_code}")
            return HealthReport("ok", f"API reachable ({r.status_code})")
        except Exception as exc:
            return HealthReport("unavailable", f"{type(exc).__name__}: {str(exc)[:160]}")

    # ------------------------------------------------------------------ helpers
    def _key(self) -> str:
        key = self._secret()
        if not key:
            raise ProviderError("missing API key for this account")
        return key

    def _headers(self) -> dict[str, str]:
        if self.api_style == "anthropic":
            return {
                "x-api-key": self._key(),
                "anthropic-version": self.config.get("anthropic_version", "2023-06-01"),
                "content-type": "application/json",
            }
        if self.api_style == "gemini":
            return {"x-goog-api-key": self._key(), "content-type": "application/json"}
        return {"authorization": f"Bearer {self._key()}", "content-type": "application/json"}

    def _models_params(self) -> dict | None:
        if self.api_style == "gemini":
            return None
        return None

    def _error_status(self, status_code: int, body: str) -> ProviderStatus:
        if status_code in (401, 403):
            return ProviderStatus.LOGIN_REQUIRED
        if status_code == 429:
            return ProviderStatus.RATE_LIMITED
        if status_code in (408, 504):
            return ProviderStatus.TIMEOUT
        log.warning("API %s HTTP %s: %s", self.service, status_code, body[:200])
        return ProviderStatus.ERROR

    # -------------------------------------------------------------------- send
    async def send(self, request: ProviderRequest) -> ProviderResult:
        if not self.model:
            return ProviderResult(status=ProviderStatus.ERROR, error="no model configured")
        started = time.monotonic()
        try:
            if self.api_style == "anthropic":
                result = await self._send_anthropic(request)
            elif self.api_style == "gemini":
                result = await self._send_gemini(request)
            else:
                result = await self._send_openai(request)
        except ProviderError as exc:
            return ProviderResult(status=ProviderStatus.ERROR, error=str(exc))
        except httpx.TimeoutException:
            result = ProviderResult(status=ProviderStatus.TIMEOUT, error="API request timed out")
        except Exception as exc:
            result = ProviderResult(status=ProviderStatus.ERROR, error=f"{type(exc).__name__}: {str(exc)[:300]}")
        result.duration_ms = int((time.monotonic() - started) * 1000)
        return result

    async def _send_openai(self, request: ProviderRequest) -> ProviderResult:
        url = self.base_url
        if not url.endswith("/chat/completions"):
            url = url + "/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": False,
        }
        payload.update(self.config.get("extra_body") or {})
        timeout = httpx.Timeout(min(request.timeout_ms / 1000, self.timeout))
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, headers=self._headers(), json=payload)
        if r.status_code >= 400:
            return ProviderResult(status=self._error_status(r.status_code, r.text), error=r.text[:400])
        data = r.json()
        text = ""
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except Exception:
            text = ""
        if not text:
            text = data.get("output_text", "")
        return ProviderResult(
            status=ProviderStatus.OK if text else ProviderStatus.ERROR,
            text=text,
            error=None if text else "empty completion",
            raw={"usage": data.get("usage"), "id": data.get("id")},
        )

    async def _send_anthropic(self, request: ProviderRequest) -> ProviderResult:
        url = self.base_url + "/messages"
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        timeout = httpx.Timeout(min(request.timeout_ms / 1000, self.timeout))
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, headers=self._headers(), json=payload)
        if r.status_code >= 400:
            return ProviderResult(status=self._error_status(r.status_code, r.text), error=r.text[:400])
        data = r.json()
        parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        text = "".join(parts)
        return ProviderResult(status=ProviderStatus.OK if text else ProviderStatus.ERROR, text=text, raw=data)

    async def _send_gemini(self, request: ProviderRequest) -> ProviderResult:
        url = f"{self.base_url}/models/{self.model}:generateContent"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
            "generationConfig": {"maxOutputTokens": self.max_tokens, "temperature": self.temperature},
        }
        timeout = httpx.Timeout(min(request.timeout_ms / 1000, self.timeout))
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, headers=self._headers(), json=payload)
        if r.status_code >= 400:
            return ProviderResult(status=self._error_status(r.status_code, r.text), error=r.text[:400])
        data = r.json()
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if "text" in p)
        return ProviderResult(status=ProviderStatus.OK if text else ProviderStatus.ERROR, text=text, raw=data)
