"""Project trace export: provider calls, phases, messages and tasks as JSONL."""

from __future__ import annotations

import json
from typing import Any

import httpx

from core.security import redact_secrets
from packages.shared.utils import utcnow


class TraceService:
    def __init__(self, db, settings=None, bus=None) -> None:
        self.db = db
        self.settings = settings
        self.bus = bus

    async def project_events(self, project_id: str, limit: int = 5000) -> list[dict]:
        from sqlalchemy import select

        from core.models import AuditEntry, Message, ProviderCall, Task

        events: list[dict] = []
        limit = max(1, min(20000, int(limit)))
        async with self.db.session() as s:
            calls = (
                await s.execute(
                    select(ProviderCall)
                    .where(ProviderCall.project_id == project_id)
                    .order_by(ProviderCall.created_at.asc())
                    .limit(limit)
                )
            ).scalars().all()
            for c in calls:
                events.append(
                    {
                        "ts": _iso(c.created_at),
                        "kind": "provider_call",
                        "name": f"{c.provider}/{c.model}",
                        "id": c.id,
                        "request_id": c.request_id,
                        "data": {
                            "status": c.status,
                            "prompt_chars": c.prompt_chars,
                            "response_chars": c.response_chars,
                            "duration_ms": c.duration_ms,
                            "simulated": bool(c.simulated),
                            "account_id": c.account_id,
                            "agent_id": c.agent_id,
                            "task_id": c.task_id,
                            "error": redact_secrets(c.error or "")[:200],
                        },
                    }
                )
            audits = (
                await s.execute(
                    select(AuditEntry)
                    .where(AuditEntry.target == project_id)
                    .order_by(AuditEntry.ts.asc())
                    .limit(limit)
                )
            ).scalars().all()
            for a in audits:
                # some audit writers store details as a JSON string; normalize both
                raw = a.details or {}
                details = raw if isinstance(raw, dict) else {"text": str(raw)[:400]}
                events.append(
                    {
                        "ts": _iso(a.ts),
                        "kind": "audit",
                        "name": a.action,
                        "actor": f"{a.actor_type}:{a.actor_id}",
                        "outcome": a.outcome,
                        "summary": redact_secrets(str(details.get("summary", "")))[:240],
                        "elapsed_ms": details.get("elapsed_ms"),
                    }
                )
            messages = (
                await s.execute(
                    select(Message)
                    .where(Message.project_id == project_id)
                    .order_by(Message.created_at.asc())
                    .limit(limit)
                )
            ).scalars().all()
            for m in messages:
                events.append(
                    {
                        "ts": _iso(m.created_at),
                        "kind": "message",
                        "sender": m.sender_name,
                        "recipient": m.recipient,
                        "message_kind": getattr(m.kind, "value", m.kind),
                        "chars": len(m.content or ""),
                        "channel": m.channel,
                    }
                )
            tasks = (
                await s.execute(select(Task).where(Task.project_id == project_id).order_by(Task.created_at.asc()))
            ).scalars().all()
            for t in tasks:
                events.append(
                    {
                        "ts": _iso(t.created_at),
                        "kind": "task",
                        "id": t.id,
                        "role": t.role,
                        "status": getattr(t.status, "value", t.status),
                        "attempt": t.attempt,
                        "phase": t.phase,
                        "title": t.title[:160],
                    }
                )
        events.sort(key=lambda e: e["ts"] or "")
        return events[:limit]

    async def export_jsonl(self, project_id: str, limit: int = 5000) -> str:
        events = await self.project_events(project_id, limit=limit)
        return "\n".join(json.dumps(e, ensure_ascii=False) for e in events)

    async def push(
        self,
        project_id: str,
        *,
        url: str | None = None,
        token: str | None = None,
        timeout_s: float = 10.0,
    ) -> dict:
        """POST the JSONL export to a collector (off unless configured).

        The exporter is generic: it sends `{project_id, exported_at, events}`.
        It never includes prompt bodies, API keys, cookies or raw message text.
        """
        url = url or getattr(self.settings, "trace_export_url", "") or ""
        token = token or getattr(self.settings, "trace_export_token", "") or ""
        if not url:
            raise ValueError("trace export URL is not configured (AITOS_TRACE_EXPORT_URL)")
        events = await self.project_events(project_id)
        payload = {"project_id": project_id, "exported_at": utcnow().isoformat(), "events": events}
        headers = {"content-type": "application/json"}
        if token:
            headers["authorization"] = f"Bearer {token}"
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            r = await client.post(url, json=payload, headers=headers)
        if r.status_code >= 400:
            raise RuntimeError(f"trace export failed: HTTP {r.status_code} {r.text[:160]}")
        return {"status": "exported", "events": len(events), "http_status": r.status_code, "bytes": len(r.content)}


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None
