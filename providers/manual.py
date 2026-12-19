"""Manual provider: a human pastes the model's answer into the UI/API.

This is the fallback that keeps the platform usable when browser login is not
possible and no API key is available. It is explicitly NOT an AI call and must
never be reported as autonomous. Requests are persisted so the UI can show
what is pending; in-process events deliver the pasted answer.

Labeled clearly in the UI as "manual / human-in-the-loop".
"""

from __future__ import annotations

import asyncio
import logging

from packages.contracts.schemas import (
    HealthReport,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)

from core.models import ManualRequest
from packages.shared.utils import utcnow
from providers.base import BaseProvider

log = logging.getLogger(__name__)

_PENDING: dict[str, asyncio.Event] = {}


class ManualProvider(BaseProvider):
    kind = "manual"
    requires_login = False

    def __init__(self, account, box=None, manager=None, db=None) -> None:
        super().__init__(account, box, manager, db)
        self.service = "manual"
        self.bus = None

    async def health(self) -> HealthReport:
        return HealthReport(
            "ok",
            "manual mode: the request is queued and a human pastes the answer in the UI",
        )

    async def send(self, request: ProviderRequest) -> ProviderResult:
        if not self.db:
            return ProviderResult(status=ProviderStatus.ERROR, error="manual provider has no database")
        request_id = request.request_id
        event = asyncio.Event()
        _PENDING[request_id] = event
        timeout_s = max(request.timeout_ms, 3_600_000) / 1000
        try:
            async with self.db.session() as s:
                s.add(
                    ManualRequest(
                        id=request_id,
                        account_id=self.account_id,
                        project_id=request.project_id,
                        task_id=request.task_id,
                        agent_id=self.account_id,
                        prompt=request.prompt,
                        status="pending",
                    )
                )
            if self.bus:
                try:
                    await self.bus.publish(
                        "manual.requested", request_id=request_id, prompt=request.prompt[:300]
                    )
                except Exception:
                    pass
            try:
                await asyncio.wait_for(event.wait(), timeout=timeout_s)
            except asyncio.TimeoutError:
                await _mark(self.db, request_id, "expired")
                return ProviderResult(status=ProviderStatus.TIMEOUT, error="no human answer was provided")
            row = await _get(self.db, request_id)
            if row and row.status == "answered" and row.response.strip():
                return ProviderResult(
                    status=ProviderStatus.OK,
                    text=row.response,
                    error=None,
                    simulated=False,
                    raw={"mode": "manual", "request_id": request_id},
                )
            return ProviderResult(status=ProviderStatus.ERROR, error=row.response if row else "manual request lost")
        finally:
            _PENDING.pop(request_id, None)

    @classmethod
    def submit(cls, request_id: str, response: str, db=None) -> bool:
        event = _PENDING.get(request_id)
        if not event or db is None:
            return False
        asyncio.create_task(_mark(db, request_id, "answered", response))
        event.set()
        return True

    @classmethod
    def cancel(cls, request_id: str) -> bool:
        event = _PENDING.get(request_id)
        if event:
            event.set()
            return True
        return False


async def _get(db, request_id: str):
    from sqlalchemy import select

    async with db.session() as s:
        return (await s.execute(select(ManualRequest).where(ManualRequest.id == request_id))).scalar_one_or_none()


async def _mark(db, request_id: str, status: str, response: str = "") -> None:
    from sqlalchemy import select

    try:
        async with db.session() as s:
            row = (
                await s.execute(select(ManualRequest).where(ManualRequest.id == request_id))
            ).scalar_one_or_none()
            if row:
                row.status = status
                row.response = response
                row.answered_at = utcnow() if status == "answered" else None
    except Exception as exc:
        log.warning("could not update manual request %s: %s", request_id, exc)


async def expire_stale_manual_requests(db) -> int:
    """Called at startup: requests waiting for a dead process can no longer be answered."""
    from sqlalchemy import select

    try:
        async with db.session() as s:
            rows = (
                await s.execute(select(ManualRequest).where(ManualRequest.status == "pending"))
            ).scalars().all()
            for row in rows:
                row.status = "expired"
                row.response = "process restarted before a human answered"
            return len(rows)
    except Exception:
        return 0
