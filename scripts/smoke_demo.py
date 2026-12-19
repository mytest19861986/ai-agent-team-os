"""End-to-end smoke test of the real workflow using the SIMULATED provider.

Runs the actual 17-phase state machine, writes real files, executes compile and
pytest in the sandbox, detects the intentionally-buggy 200 response, applies the
scripted fix, retests, documents and delivers. It reports SIMULATED model calls
explicitly; it never claims a live AI provider was used.
"""

from __future__ import annotations

import asyncio
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from apps.api.services import build_services
from core.config import Settings
from core.models import Project, ProjectRun, ProviderCall, Task, TaskStatus
from core.projects import serialize_project
from packages.shared.utils import new_id, utcnow
from sqlalchemy import func, select


async def main() -> None:
    data_dir = ROOT / "var" / "smoke"
    if data_dir.exists():
        shutil.rmtree(data_dir)
    settings = Settings(
        data_dir=data_dir,
        browser_headless=True,
        sandbox_mode="local",
        auto_resume=True,
    )
    services = await build_services(settings)
    try:
        from core.models import HealthState, ProviderAccount, ProviderKind

        async with services.db.session() as s:
            account = ProviderAccount(
                id=new_id("prov"),
                service="scripted",
                label="Simulated demo (no model)",
                kind=ProviderKind.scripted,
                config={"scenario": "todo_demo"},
                health=HealthState.ok,
                health_detail="SIMULATED provider; tests/demo only",
                enabled=True,
            )
            s.add(account)
        team = await services.agents.default_team(account_id=account.id)
        project = await services.projects.create(
            title="Todo API (offline demo)",
            goal=(
                "Build a small FastAPI todo REST API with create and list endpoints, "
                "input validation and pytest coverage. Deliver a README and passing tests."
            ),
            team_id=team["team_id"],
        )
        started = time.monotonic()
        run = await services.engine.start(project["id"])
        print("started run", run)
        deadline = time.monotonic() + 180
        status = None
        while time.monotonic() < deadline:
            await asyncio.sleep(0.5)
            async with services.db.session() as s:
                row = (
                    await s.execute(select(Project).where(Project.id == project["id"]))
                ).scalar_one_or_none()
                status = row.status.value if hasattr(row.status, "value") else str(row.status)
            if status in ("delivered", "failed", "paused", "cancelled"):
                break
        print("final status:", status, "elapsed", round(time.monotonic() - started, 1), "s")
        async with services.db.session() as s:
            row = (
                await s.execute(select(Project).where(Project.id == project["id"]))
            ).scalar_one_or_none()
            tasks = (
                await s.execute(select(Task).where(Task.project_id == project["id"]))
            ).scalars().all()
            calls = (
                await s.execute(
                    select(ProviderCall).where(ProviderCall.project_id == project["id"])
                )
            ).scalars().all()
            runs = (
                await s.execute(select(ProjectRun).where(ProjectRun.project_id == project["id"]))
            ).scalars().all()
        workspace = services.coding.workspace(row)
        print("phase:", row.phase)
        print("progress:", serialize_project(row)["progress"])
        print("tasks:", [(t.title, t.status.value, t.attempt) for t in tasks])
        print("calls:", len(calls), "simulated:", sum(1 for c in calls if c.simulated))
        print("tests history:", (row.requirements.get("workflow") or {}).get("test_history"))
        print("files:", sorted(p.name for p in workspace.iterdir()))
        print("delivery report exists:", (workspace / "DELIVERY_REPORT.md").exists())
        print("README exists:", (workspace / "README.md").exists())
        print("app main status 201:", "status_code=201" in (workspace / "app" / "main.py").read_text())
        print("run rows:", [(r.status.value if hasattr(r.status, "value") else str(r.status), r.note) for r in runs])
        report = workspace / "DELIVERY_REPORT.md"
        if report.exists():
            print("--- delivery report head ---")
            print("\n".join(report.read_text().splitlines()[:25]))
        if status != "delivered":
            raise SystemExit(2)
    finally:
        await services.aclose()


if __name__ == "__main__":
    asyncio.run(main())
