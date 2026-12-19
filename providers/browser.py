"""Browser adapters (ChatGPT, Claude, Gemini, Qwen, DeepSeek, Grok, Copilot, Perplexity).

The adapter only forwards a prompt and returns the visible assistant text.
It never reads cookies into the model context and never attempts to bypass
CAPTCHA, rate limits or account controls.
"""

from __future__ import annotations

import logging

from packages.contracts.schemas import (
    ConversationRef,
    HealthReport,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)
from providers.base import BaseProvider
from providers.profiles import get_profile

log = logging.getLogger(__name__)


class BrowserProvider(BaseProvider):
    kind = "browser"
    supports_files = True
    requires_login = True

    def __init__(self, account, box=None, manager=None, db=None) -> None:
        super().__init__(account, box, manager, db)
        if manager is None:
            raise RuntimeError("BrowserProvider requires a BrowserManager")
        self.service = getattr(account, "service", "browser")
        overrides = dict(self.config)
        overrides.pop("scenario", None)
        self.profile = get_profile(self.service, overrides)

    async def health(self) -> HealthReport:
        return await self.manager.health(
            self.account_id, self.service, base_url=self.config.get("base_url", ""), profile=self.profile
        )

    async def login(self, headless: bool | None = None) -> HealthReport:
        return await self.manager.login(self.account_id, self.service, headless=headless, profile=self.profile)

    async def stop(self) -> None:
        await self.manager.close_account(self.account_id)

    async def send(self, request: ProviderRequest) -> ProviderResult:
        try:
            result = await self.manager.send(
                self.account_id,
                self.service,
                request.prompt,
                conversation_id=request.conversation_id,
                timeout_ms=request.timeout_ms,
                attachments=request.attachments or None,
                profile=self.profile,
            )
        except Exception as exc:
            log.warning("browser adapter %s failed: %s", self.service, exc)
            return ProviderResult(status=ProviderStatus.ERROR, error=str(exc)[:400], simulated=False)

        status = result.get("status", ProviderStatus.ERROR)
        text = result.get("text", "")
        conversation = None
        if result.get("conversation_id") or result.get("url"):
            conversation = ConversationRef(
                conversation_id=result.get("conversation_id") or result.get("url"),
                url=result.get("url"),
            )
        return ProviderResult(
            status=status if isinstance(status, ProviderStatus) else ProviderStatus(status),
            text=text,
            conversation=conversation,
            error=result.get("error"),
            duration_ms=int(result.get("duration_ms", 0)),
            simulated=False,
        )

    async def aclose(self) -> None:
        await self.stop()
