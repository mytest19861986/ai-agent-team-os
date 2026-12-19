"""Webhook channel: signed outbound events + authenticated inbound goal creation.

This is the boundary for external messaging bots (AstrBot and friends) without
linking any of them into the core. A channel registers a URL + shared token,
receives HMAC-signed events, and can create a project through
`POST /api/channels/inbound/<token>` with a JSON body.

Safety:
- tokens are encrypted at rest with the master key; listings only show a hint
- every event is signed with `X-AITOS-Signature` (HMAC-SHA256, sha256=<hex>)
- outbound payloads are redacted and never contain prompts, keys or cookies
- an inbound goal still goes through the normal project/budget validation and
  requires `team_id`; it is audited as `channel.inbound_project`
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from core.security import constant_time_equals, redact_secrets

KEY = "channel_webhooks"
DEFAULT_EVENTS = [
    "project.created",
    "run.started",
    "run.finished",
    "project.phase_changed",
    "agent.message",
    "approval.requested",
    "approval.decided",
    "evaluation.finished",
    "system.emergency_stop",
]
SECRETISH = ("key", "token", "secret", "password", "cookie", "authorization", "credential")


def sign_payload(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _clean(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return "…"
    if isinstance(value, dict):
        return {k: _clean(v, depth + 1) for k, v in value.items() if not any(s in str(k).lower() for s in SECRETISH)}
    if isinstance(value, (list, tuple)):
        return [_clean(v, depth + 1) for v in value[:50]]
    if isinstance(value, str):
        return redact_secrets(value)[:500]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact_secrets(str(value))[:500]


class WebhookService:
    def __init__(self, db, bus, settings=None, crypto=None, projects=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings
        self.crypto = crypto
        self.projects = projects
        self._task: asyncio.Task | None = None

    # ------------------------------------------------------------- storage
    async def _load(self) -> list[dict]:
        from sqlalchemy import select

        from core.models import Setting

        async with self.db.session() as s:
            row = (await s.execute(select(Setting).where(Setting.key == KEY))).scalar_one_or_none()
            return list((row.value if row else []) or [])

    async def _save(self, hooks: list[dict]) -> None:
        from sqlalchemy import select

        from core.models import Setting

        async with self.db.session() as s:
            row = (await s.execute(select(Setting).where(Setting.key == KEY))).scalar_one_or_none()
            if row:
                row.value = hooks
            else:
                s.add(Setting(key=KEY, value=hooks))

    def _token(self, hook: dict) -> str:
        if not self.crypto:
            return ""
        return self.crypto.decrypt(hook.get("token_enc", ""))

    def _public(self, hook: dict) -> dict:
        return {
            "id": hook["id"],
            "label": hook.get("label", ""),
            "url": hook.get("url", ""),
            "events": list(hook.get("events") or []),
            "active": bool(hook.get("active", True)),
            "token_hint": hook.get("token_hint", ""),
            "last_status": hook.get("last_status"),
            "last_at": hook.get("last_at"),
            "last_error": hook.get("last_error"),
            "created_at": hook.get("created_at"),
        }

    async def list(self) -> list[dict]:
        return [self._public(h) for h in await self._load()]

    async def register(self, *, url: str, token: str, events: list[str] | None = None, label: str = "") -> dict:
        url = (url or "").strip()
        token = (token or "").strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("webhook url must start with http:// or https://")
        if len(token) < 12:
            raise ValueError("webhook token must be at least 12 characters")
        if not self.crypto:
            raise RuntimeError("master key unavailable: cannot store webhook tokens")
        chosen = sorted({e for e in (events or DEFAULT_EVENTS) if e in DEFAULT_EVENTS})
        if not chosen:
            raise ValueError("no supported events selected")
        hooks = await self._load()
        if any(h.get("url") == url for h in hooks):
            raise ValueError("this webhook url is already registered")
        from packages.shared.utils import new_id, utcnow

        hook = {
            "id": new_id("hook"),
            "label": label[:80],
            "url": url,
            "events": chosen,
            "active": True,
            "token_enc": self.crypto.encrypt(token),
            "token_hint": "…" + token[-4:],
            "created_at": utcnow().isoformat(),
        }
        hooks.append(hook)
        await self._save(hooks)
        return self._public(hook)

    async def delete(self, hook_id: str) -> bool:
        hooks = await self._load()
        kept = [h for h in hooks if h.get("id") != hook_id]
        if len(kept) == len(hooks):
            return False
        await self._save(kept)
        return True

    # ------------------------------------------------------------- delivery
    def matches(self, hook: dict, event_type: str) -> bool:
        if not hook.get("active", True):
            return False
        events = hook.get("events") or []
        return not events or event_type in events

    async def dispatch(self, event, hooks: list[dict] | None = None) -> list[dict]:
        hooks = hooks if hooks is not None else await self._load()
        payload = {
            "event": event.type,
            "data": _clean(dict(getattr(event, "data", {}) or {})),
            "ts": getattr(event, "ts", time.time()),
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        deliveries: list[dict] = []
        changed = False
        for hook in hooks:
            if not self.matches(hook, event.type):
                continue
            secret = self._token(hook)
            if not secret:
                continue
            headers = {
                "content-type": "application/json",
                "X-AITOS-Event": event.type,
                "X-AITOS-Signature": sign_payload(secret, body),
                "X-AITOS-Timestamp": str(int(time.time())),
            }
            status = None
            error = ""
            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    r = await client.post(hook["url"], content=body, headers=headers)
                status = r.status_code
                if r.status_code >= 400:
                    error = f"HTTP {r.status_code}"
            except Exception as exc:
                error = f"{type(exc).__name__}: {str(exc)[:120]}"
            hook["last_status"] = status
            hook["last_at"] = time.time()
            hook["last_error"] = error
            changed = True
            deliveries.append({"hook_id": hook["id"], "status": status, "error": error})
        if changed:
            await self._save(hooks)
        return deliveries

    async def listen(self) -> None:
        if not self.bus:
            return
        async for event in self.bus.subscribe():
            try:
                await self.dispatch(event)
            except Exception:
                continue

    def start(self) -> None:
        if self.bus and self._task is None:
            self._task = asyncio.create_task(self.listen())

    async def aclose(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    # -------------------------------------------------------------- inbound
    async def accept_inbound(self, token: str, payload: dict) -> dict:
        hooks = await self._load()
        hook = None
        for h in hooks:
            secret = self._token(h)
            if secret and constant_time_equals(secret, token or ""):
                hook = h
                break
        if not hook or not hook.get("active", True):
            raise PermissionError("invalid channel token")
        payload = dict(payload or {})
        goal = str(payload.get("goal") or "").strip()
        title = str(payload.get("title") or "").strip() or goal[:80]
        team_id = str(payload.get("team_id") or "").strip()
        if len(goal) < 20:
            raise ValueError("goal must describe the project in at least 20 characters")
        if not team_id:
            raise ValueError("team_id is required for channel-created projects")
        if not self.projects:
            raise RuntimeError("project service unavailable")
        project = await self.projects.create(
            title=title,
            goal=goal,
            team_id=team_id,
            acceptance_criteria=[str(x) for x in (payload.get("acceptance_criteria") or [])][:20] or None,
        )
        from core.models import AuditEntry

        async with self.db.session() as s:
            s.add(
                AuditEntry(
                    actor_type="system",
                    actor_id=f"channel:{hook['id']}",
                    action="channel.inbound_project",
                    target=project["id"],
                    outcome="ok",
                    details={"title": title[:120], "note": "goal came from an external channel"},
                )
            )
        return {**project, "source": "channel", "channel_id": hook["id"]}
