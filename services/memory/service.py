"""Persistent memory: facts, decisions, lessons and per-agent notes.

The MVP uses a dependency-free lexical store (token overlap + importance +
recency) so it works offline on SQLite. Hindsight/OpenViking are optional
integrations behind the same interface; neither is required to run the loop.
"""

from __future__ import annotations

import logging
import math
import re
from typing import Any

from packages.shared.utils import ensure_utc, utcnow

log = logging.getLogger(__name__)

WORD_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)
STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "is", "are", "was",
    "it", "that", "this", "with", "on", "as", "at", "by", "from", "be", "we",
    "and", "or", "not", "but", "if", "then", "than", "so", "such", "can",
    "will", "should", "would", "may", "might", "must", "do", "does", "did",
    "است", "و", "در", "به", "از", "که", "این", "آن", "برای", "با", "یا",
    "شد", "بود", "نیز", "تا", "هر", "یک", "دو", "های", "ها", "می",
}


def tokenize(text: str) -> set[str]:
    return {w.lower() for w in WORD_RE.findall(text or "") if w.lower() not in STOPWORDS and len(w) > 1}


class MemoryService:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings

    async def add(
        self,
        project_id: str | None,
        content: str,
        *,
        agent_id: str | None = None,
        kind: str = "note",
        importance: int = 2,
        tags: list[str] | None = None,
    ) -> dict:
        from core.models import MemoryEntry

        async with self.db.session() as s:
            row = MemoryEntry(
                project_id=project_id,
                agent_id=agent_id,
                kind=kind if kind in {"fact", "decision", "lesson", "note"} else "note",
                content=(content or "")[:4000],
                importance=max(1, min(5, int(importance))),
                tags=tags or [],
            )
            s.add(row)
        result = serialize_memory(row)
        if self.bus:
            await self.bus.publish("memory.added", entry={**result, "content": result["content"][:300]})
        return result

    async def remember_decision(self, project_id: str, content: str, tags: list[str] | None = None) -> dict:
        return await self.add(project_id, content, kind="decision", importance=4, tags=tags or ["decision"])

    async def search(
        self,
        project_id: str | None,
        query: str,
        *,
        agent_id: str | None = None,
        limit: int = 8,
    ) -> list[dict]:
        from sqlalchemy import select

        from core.models import MemoryEntry

        q_tokens = tokenize(query)
        async with self.db.session() as s:
            q = select(MemoryEntry).where(MemoryEntry.project_id == project_id) if project_id else select(MemoryEntry)
            rows = (await s.execute(q.order_by(MemoryEntry.created_at.desc()).limit(400))).scalars().all()
        if agent_id:
            rows = [r for r in rows if r.agent_id in (None, agent_id)]
        scored = []
        now = utcnow()
        for r in rows:
            text_tokens = tokenize(r.content)
            overlap = len(q_tokens & text_tokens) if q_tokens else 0
            denom = math.sqrt(max(1, len(q_tokens)) * max(1, len(text_tokens)))
            sim = overlap / denom
            created = ensure_utc(r.created_at) or now
            age_days = max(0.0, (now - created).total_seconds() / 86400)
            recency = 1 / (1 + age_days / 30)
            score = sim * 3 + (r.importance or 1) * 0.25 + recency * 0.4
            scored.append((score, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [serialize_memory(r) for _, r in scored[:limit]]

    async def context(self, project_id: str | None, query: str, limit: int = 6) -> str:
        rows = await self.search(project_id, query, limit=limit)
        if not rows:
            return ""
        return "\n".join(f"- [{r['kind']}] {r['content'][:500]}" for r in rows)

    async def list_entries(self, project_id: str | None = None, limit: int = 100) -> list[dict]:
        from sqlalchemy import select

        from core.models import MemoryEntry

        async with self.db.session() as s:
            q = select(MemoryEntry).order_by(MemoryEntry.created_at.desc())
            if project_id:
                q = q.where(MemoryEntry.project_id == project_id)
            rows = (await s.execute(q.limit(limit))).scalars().all()
            return [serialize_memory(r) for r in rows]

    async def delete(self, memory_id: str) -> bool:
        from sqlalchemy import delete

        from core.models import MemoryEntry

        async with self.db.session() as s:
            result = await s.execute(delete(MemoryEntry).where(MemoryEntry.id == memory_id))
            return bool(result.rowcount)

    async def clear_project(self, project_id: str) -> int:
        from sqlalchemy import delete

        from core.models import MemoryEntry

        async with self.db.session() as s:
            result = await s.execute(delete(MemoryEntry).where(MemoryEntry.project_id == project_id))
            return int(result.rowcount or 0)


def serialize_memory(m) -> dict:
    return {
        "id": m.id,
        "project_id": m.project_id,
        "agent_id": m.agent_id,
        "kind": m.kind,
        "content": m.content,
        "importance": m.importance,
        "tags": m.tags or [],
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }
