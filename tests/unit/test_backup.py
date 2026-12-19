"""Backup/restore: consistent snapshot, checksum, safe restore targets."""

from __future__ import annotations

import sqlite3

import pytest

from apps.api.services import build_services
from core.config import Settings
from core.models import Project, ProjectStatus
from tests.helpers import seed_project

GOAL = "Build a tiny todo API with tests and a README; keep the scope small."


@pytest.mark.asyncio
async def test_backup_restore_roundtrip(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        await seed_project(services, goal=GOAL)
        backup = await services.backups.create()
        assert backup["bytes"] > 0 and backup["database"] == "sqlite"
        assert backup["db_sha256"] and backup["files"] >= 3  # db + keys + manifest

        listed = services.backups.list()
        assert listed and listed[0]["name"] == backup["name"]

        target = tmp_path / "restored"
        restored = await services.backups.restore(backup["name"], str(target))
        assert restored["db_checksum_ok"] is True
        assert restored["files"] >= 3

        # the restored snapshot is a real, readable SQLite database with the row
        conn = sqlite3.connect(str(target / "database" / "aitos.db"))
        try:
            rows = conn.execute("SELECT title, status FROM projects").fetchall()
        finally:
            conn.close()
        assert any(r[0] == "Seeded test project" for r in rows)

        # restore never targets the live data dir or a non-empty directory
        with pytest.raises(ValueError):
            await services.backups.restore(backup["name"], str(services.settings.data_dir))
        (tmp_path / "dirty").mkdir()
        (tmp_path / "dirty" / "x.txt").write_text("x")
        with pytest.raises(ValueError):
            await services.backups.restore(backup["name"], str(tmp_path / "dirty"))
        with pytest.raises(FileNotFoundError):
            await services.backups.restore("aitos-backup-nope.zip", str(tmp_path / "fresh"))
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_backup_refused_while_project_runs(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        from sqlalchemy import select

        async with services.db.session() as s:
            row = (await s.execute(select(Project).where(Project.id == seeded["project"]["id"]))).scalar_one()
            row.status = ProjectStatus.running
        with pytest.raises(RuntimeError, match="running"):
            await services.backups.create()
        assert services.backups.list() == []
    finally:
        await services.aclose()
