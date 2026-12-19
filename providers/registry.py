"""Provider factory and public catalog (used by the API/UI and docs)."""

from __future__ import annotations

from typing import Any

from packages.contracts.schemas import ProviderCapabilities
from providers.api import APIProvider, DEFAULT_BASE_URLS
from providers.base import BaseProvider
from providers.browser import BrowserProvider
from providers.manual import ManualProvider
from providers.ollama import OllamaProvider
from providers.profiles import BROWSER_PROFILES
from providers.scripted import ScriptedProvider

API_SERVICE_LABELS = {
    "openai": "OpenAI API",
    "openai_api": "OpenAI API",
    "anthropic": "Anthropic API",
    "anthropic_api": "Anthropic API",
    "gemini": "Gemini API",
    "gemini_api": "Gemini API",
    "deepseek": "DeepSeek API",
    "deepseek_api": "DeepSeek API",
    "qwen": "Qwen (DashScope) API",
    "qwen_api": "Qwen (DashScope) API",
    "dashscope": "Qwen (DashScope) API",
    "grok": "xAI Grok API",
    "grok_api": "xAI Grok API",
    "xai": "xAI Grok API",
    "openrouter": "OpenRouter API",
    "mistral": "Mistral API",
    "groq": "Groq API",
    "ollama_api": "Ollama (OpenAI-compatible)",
    "custom": "Custom OpenAI-compatible API",
}


def build_provider(account: Any, box: Any, manager: Any = None, db: Any = None) -> BaseProvider:
    kind = getattr(account.kind, "value", account.kind)
    service = getattr(account, "service", "")
    if kind == "browser":
        return BrowserProvider(account, box=box, manager=manager, db=db)
    if kind == "api":
        return APIProvider(account, box=box, manager=manager, db=db)
    if kind == "ollama":
        return OllamaProvider(account, box=box, manager=manager, db=db)
    if kind == "manual":
        return ManualProvider(account, box=box, manager=manager, db=db)
    if kind == "scripted":
        return ScriptedProvider(account, box=box, manager=manager, db=db)
    raise ValueError(f"unsupported provider kind: {kind} (service={service})")


def is_browser_service(service: str) -> bool:
    return service in BROWSER_PROFILES


def provider_catalog() -> list[dict]:
    """What the UI offers when adding an account. No secrets included."""
    out: list[dict] = []
    for service, profile in BROWSER_PROFILES.items():
        out.append(
            {
                "service": service,
                "label": profile.name,
                "kind": "browser",
                "requires_login": True,
                "simulated": False,
                "supports_files": True,
                "notes": profile.notes,
            }
        )
    for service, label in API_SERVICE_LABELS.items():
        out.append(
            {
                "service": service,
                "label": label,
                "kind": "api",
                "requires_login": False,
                "simulated": False,
                "supports_files": False,
                "base_url": DEFAULT_BASE_URLS.get(service, ""),
            }
        )
    out.append(
        {
            "service": "ollama",
            "label": "Ollama (local model)",
            "kind": "ollama",
            "requires_login": False,
            "simulated": False,
            "supports_files": False,
        }
    )
    out.append(
        {
            "service": "manual",
            "label": "Manual (human pastes answer)",
            "kind": "manual",
            "requires_login": False,
            "simulated": False,
            "supports_files": False,
        }
    )
    out.append(
        {
            "service": "scripted",
            "label": "Scripted simulator (TESTS/DEMO ONLY)",
            "kind": "scripted",
            "requires_login": False,
            "simulated": True,
            "supports_files": False,
        }
    )
    return out


def capabilities_for(account: Any) -> ProviderCapabilities:
    kind = getattr(account.kind, "value", account.kind)
    simulated = kind == "scripted"
    return ProviderCapabilities(
        service=getattr(account, "service", ""),
        kind=str(kind),
        supports_files=kind == "browser",
        requires_login=kind == "browser",
        simulated=simulated,
    )
