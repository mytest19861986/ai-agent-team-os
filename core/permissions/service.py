"""Permissions, human approval and the audit trail.

Rules:
- system actions (startup, recovery) are allowed and audited
- agent actions are checked against the role's permission set
- sensitive actions create an ApprovalRequest; nothing is executed while pending
- an emergency stop blocks every agent/sandbox/provider action until cleared
"""

from __future__ import annotations

import logging
from typing import Any

from packages.shared.utils import new_id, utcnow

from core.config import get_settings
from core.security import approval_required, redact_secrets

log = logging.getLogger(__name__)

SYSTEM_ACTIONS = {
    "startup.recover",
    "system.maintenance",
    "approval.decide",
}


class PermissionDenied(PermissionError):
    pass


class ApprovalRequired(RuntimeError):
    def __init__(self, approval_id: str, action: str, reason: str) -> None:
        super().__init__(f"approval required for {action}")
        self.approval_id = approval_id
        self.action = action
        self.reason = reason


class EmergencyStopped(RuntimeError):
    pass


class PermissionService:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings or get_settings()

    # --------------------------------------------------------------- emergency
    async def is_stopped(self) -> bool:
        from sqlalchemy import select

        from core.models import Setting

        try:
            async with self.db.session() as s:
                row = (
                    await s.execute(select(Setting).where(Setting.key == "emergency_stop"))
                ).scalar_one_or_none()
                return bool(row and row.value)
        except Exception:
            return False

    async def emergency_stop(self, actor_id: str = "user", reason: str = "") -> None:
        from sqlalchemy import select

        from core.models import AuditEntry, Setting

        async with self.db.session() as s:
            row = (
                await s.execute(select(Setting).where(Setting.key == "emergency_stop"))
            ).scalar_one_or_none()
            if row:
                row.value = True
            else:
                s.add(Setting(key="emergency_stop", value=True))
            s.add(
                AuditEntry(
                    actor_type="user",
                    actor_id=actor_id,
                    action="system.emergency_stop",
                    target="global",
                    outcome="ok",
                    details={"reason": reason[:300]},
                )
            )
        if self.bus:
            await self.bus.publish("system.emergency_stop", reason=reason)
        log.warning("EMERGENCY STOP engaged")

    async def clear_emergency_stop(self, actor_id: str = "user") -> None:
        from sqlalchemy import select

        from core.models import AuditEntry, Setting

        async with self.db.session() as s:
            row = (
                await s.execute(select(Setting).where(Setting.key == "emergency_stop"))
            ).scalar_one_or_none()
            if row:
                row.value = False
            s.add(
                AuditEntry(
                    actor_type="user",
                    actor_id=actor_id,
                    action="system.clear_emergency_stop",
                    target="global",
                    outcome="ok",
                )
            )
        if self.bus:
            await self.bus.publish("system.emergency_stop_cleared")

    # ---------------------------------------------------------------- checks
    async def require(
        self,
        actor: Any,
        action: str,
        resource: str = "",
        context: dict | None = None,
        create_approval: bool = True,
    ) -> None:
        """Raise PermissionDenied/ApprovalRequired/EmergencyStopped or return None."""
        await self._ensure_not_stopped(actor, action)
        actor_type = getattr(actor, "actor_type", None) or (
            "agent" if getattr(actor, "account_id", None) is not None else "user"
        )
        actor_id = getattr(actor, "id", "anonymous")
        role_key = getattr(actor, "role", "")
        if actor_type == "agent":
            from core.roles import role_permissions

            if action not in role_permissions(role_key) and not action.startswith("message."):
                await self._audit(actor_type, actor_id, action, resource, "denied", {"reason": "role permission"})
                raise PermissionDenied(f"role '{role_key}' lacks permission '{action}'")
        if actor_type != "system" and approval_required(action, self.settings):
            approval = await self.request_approval(
                action=action,
                payload=context or {},
                reason=f"agent {actor_id} requested {action} on {resource}".strip(),
                requested_by=str(actor_id),
                project_id=(context or {}).get("project_id"),
            )
            await self._audit(actor_type, actor_id, action, resource, "pending", {"approval_id": approval.id})
            raise ApprovalRequired(approval.id, action, f"human approval required for {action}")
        await self._audit(actor_type, actor_id, action, resource, "ok", context or {})

    async def check_tool(self, agent: Any, tool: str, resource: str = "") -> None:
        from core.roles import role_tools

        allowed = set(role_tools(getattr(agent, "role", ""), getattr(agent, "tools_override", None) or None))
        if tool not in allowed:
            await self._audit("agent", getattr(agent, "id", ""), f"tool.{tool}", resource, "denied")
            raise PermissionDenied(f"agent {getattr(agent, 'name', '')} may not use tool '{tool}'")
        await self._audit("agent", getattr(agent, "id", ""), f"tool.{tool}", resource, "ok")

    async def _ensure_not_stopped(self, actor: Any, action: str) -> None:
        if getattr(actor, "actor_type", None) == "system":
            return
        if action in ("system.clear_emergency_stop",):
            return
        if await self.is_stopped():
            raise EmergencyStopped("emergency stop is active")

    # ------------------------------------------------------------- approvals
    async def request_approval(
        self,
        action: str,
        payload: dict,
        reason: str,
        requested_by: str = "system",
        project_id: str | None = None,
        run_id: str | None = None,
    ):
        from core.models import ApprovalRequest, ApprovalStatus

        async with self.db.session() as s:
            row = ApprovalRequest(
                id=new_id("appr"),
                project_id=project_id,
                run_id=run_id,
                requested_by=requested_by,
                action=action,
                payload=redact_secrets(str(payload))[:2000],
                reason=reason[:500],
                status=ApprovalStatus.pending,
            )
            s.add(row)
        if self.bus:
            await self.bus.publish(
                "approval.requested",
                approval_id=row.id,
                action=action,
                reason=reason[:200],
            )
        return row

    async def decide(self, approval_id: str, approve: bool, decided_by: str = "user") -> dict:
        from sqlalchemy import select

        from core.models import ApprovalRequest, ApprovalStatus, AuditEntry

        async with self.db.session() as s:
            row = (
                await s.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))
            ).scalar_one_or_none()
            if not row:
                raise ValueError("approval request not found")
            if row.status != ApprovalStatus.pending:
                return {"id": row.id, "status": row.status.value, "note": "already decided"}
            row.status = ApprovalStatus.approved if approve else ApprovalStatus.rejected
            row.decided_by = decided_by
            row.decided_at = utcnow()
            s.add(
                AuditEntry(
                    actor_type="user",
                    actor_id=decided_by,
                    action="approval.decide",
                    target=approval_id,
                    outcome="ok" if approve else "denied",
                    details={"action": row.action},
                )
            )
            result = {"id": row.id, "status": row.status.value}
        if self.bus:
            await self.bus.publish(
                "approval.decided", approval_id=approval_id, approved=approve, action=row.action
            )
        return result

    async def list_approvals(self, status: str | None = None) -> list[dict]:
        from sqlalchemy import select

        from core.models import ApprovalRequest

        async with self.db.session() as s:
            q = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
            if status:
                q = q.where(ApprovalRequest.status == status)
            rows = (await s.execute(q.limit(100))).scalars().all()
            return [
                {
                    "id": r.id,
                    "project_id": r.project_id,
                    "action": r.action,
                    "payload": r.payload,
                    "reason": r.reason,
                    "status": r.status.value if hasattr(r.status, "value") else str(r.status),
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]

    # ----------------------------------------------------------------- audit
    async def _audit(
        self,
        actor_type: str,
        actor_id: str,
        action: str,
        target: str,
        outcome: str,
        details: dict | None = None,
    ) -> None:
        from core.models import AuditEntry

        try:
            async with self.db.session() as s:
                s.add(
                    AuditEntry(
                        actor_type=actor_type,
                        actor_id=str(actor_id)[:40],
                        action=action,
                        target=(target or "")[:200],
                        outcome=outcome,
                        details=redact_secrets(str(details or {}))[:4000],
                    )
                )
        except Exception as exc:
            log.warning("audit write failed: %s", exc)
        if self.bus:
            await self.bus.publish(
                "audit.entry",
                actor_type=actor_type,
                actor_id=actor_id,
                action=action,
                target=target,
                outcome=outcome,
            )

    async def list_audit(self, limit: int = 200) -> list[dict]:
        from sqlalchemy import select

        from core.models import AuditEntry

        async with self.db.session() as s:
            rows = (await s.execute(select(AuditEntry).order_by(AuditEntry.ts.desc()).limit(limit))).scalars().all()
            return [
                {
                    "id": r.id,
                    "ts": r.ts.isoformat() if r.ts else None,
                    "actor_type": r.actor_type,
                    "actor_id": r.actor_id,
                    "action": r.action,
                    "target": r.target,
                    "outcome": r.outcome,
                    "details": r.details,
                }
                for r in rows
            ]
