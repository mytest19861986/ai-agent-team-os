"""Scheduler: dependency order, claim/lease, completion and restart recovery."""

from __future__ import annotations

from datetime import timedelta

import pytest

from apps.api.services import build_services
from core.config import Settings
from core.models import Task, TaskStatus
from packages.shared.utils import utcnow


async def _project(services):
    agent = await services.agents.create(
        name="PM", role="project_manager", account_id=None, team_id="team_scheduler"
    )
    project = await services.projects.create(
        title="Scheduler test",
        goal="A goal long enough to satisfy the project creation validation.",
        team_id="team_scheduler",
    )
    return project, agent


@pytest.mark.asyncio
async def test_scheduler_dependencies_and_recovery(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        project, agent = await _project(services)
        first = await services.scheduler.create_task(
            project["id"], title="first", description="d", role="project_manager", phase="IMPLEMENTATION"
        )
        second = await services.scheduler.create_task(
            project["id"],
            title="second",
            description="d",
            role="project_manager",
            phase="IMPLEMENTATION",
            depends_on=[first.id],
        )
        ready = await services.scheduler.ready_tasks(project["id"])
        assert [t.id for t in ready] == [first.id]
        claimed = await services.scheduler.claim_task(first.id, agent["id"])
        assert claimed is not None
        assert claimed.status == TaskStatus.running
        assert claimed.lease_until is not None
        await services.scheduler.finish(first.id, success=True, summary="ok")
        ready = await services.scheduler.ready_tasks(project["id"])
        assert [t.id for t in ready] == [second.id]
        claimed2 = await services.scheduler.claim_task(second.id, agent["id"])
        assert claimed2 is not None
        await services.scheduler.finish(second.id, success=True, summary="ok")

        # simulate a process death: running task with an expired lease
        third = await services.scheduler.create_task(
            project["id"], title="third", description="d", role="project_manager"
        )
        claimed3 = await services.scheduler.claim_task(third.id, agent["id"])
        assert claimed3 is not None
        async with services.db.session() as s:
            row = (await s.execute(__import__("sqlalchemy").select(Task).where(Task.id == third.id))).scalar_one()
            row.lease_until = utcnow() - timedelta(minutes=5)
        recovered = await services.scheduler.recover_expired()
        assert recovered == 1
        tasks = {t["id"]: t for t in await services.scheduler.list_tasks(project["id"])}
        assert tasks[third.id]["status"] == "queued"
        stats = await services.scheduler.stats(project["id"])
        assert stats["total"] == 3
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_scheduler_cancel_and_priority(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        project, _ = await _project(services)
        task = await services.scheduler.create_task(project["id"], title="x", description="d", role="project_manager")
        await services.scheduler.set_priority(task.id, 7)
        rows = await services.scheduler.list_tasks(project["id"])
        assert rows[0]["priority"] == 7
        await services.scheduler.cancel(task.id)
        rows = await services.scheduler.list_tasks(project["id"])
        assert rows[0]["status"] == "cancelled"
    finally:
        await services.aclose()
