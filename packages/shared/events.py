"""Event bus: in-process pub/sub for live activity streaming (SSE) and internal hooks.

Events are transient (in-memory). Durable facts are stored in the database
(messages, tasks, audit log); this bus only carries live notifications.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator


@dataclass
class Event:
    type: str
    data: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)


class EventBus:
    """Minimal async broadcast bus. Each subscriber gets its own queue."""

    def __init__(self, maxsize: int = 500) -> None:
        self._subs: set[asyncio.Queue[Event]] = set()
        self._maxsize = maxsize
        self._history: list[Event] = []

    async def publish(self, type_: str, **data: Any) -> None:
        ev = Event(type=type_, data=data)
        self._history.append(ev)
        if len(self._history) > 1000:
            self._history = self._history[-500:]
        for q in list(self._subs):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                # slow consumer: drop oldest, keep latest
                try:
                    q.get_nowait()
                    q.put_nowait(ev)
                except Exception:
                    pass

    def publish_nowait(self, type_: str, **data: Any) -> None:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.publish(type_, **data))
        except RuntimeError:
            pass

    async def subscribe(self) -> AsyncIterator[Event]:
        q: asyncio.Queue[Event] = asyncio.Queue(maxsize=self._maxsize)
        self._subs.add(q)
        try:
            while True:
                ev = await q.get()
                yield ev
        finally:
            self._subs.discard(q)

    def recent(self, limit: int = 100) -> list[Event]:
        return self._history[-limit:]


# channel names for common event types
EVT_PROJECT_CREATED = "project.created"
EVT_RUN_STARTED = "run.started"
EVT_RUN_FINISHED = "run.finished"
EVT_PHASE_CHANGED = "project.phase_changed"
EVT_TASK_CHANGED = "task.changed"
EVT_MESSAGE = "agent.message"
EVT_PROVIDER_HEALTH = "provider.health"
EVT_PROVIDER_CALL = "provider.call"
EVT_APPROVAL_REQUESTED = "approval.requested"
EVT_APPROVAL_DECIDED = "approval.decided"
EVT_SANDBOX_RUN = "sandbox.run"
EVT_FILE_CHANGED = "file.changed"
EVT_EMERGENCY_STOP = "system.emergency_stop"
EVT_AUDIT = "audit.entry"
