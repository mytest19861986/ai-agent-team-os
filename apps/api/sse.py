"""Server-Sent Events helpers for live activity."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from fastapi import Request
from fastapi.responses import StreamingResponse


def _match(ev_type: str, channels: list[str] | None) -> bool:
    if not channels:
        return True
    return any(ev_type == c or ev_type.startswith(c + ".") for c in channels)


def _project_of(data: dict) -> str | None:
    if not isinstance(data, dict):
        return None
    for key in ("project_id",):
        if data.get(key):
            return data[key]
    for key in ("task", "message"):
        nested = data.get(key)
        if isinstance(nested, dict) and nested.get("project_id"):
            return nested["project_id"]
    return None


def _run_of(data: dict) -> str | None:
    if not isinstance(data, dict):
        return None
    if data.get("run_id"):
        return data["run_id"]
    for key in ("task", "message"):
        nested = data.get(key)
        if isinstance(nested, dict) and nested.get("run_id"):
            return nested["run_id"]
    return None


async def _generator(
    request: Request,
    bus,
    *,
    project_id: str | None = None,
    run_id: str | None = None,
    channels: list[str] | None = None,
) -> AsyncIterator[str]:
    counter = 0
    iterator = bus.subscribe()
    while True:
        if await request.is_disconnected():
            break
        try:
            ev = await asyncio.wait_for(iterator.__anext__(), timeout=15)
        except asyncio.TimeoutError:
            yield ": ping\n\n"
            continue
        except StopAsyncIteration:
            break
        if not _match(ev.type, channels):
            continue
        if project_id and _project_of(ev.data) not in (None, project_id):
            continue
        if run_id and _run_of(ev.data) not in (None, run_id):
            continue
        counter += 1
        payload = json.dumps(
            {"type": ev.type, "data": ev.data, "ts": ev.ts, "id": counter},
            ensure_ascii=False,
            default=str,
        )
        yield f"id: {counter}\nevent: message\ndata: {payload}\n\n"


def sse(
    request: Request,
    bus,
    *,
    project_id: str | None = None,
    run_id: str | None = None,
    channels: list[str] | None = None,
) -> StreamingResponse:
    gen = _generator(request, bus, project_id=project_id, run_id=run_id, channels=channels)
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
