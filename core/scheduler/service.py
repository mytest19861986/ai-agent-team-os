"""Task scheduler: dependency-aware queue, leases, retries and recovery.

Every task is a DB row. `claim` is the only way a task becomes running; the
lease prevents two workers from owning the same task. On restart, expired
leases are returned to the queue so work resumes instead of duplicating.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from packages.shared.events import EVT_TASK_CHANGED
from packages.shared.utils import new_id, utcnow
from core.models import Task, TaskStatus

log = logging.getLogger(__name__)

LEASE_SECONDS = 900


def serialize_task(t: Task) -> dict:
    return {
        "id": t.id,
        "project_id": t.project_id,
        "run_id": t.run_id,
        "title": t.title,
        "description": t.description,
        "phase": t.phase,
        "role": t.role,
        "assignee_id": t.assignee_id,
        "status": t.status.value if hasattr(t.status, "value") else str(t.status),
        "priority": t.priority,
        "attempt": t.attempt,
        "max_attempts": t.max_attempts,
        "depends_on": t.depends_on or [],
        "acceptance": t.acceptance or [],
        "result_summary": t.result_summary,
        "artifacts": t.artifacts or [],
        "error": t.error,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "started_at": t.started_at.isoformat() if t.started_at else None,
        "finished_at": t.finished_at.isoformat() if t.finished_at else None,
    }


class Scheduler:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings

    async def _emit(self, task: Task, event: str = "changed") -> None:
        if self.bus:
            await self.bus.publish(EVT_TASK_CHANGED, task=serialize_task(task), event=event)

    async def create_task(
        self,
        project_id: str,
        *,
        title: str,
        description: str,
        role: str,
        phase: str = "",
        run_id: str | None = None,
        depends_on: list[str] | None = None,
        acceptance: list[str] | None = None,
        priority: int = 0,
        max_attempts: int | None = None,
    ) -> Task:
        async with self.db.session() as s:
            task = Task(
                id=new_id("task"),
                project_id=project_id,
                run_id=run_id,
                title=title[:300],
                description=description[:4000],
                phase=phase,
                role=role,
                status=TaskStatus.queued,
                priority=priority,
                max_attempts=max_attempts or getattr(self.settings, "max_fix_attempts", 3),
                depends_on=depends_on or [],
                acceptance=acceptance or [],
            )
            s.add(task)
        await self._emit(task, "created")
        return task

    async def _deps_satisfied(self, task: Task) -> bool:
        if not task.depends_on:
            return True
        from sqlalchemy import select

        async with self.db.session() as s:
            rows = (
                await s.execute(select(Task).where(Task.id.in_(task.depends_on)))
            ).scalars().all()
        by_id = {r.id: r for r in rows}
        for dep in task.depends_on:
            row = by_id.get(dep)
            if row is None:
                continue  # missing dependency id: do not deadlock forever
            status = row.status.value if hasattr(row.status, "value") else str(row.status)
            if status != "passed":
                return False
        return True

    async def ready_tasks(self, project_id: str, role: str | None = None) -> list[Task]:
        from sqlalchemy import select

        async with self.db.session() as s:
            q = select(Task).where(
                Task.project_id == project_id,
                Task.status.in_([TaskStatus.queued, TaskStatus.assigned]),
            )
            if role:
                q = q.where(Task.role == role)
            rows = (await s.execute(q.order_by(Task.priority.desc(), Task.created_at.asc()))).scalars().all()
        ready = []
        for t in rows:
            if await self._deps_satisfied(t):
                ready.append(t)
        return ready

    async def claim_task(self, task_id: str, assignee_id: str) -> Task | None:
        """Claim a specific task for a known assignee (dependency already checked)."""
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not row or row.status not in (TaskStatus.queued, TaskStatus.assigned):
                return None
            row.status = TaskStatus.running
            row.assignee_id = assignee_id
            row.started_at = utcnow()
            row.lease_until = utcnow() + timedelta(seconds=LEASE_SECONDS)
            row.heartbeat_at = utcnow()
            row.attempt = (row.attempt or 0) + 1
            result = serialize_task(row)
        if self.bus:
            await self.bus.publish(EVT_TASK_CHANGED, task=result, event="claimed")
        return row

    async def assign(self, task_id: str, assignee_id: str) -> dict:
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not row:
                return {"id": task_id, "status": "missing"}
            row.assignee_id = assignee_id
            if row.status == TaskStatus.queued:
                row.status = TaskStatus.assigned
            result = serialize_task(row)
        if self.bus:
            await self.bus.publish(EVT_TASK_CHANGED, task=result, event="assigned")
        return result

    async def claim_next(self, project_id: str, role: str, assignee_id: str) -> Task | None:
        tasks = await self.ready_tasks(project_id, role)
        for task in tasks:
            async with self.db.session() as s:
                from sqlalchemy import select

                row = (
                    await s.execute(select(Task).where(Task.id == task.id))
                ).scalar_one_or_none()
                if not row or row.status not in (TaskStatus.queued, TaskStatus.assigned):
                    continue
                row.status = TaskStatus.running
                row.assignee_id = assignee_id
                row.started_at = utcnow()
                row.lease_until = utcnow() + timedelta(seconds=LEASE_SECONDS)
                row.heartbeat_at = utcnow()
                row.attempt = (row.attempt or 0) + 1
            await self._emit(row, "claimed")
            return row
        return None

    async def heartbeat(self, task_id: str) -> None:
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if row and row.status == TaskStatus.running:
                row.heartbeat_at = utcnow()
                row.lease_until = utcnow() + timedelta(seconds=LEASE_SECONDS)

    async def finish(
        self,
        task_id: str,
        *,
        success: bool,
        summary: str = "",
        artifacts: list[str] | None = None,
        error: str = "",
    ) -> dict:
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not row:
                return {"id": task_id, "status": "missing"}
            row.status = TaskStatus.passed if success else TaskStatus.failed
            row.result_summary = (summary or "")[:2000]
            row.artifacts = artifacts or row.artifacts or []
            row.error = (error or "")[:2000]
            row.finished_at = utcnow()
            row.lease_until = None
            await s.flush()
            result = serialize_task(row)
        if self.bus:
            await self.bus.publish(EVT_TASK_CHANGED, task=result, event="passed" if success else "failed")
        return result

    async def requeue(self, task_id: str, reason: str = "") -> None:
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not row:
                return
            row.status = TaskStatus.queued
            row.assignee_id = None
            row.lease_until = None
            row.error = reason[:500]
            result = serialize_task(row)
        if self.bus:
            await self.bus.publish(EVT_TASK_CHANGED, task=result, event="requeued")

    async def cancel(self, task_id: str) -> dict:
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not row:
                return {"id": task_id, "status": "missing"}
            row.status = TaskStatus.cancelled
            row.finished_at = utcnow()
            row.lease_until = None
            result = serialize_task(row)
        if self.bus:
            await self.bus.publish(EVT_TASK_CHANGED, task=result, event="cancelled")
        return result

    async def set_priority(self, task_id: str, priority: int) -> dict:
        from sqlalchemy import select

        async with self.db.session() as s:
            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not row:
                return {"id": task_id, "status": "missing"}
            row.priority = int(priority)
            result = serialize_task(row)
        return result

    async def recover_expired(self) -> int:
        """Return tasks whose lease expired (process died) to the queue."""
        from sqlalchemy import select

        now = utcnow()
        recovered = 0
        async with self.db.session() as s:
            rows = (
                await s.execute(
                    select(Task).where(Task.status == TaskStatus.running, Task.lease_until < now)
                )
            ).scalars().all()
            for row in rows:
                row.status = TaskStatus.queued
                row.assignee_id = None
                row.lease_until = None
                row.error = "lease expired; recovered after restart"
                recovered += 1
        if recovered:
            log.warning("recovered %s expired task leases", recovered)
            if self.bus:
                await self.bus.publish("system.recovered_tasks", count=recovered)
        return recovered

    async def stats(self, project_id: str) -> dict:
        from sqlalchemy import func, select

        async with self.db.session() as s:
            rows = (
                await s.execute(
                    select(Task.status, func.count(Task.id)).where(Task.project_id == project_id).group_by(Task.status)
                )
            ).all()
        out = {s.value: 0 for s in TaskStatus}
        for status, count in rows:
            out[status.value if hasattr(status, "value") else str(status)] = count
        out["total"] = sum(out.values())
        return out

    async def list_tasks(self, project_id: str, status: str | None = None) -> list[dict]:
        from sqlalchemy import select

        async with self.db.session() as s:
            q = select(Task).where(Task.project_id == project_id)
            if status:
                q = q.where(Task.status == status)
            rows = (await s.execute(q.order_by(Task.priority.desc(), Task.created_at.asc()))).scalars().all()
            return [serialize_task(t) for t in rows]
