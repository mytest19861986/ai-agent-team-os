"""Recovery: a persisted running project resumes and finishes after a restart."""

from __future__ import annotations

import time

import pytest

from apps.api.services import build_services
from core.config import Settings
from core.models import Project, ProjectStatus


@pytest.mark.asyncio
async def test_persisted_running_project_resumes_after_restart(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        agent = await services.agents.create(
            name="PM", role="project_manager", account_id=None, team_id="team_recover"
        )
        from core.models import HealthState, ProviderAccount, ProviderKind
        from packages.shared.utils import new_id

        async with services.db.session() as s:
            account = ProviderAccount(
                id=new_id("prov"),
                service="scripted",
                label="sim",
                kind=ProviderKind.scripted,
                config={"scenario": "todo_demo"},
                health=HealthState.ok,
            )
            s.add(account)
        await services.agents.update(agent["id"], account_id=account.id)
        team = await services.agents.default_team(account_id=account.id)
        project = await services.projects.create(
            title="Recovery test",
            goal="Build a small FastAPI todo REST API with create and list endpoints, input validation and pytest coverage. Deliver a README and passing tests.",
            team_id=team["team_id"],
        )
        # Simulate a crash after the first phase was persisted as running.
        async with services.db.session() as s:
            from sqlalchemy import select

            row = (
                await s.execute(select(Project).where(Project.id == project["id"]))
            ).scalar_one()
            row.status = ProjectStatus.running
            row.phase = "REQUIREMENTS_ANALYSIS"
        result = await services.engine.recover()
        assert project["id"] in result["resumed_projects"]
        deadline = time.monotonic() + 90
        status = None
        while time.monotonic() < deadline:
            p = await services.projects.get(project["id"])
            status = p["status"]
            if status in ("delivered", "failed", "paused", "cancelled"):
                break
            await services.scheduler.recover_expired()
            time.sleep(0.5)
        assert status == "delivered"
        final = await services.projects.get(project["id"])
        assert final["simulated_calls"] == final["total_calls"]
    finally:
        await services.aclose()
