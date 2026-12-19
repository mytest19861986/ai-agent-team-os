"""Provider router: the only path from core to a model/account.

Responsibilities:
- resolve an agent to its provider account
- enforce project budgets and per-account minimum interval
- write a ProviderCall row BEFORE the outbound call and update it after
- translate adapter results into normal statuses; never retry login/CAPTCHA
- publish live telemetry without prompts or secrets
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Any

from packages.contracts.schemas import (
    ConversationRef,
    HealthReport,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)
from packages.shared.utils import utcnow
from providers.registry import build_provider, capabilities_for

log = logging.getLogger(__name__)


class BudgetExceeded(RuntimeError):
    pass


class AccountUnavailable(RuntimeError):
    pass


class ProviderRouter:
    def __init__(self, db, box, browser_manager=None, bus=None, settings=None) -> None:
        self.db = db
        self.box = box
        self.browser = browser_manager
        self.bus = bus
        self.settings = settings
        self._providers: dict[str, Any] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------------ util
    def _lock(self, account_id: str) -> asyncio.Lock:
        return self._locks.setdefault(account_id, asyncio.Lock())

    async def _account(self, account_id: str):
        from sqlalchemy import select

        from core.models import ProviderAccount

        async with self.db.session() as s:
            return (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))
            ).scalar_one_or_none()

    def _provider(self, account):
        key = account.id
        cached = self._providers.get(key)
        if cached is not None:
            return cached
        provider = build_provider(account, self.box, manager=self.browser, db=self.db)
        if hasattr(provider, "bus"):
            provider.bus = self.bus
        self._providers[key] = provider
        return provider

    def capabilities(self, account) -> dict:
        c = capabilities_for(account)
        return c.__dict__.copy()

    async def health_check(self, account_id: str) -> HealthReport:
        account = await self._account(account_id)
        if not account:
            return HealthReport("error", "unknown account")
        if not account.enabled:
            return HealthReport("disabled", "account is disabled")
        provider = self._provider(account)
        report = await provider.health()
        async with self.db.session() as s:
            from sqlalchemy import select

            from core.models import HealthState, ProviderAccount

            row = (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))
            ).scalar_one_or_none()
            if row:
                row.health = HealthState(report.state) if report.state in [e.value for e in HealthState] else row.health
                row.health_detail = report.detail[:500]
                row.last_health_at = utcnow()
        if self.bus:
            await self.bus.publish("provider.health", account_id=account_id, state=report.state)
        return report

    # ------------------------------------------------------------------ call
    async def call(
        self,
        *,
        agent: Any,
        project: Any,
        prompt: str,
        task: Any = None,
        phase: str = "",
        attachments: list[str] | None = None,
        conversation_id: str | None = None,
        run_id: str | None = None,
        request_id: str | None = None,
    ) -> ProviderResult:
        from packages.shared.utils import new_id

        from core.models import ProviderCall

        if not agent or not getattr(agent, "account_id", None):
            return ProviderResult(status=ProviderStatus.ERROR, error="agent has no provider account")
        account = await self._account(agent.account_id)
        if not account:
            return ProviderResult(status=ProviderStatus.ERROR, error="provider account not found")
        if not account.enabled:
            return ProviderResult(status=ProviderStatus.ERROR, error="provider account is disabled")

        budget_error = self._check_budget(project)
        if budget_error:
            raise BudgetExceeded(budget_error)

        provider = self._provider(account)
        request = ProviderRequest(
            request_id=request_id or new_id("req"),
            project_id=getattr(project, "id", ""),
            task_id=getattr(task, "id", "") if task else "",
            provider=account.service,
            prompt=prompt,
            conversation_id=conversation_id,
            timeout_ms=self.settings.browser_timeout_ms if self.settings else 180_000,
            attachments=attachments or [],
        )

        # Persist intent before the call; this is the idempotency/audit anchor.
        call_row = ProviderCall(
            project_id=getattr(project, "id", None),
            run_id=run_id,
            task_id=getattr(task, "id", None) if task else None,
            account_id=account.id,
            agent_id=getattr(agent, "id", None),
            request_id=request.request_id,
            provider=account.service,
            model=provider.model or getattr(agent, "model", "") or "",
            status="running",
            prompt_chars=len(prompt),
            simulated=provider.simulated,
        )
        async with self.db.session() as s:
            s.add(call_row)

        started = time.monotonic()
        result: ProviderResult
        try:
            async with self._lock(account.id):
                if provider.kind not in ("manual", "scripted"):
                    await self._rate_limit(account.id)
                result = await provider.send(request)
        except Exception as exc:
            log.warning("provider call failed (%s): %s", account.service, exc)
            result = ProviderResult(status=ProviderStatus.ERROR, error=f"{type(exc).__name__}: {str(exc)[:300]}")
        duration_ms = int((time.monotonic() - started) * 1000)
        result.duration_ms = result.duration_ms or duration_ms
        if result.text:
            result.text = result.text[: self.settings.context_max_chars if self.settings else 60000]

        async with self.db.session() as s:
            from sqlalchemy import select

            from core.models import Agent, ProviderAccount, ProviderCall as PC

            row = (
                await s.execute(select(PC).where(PC.id == call_row.id))
            ).scalar_one_or_none()
            if row:
                row.status = result.status.value
                row.response_chars = len(result.text or "")
                row.duration_ms = result.duration_ms
                row.conversation_id = result.conversation.conversation_id if result.conversation else ""
                row.error = (result.error or "")[:1000]
            acc = (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == account.id))
            ).scalar_one_or_none()
            if acc:
                acc.calls_count = (acc.calls_count or 0) + 1
                acc.last_used_at = utcnow()
                if result.status is ProviderStatus.LOGIN_REQUIRED:
                    from core.models import HealthState

                    acc.health = HealthState.needs_login
                    acc.health_detail = "manual login required; no automatic retry"
                elif result.status is ProviderStatus.RATE_LIMITED:
                    from core.models import HealthState

                    acc.health = HealthState.error
                    acc.health_detail = "provider rate limited/CAPTCHA; not bypassed"

        # usage counters live on the project row
        async with self.db.session() as s:
            from sqlalchemy import select

            from core.models import Project

            proj = (
                await s.execute(select(Project).where(Project.id == getattr(project, "id", "")))
            ).scalar_one_or_none()
            if proj:
                usage = dict(proj.usage or {})
                usage["provider_calls"] = int(usage.get("provider_calls", 0)) + 1
                usage["simulated_calls"] = int(usage.get("simulated_calls", 0)) + (1 if result.simulated else 0)
                usage["last_provider"] = account.service
                proj.usage = usage

        if self.bus:
            await self.bus.publish(
                "provider.call",
                request_id=request.request_id,
                account_id=account.id,
                provider=account.service,
                status=result.status.value,
                duration_ms=result.duration_ms,
                simulated=result.simulated,
                agent_id=getattr(agent, "id", None),
                phase=phase,
                task_id=getattr(task, "id", None) if task else None,
            )
        return result

    async def _rate_limit(self, account_id: str) -> None:
        interval = (self.settings.browser_min_interval_ms if self.settings else 4000) / 1000
        last = getattr(self, "_last_call", {})
        wait = interval - (time.monotonic() - last.get(account_id, 0))
        if wait > 0:
            await asyncio.sleep(wait)
        if not hasattr(self, "_last_call"):
            self._last_call = {}
        self._last_call[account_id] = time.monotonic()

    def _check_budget(self, project) -> str | None:
        if not project:
            return None
        usage = dict(getattr(project, "usage", {}) or {})
        budget = dict(getattr(project, "budget", {}) or {})
        max_calls = int(budget.get("max_calls", getattr(self.settings, "max_provider_calls_per_project", 200)))
        if int(usage.get("provider_calls", 0)) >= max_calls:
            return f"provider call budget exhausted ({max_calls})"
        max_messages = int(budget.get("max_messages", getattr(self.settings, "max_messages_per_project", 600)))
        if int(usage.get("messages", 0)) >= max_messages:
            return f"message budget exhausted ({max_messages})"
        max_minutes = int(budget.get("max_minutes", getattr(self.settings, "default_max_minutes", 90)))
        created = getattr(project, "created_at", None)
        if created:
            from packages.shared.utils import ensure_utc

            created = ensure_utc(created)
        if created and utcnow() - created > timedelta(minutes=max_minutes):
            return f"project time budget exhausted ({max_minutes} minutes)"
        return None

    async def close_all(self) -> None:
        for provider in list(self._providers.values()):
            try:
                await provider.aclose()
            except Exception:
                pass
        self._providers.clear()
