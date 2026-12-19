"""Project lifecycle and API serialization (progress is derived from real state)."""

from __future__ import annotations

from packages.shared.utils import new_id, utcnow

from core.workflows.engine import PHASES, PHASE_INDEX


def phase_progress(phase: str) -> float:
    if phase == "PROJECT_DELIVERY":
        return 100.0
    idx = PHASE_INDEX.get(phase, 0)
    return round((idx / (len(PHASES) - 1)) * 100, 1)


def serialize_project(p, tasks: list[dict] | None = None, agents: list[dict] | None = None) -> dict:
    usage = dict(getattr(p, "usage", {}) or {})
    req = dict(getattr(p, "requirements", {}) or {})
    task_progress = None
    if tasks:
        done = sum(1 for t in tasks if t.get("status") == "passed")
        task_progress = round((done / len(tasks)) * 100, 1) if tasks else 0.0
    base = phase_progress(getattr(p, "phase", "USER_GOAL") or "USER_GOAL")
    combined = base if task_progress is None else round(base * 0.7 + task_progress * 0.3, 1)
    status = getattr(p, "status", None)
    status_value = status.value if hasattr(status, "value") else str(status)
    return {
        "id": p.id,
        "title": p.title,
        "goal": p.goal,
        "status": status_value,
        "phase": p.phase,
        "phase_index": PHASE_INDEX.get(p.phase, 0),
        "phase_count": len(PHASES),
        "phase_attempts": p.phase_attempts or {},
        "acceptance_criteria": p.acceptance_criteria or [],
        "requirements": req,
        "budget": p.budget or {},
        "usage": usage,
        "workspace": p.workspace,
        "team_id": p.team_id,
        "error_summary": p.error_summary,
        "progress": 100.0 if status_value == "delivered" else min(100.0, combined),
        "task_progress": task_progress,
        "simulated_calls": int(usage.get("simulated_calls", 0)),
        "total_calls": int(usage.get("provider_calls", 0)),
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "delivered_at": p.delivered_at.isoformat() if p.delivered_at else None,
        "agents": agents or [],
        "tasks": tasks or [],
    }


def serialize_run(r) -> dict:
    return {
        "id": r.id,
        "project_id": r.project_id,
        "status": r.status.value if hasattr(r.status, "value") else str(r.status),
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "ended_at": r.ended_at.isoformat() if r.ended_at else None,
        "stats": r.stats or {},
        "note": r.note,
    }


class ProjectService:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings

    async def create(
        self,
        *,
        title: str,
        goal: str,
        team_id: str,
        budget: dict | None = None,
        acceptance_criteria: list[str] | None = None,
    ) -> dict:
        from sqlalchemy import func, select

        from core.models import Agent, Project, ProjectStatus

        goal = (goal or "").strip()
        if len(goal) < 20:
            raise ValueError("goal must describe the project in at least 20 characters")
        async with self.db.session() as s:
            team_count = (
                await s.execute(select(func.count(Agent.id)).where(Agent.team_id == team_id))
            ).scalar_one()
            if not team_count:
                raise ValueError("team_id has no agents; build a team first")
            budget = dict(budget or {})
            budget.setdefault("max_minutes", getattr(self.settings, "default_max_minutes", 90))
            budget.setdefault("max_calls", getattr(self.settings, "max_provider_calls_per_project", 200))
            budget.setdefault("max_messages", getattr(self.settings, "max_messages_per_project", 600))
            project = Project(
                id=new_id("prj"),
                title=(title or goal[:80])[:200],
                goal=goal[:8000],
                status=ProjectStatus.draft,
                phase="USER_GOAL",
                budget=budget,
                acceptance_criteria=acceptance_criteria or [],
                team_id=team_id,
            )
            s.add(project)
            result = serialize_project(project)
        if self.bus:
            await self.bus.publish("project.created", project_id=result["id"], title=result["title"])
        return result

    async def get(self, project_id: str, *, with_tasks: bool = True, with_agents: bool = True) -> dict:
        from sqlalchemy import select

        from core.models import Agent, Project, Task

        async with self.db.session() as s:
            project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not project:
                raise ValueError("project not found")
            tasks = []
            if with_tasks:
                rows = (
                    await s.execute(
                        select(Task).where(Task.project_id == project_id).order_by(Task.created_at.asc())
                    )
                ).scalars().all()
                from core.scheduler import serialize_task

                tasks = [serialize_task(t) for t in rows]
            agents = []
            if with_agents and project.team_id:
                rows = (await s.execute(select(Agent).where(Agent.team_id == project.team_id))).scalars().all()
                from core.agents import serialize_agent

                agents = [serialize_agent(a) for a in rows]
            return serialize_project(project, tasks, agents)

    async def list(self) -> list[dict]:
        from sqlalchemy import select

        from core.models import Project

        async with self.db.session() as s:
            rows = (await s.execute(select(Project).order_by(Project.created_at.desc()))).scalars().all()
            return [serialize_project(p) for p in rows]

    async def list_runs(self, project_id: str) -> list[dict]:
        from sqlalchemy import select

        from core.models import ProjectRun

        async with self.db.session() as s:
            rows = (
                await s.execute(
                    select(ProjectRun).where(ProjectRun.project_id == project_id).order_by(ProjectRun.started_at.desc())
                )
            ).scalars().all()
            return [serialize_run(r) for r in rows]

    async def get_run(self, run_id: str) -> dict:
        from sqlalchemy import select

        from core.models import ProjectRun

        async with self.db.session() as s:
            row = (await s.execute(select(ProjectRun).where(ProjectRun.id == run_id))).scalar_one_or_none()
            if not row:
                raise ValueError("run not found")
            return serialize_run(row)

    async def dashboard(self) -> dict:
        from sqlalchemy import func, select

        from core.models import (
            Agent,
            ApprovalRequest,
            ApprovalStatus,
            Project,
            ProviderAccount,
            ProviderCall,
            Task,
        )

        async with self.db.session() as s:
            projects = (await s.execute(select(Project))).scalars().all()
            agents = (await s.execute(select(Agent))).scalars().all()
            accounts = (await s.execute(select(ProviderAccount))).scalars().all()
            tasks = (await s.execute(select(Task))).scalars().all()
            calls = (await s.execute(select(ProviderCall))).scalars().all()
            pending = (
                await s.execute(
                    select(func.count(ApprovalRequest.id)).where(ApprovalRequest.status == ApprovalStatus.pending)
                )
            ).scalar_one()
        status_counts: dict[str, int] = {}
        for p in projects:
            key = p.status.value if hasattr(p.status, "value") else str(p.status)
            status_counts[key] = status_counts.get(key, 0) + 1
        task_counts: dict[str, int] = {}
        for t in tasks:
            key = t.status.value if hasattr(t.status, "value") else str(t.status)
            task_counts[key] = task_counts.get(key, 0) + 1
        health_counts: dict[str, int] = {}
        for a in accounts:
            key = a.health.value if hasattr(a.health, "value") else str(a.health)
            health_counts[key] = health_counts.get(key, 0) + 1
        simulated = sum(1 for c in calls if c.simulated)
        recent = sorted(projects, key=lambda p: p.created_at or utcnow(), reverse=True)[:5]
        return {
            "projects": {
                "total": len(projects),
                "by_status": status_counts,
                "running": status_counts.get("running", 0),
                "delivered": status_counts.get("delivered", 0),
                "failed": status_counts.get("failed", 0),
            },
            "agents": len(agents),
            "accounts": {"total": len(accounts), "by_health": health_counts},
            "tasks": {"total": len(tasks), "by_status": task_counts},
            "provider_calls": {"total": len(calls), "simulated": simulated, "real": len(calls) - simulated},
            "pending_approvals": pending,
            "recent_projects": [serialize_project(p) for p in recent],
            "generated_at": utcnow().isoformat(),
        }
