"""Provider account directories: one adapter per service, all behind one contract."""

from providers.base import BaseProvider, ProviderError
from providers.browser import BrowserProvider
from providers.api import APIProvider
from providers.ollama import OllamaProvider
from providers.manual import ManualProvider
from providers.scripted import ScriptedProvider
from providers.registry import build_provider, provider_catalog
from providers.router import ProviderRouter

__all__ = [
    "BaseProvider",
    "ProviderError",
    "BrowserProvider",
    "APIProvider",
    "OllamaProvider",
    "ManualProvider",
    "ScriptedProvider",
    "build_provider",
    "provider_catalog",
    "ProviderRouter",
]
