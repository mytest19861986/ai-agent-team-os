"""Async database engine + session management (SQLite by default, PostgreSQL optional)."""

from __future__ import annotations

import contextlib
import logging
from typing import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from core.config import Settings

log = logging.getLogger(__name__)


class Database:
    """Owns the async engine and session factory. One instance per process."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.is_sqlite = settings.resolved_db_url.startswith("sqlite")
        kwargs: dict = {"echo": False, "pool_pre_ping": True}
        if self.is_sqlite:
            kwargs["connect_args"] = {"timeout": 30}
        self.engine: AsyncEngine = create_async_engine(settings.resolved_db_url, **kwargs)
        self.session_factory = async_sessionmaker(
            self.engine, expire_on_commit=False, class_=AsyncSession
        )

    async def init(self) -> None:
        from core import models  # noqa: F401 - ensure models are registered

        if self.is_sqlite:
            # WAL + a busy timeout make small bursts of concurrent writes safe.
            async with self.engine.begin() as conn:
                await conn.execute(text("PRAGMA journal_mode=WAL"))
                await conn.execute(text("PRAGMA synchronous=NORMAL"))
                await conn.execute(text("PRAGMA foreign_keys=ON"))
                await conn.execute(text("PRAGMA busy_timeout=30000"))
        async with self.engine.begin() as conn:
            await conn.run_sync(models.Base.metadata.create_all)
        log.info("database ready: %s", self.settings.resolved_db_url.split("@")[-1])

    @contextlib.asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def close(self) -> None:
        await self.engine.dispose()

    async def execute(self, sql: str, **params) -> None:
        """Small helper for operational queries (health, maintenance)."""
        async with self.session() as s:
            await s.execute(text(sql), params)
