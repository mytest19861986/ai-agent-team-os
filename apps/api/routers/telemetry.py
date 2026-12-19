"""Telemetry: JSONL trace export per project + optional push to a collector."""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import Response

from apps.api.deps import get_services

router = APIRouter()


@router.get("/projects/{project_id}/traces")
async def export_traces(project_id: str, request: Request, limit: int = 5000):
    services = get_services(request)
    try:
        export = await services.traces.export_jsonl(project_id, limit=limit)
    except Exception as exc:
        raise HTTPException(500, f"trace export failed: {exc}") from exc
    return Response(
        content=export,
        media_type="application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="traces-{project_id}.jsonl"'},
    )


@router.post("/projects/{project_id}/traces/push")
async def push_traces(project_id: str, request: Request, body: dict = Body(default=None)):
    """Push the JSONL export to `AITOS_TRACE_EXPORT_URL` (off unless configured)."""
    services = get_services(request)
    try:
        return await services.traces.push(
            project_id,
            url=(body or {}).get("url"),
            token=(body or {}).get("token"),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
