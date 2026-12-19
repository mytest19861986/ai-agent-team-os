"""Shared test helpers: seed a simulated account, a default team and a project."""

from __future__ import annotations

from core.models import ProviderAccount, ProviderKind


async def seed_project(services, *, goal: str, account_id: str = "prov_test_scripted") -> dict:
    """Insert a scripted (SIMULATED) account, build the default team, create a draft project."""
    async with services.db.session() as s:
        existing = (
            await s.execute(ProviderAccount.__table__.select().where(ProviderAccount.id == account_id))
        ).scalar_one_or_none()
        if not existing:
            s.add(
                ProviderAccount(
                    id=account_id,
                    service="scripted",
                    label="Simulated test model",
                    kind=ProviderKind.scripted,
                    config={"scenario": "echo"},
                    enabled=True,
                )
            )
    team = await services.agents.default_team(account_id=account_id)
    project = await services.projects.create(
        title="Seeded test project",
        goal=goal,
        team_id=team["team_id"],
    )
    return {"account_id": account_id, "team": team, "project": project}
