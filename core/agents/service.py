"""Agent and team management."""

from __future__ import annotations

import logging
from typing import Any

from packages.shared.utils import new_id, utcnow

from core.roles import ROLES, role_tools

log = logging.getLogger(__name__)


def serialize_agent(a, account=None) -> dict:
    return {
        "id": a.id,
        "name": a.name,
        "role": a.role,
        "description": a.description,
        "account_id": a.account_id,
        "model": a.model,
        "system_prompt": a.system_prompt,
        "tools_override": a.tools_override or [],
        "team_id": a.team_id,
        "status": a.status,
        "max_parallel_tasks": a.max_parallel_tasks,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "account": {
            "id": account.id,
            "service": account.service,
            "label": account.label,
            "kind": account.kind.value if hasattr(account.kind, "value") else str(account.kind),
            "health": account.health.value if hasattr(account.health, "value") else str(account.health),
            "simulated": (account.kind.value if hasattr(account.kind, "value") else str(account.kind)) == "scripted",
        }
        if account
        else None,
    }


class AgentService:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings

    async def _account(self, account_id: str | None):
        if not account_id:
            return None
        from sqlalchemy import select

        from core.models import ProviderAccount

        async with self.db.session() as s:
            return (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))
            ).scalar_one_or_none()

    async def create(
        self,
        *,
        name: str,
        role: str,
        account_id: str | None,
        model: str = "",
        system_prompt: str = "",
        tools_override: list[str] | None = None,
        team_id: str | None = None,
        max_parallel_tasks: int = 1,
        description: str = "",
    ) -> dict:
        from core.models import Agent

        if role not in ROLES:
            raise ValueError(f"unknown role '{role}'; valid: {sorted(ROLES)}")
        account = await self._account(account_id)
        if account_id and not account:
            raise ValueError("provider account not found")
        r = ROLES[role]
        async with self.db.session() as s:
            row = Agent(
                id=new_id("agent"),
                name=(name or r.name)[:80],
                role=role,
                description=(description or r.description)[:500],
                account_id=account_id,
                model=(model or r.default_model)[:80],
                system_prompt=system_prompt or r.system_prompt,
                tools_override=list(tools_override or []),
                team_id=team_id,
                max_parallel_tasks=max(1, min(4, int(max_parallel_tasks))),
            )
            s.add(row)
        result = serialize_agent(row, account)
        if self.bus:
            await self.bus.publish("agent.created", agent={k: v for k, v in result.items() if k != "system_prompt"})
        return result

    async def update(self, agent_id: str, **fields) -> dict:
        from sqlalchemy import select

        from core.models import Agent, ProviderAccount

        allowed = {"name", "role", "description", "account_id", "model", "system_prompt", "tools_override", "team_id", "max_parallel_tasks", "status"}
        data = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if "role" in data and data["role"] not in ROLES:
            raise ValueError(f"unknown role '{data['role']}'")
        if "account_id" in data and not await self._account(data["account_id"]):
            raise ValueError("provider account not found")
        async with self.db.session() as s:
            row = (await s.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
            if not row:
                raise ValueError("agent not found")
            for k, v in data.items():
                setattr(row, k, v)
            account = (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == row.account_id))
            ).scalar_one_or_none()
            result = serialize_agent(row, account)
        return result

    async def get(self, agent_id: str) -> dict:
        from sqlalchemy import select

        from core.models import Agent, ProviderAccount

        async with self.db.session() as s:
            row = (await s.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
            if not row:
                raise ValueError("agent not found")
            account = (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == row.account_id))
            ).scalar_one_or_none()
            return serialize_agent(row, account)

    async def list(self, team_id: str | None = None) -> list[dict]:
        from sqlalchemy import select

        from core.models import Agent, ProviderAccount

        async with self.db.session() as s:
            q = select(Agent).order_by(Agent.created_at.asc())
            if team_id:
                q = q.where(Agent.team_id == team_id)
            rows = (await s.execute(q)).scalars().all()
            accounts = {
                a.id: a
                for a in (await s.execute(select(ProviderAccount))).scalars().all()
            }
            return [serialize_agent(r, accounts.get(r.account_id)) for r in rows]

    async def delete(self, agent_id: str) -> bool:
        from sqlalchemy import delete, select

        from core.models import Agent, Task, TaskStatus

        async with self.db.session() as s:
            running = (
                await s.execute(
                    select(Task).where(Task.assignee_id == agent_id, Task.status == TaskStatus.running)
                )
            ).scalars().first()
            if running:
                raise ValueError("agent has a running task; cancel it first")
            result = await s.execute(delete(Agent).where(Agent.id == agent_id))
            return bool(result.rowcount)

    async def set_status(self, agent_id: str, status: str) -> None:
        from sqlalchemy import select

        from core.models import Agent

        async with self.db.session() as s:
            row = (await s.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
            if row and status in {"idle", "busy", "error"}:
                row.status = status

    async def create_team(
        self,
        *,
        team_id: str | None = None,
        members: list[dict],
        name_suffix: str = "",
    ) -> dict:
        """Create a team from [{role, name?, account_id, model?, max_parallel_tasks?}]."""
        if not members:
            raise ValueError("team needs at least one member")
        tid = team_id or new_id("team")
        created = []
        for m in members:
            role = m.get("role")
            if role not in ROLES:
                raise ValueError(f"unknown role '{role}'")
            r = ROLES[role]
            created.append(
                await self.create(
                    name=(m.get("name") or r.name + (f" {name_suffix}" if name_suffix else "")),
                    role=role,
                    account_id=m.get("account_id"),
                    model=m.get("model") or r.default_model,
                    system_prompt=m.get("system_prompt") or r.system_prompt,
                    tools_override=m.get("tools_override") or [],
                    team_id=tid,
                    max_parallel_tasks=m.get("max_parallel_tasks", 1),
                )
            )
        return {"team_id": tid, "agents": created}

    async def default_team(self, *, account_id: str | None, team_id: str | None = None) -> dict:
        from core.roles import default_team

        members = [
            {
                **m,
                "account_id": account_id,
            }
            for m in default_team()
        ]
        return await self.create_team(team_id=team_id, members=members)
