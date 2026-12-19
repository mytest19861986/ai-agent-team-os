"""System: health, dashboard, settings, catalog, live events, audit, emergency stop."""

from __future__ import annotations

import json

from fastapi import APIRouter, Body, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from apps.api.deps import get_services
from apps.api.sse import sse
from core.roles import ROLES
from providers.registry import provider_catalog

router = APIRouter()

EDITABLE_SETTINGS = {
    "human_approval_required",
    "approval_policy",
    "auto_resume",
    "default_max_minutes",
    "max_fix_attempts",
    "max_provider_calls_per_project",
    "max_messages_per_project",
    "sandbox_mode",
    "sandbox_network",
    "browser_headless",
    "sandbox_timeout_s",
    "sandbox_memory_mb",
}


def _langgraph_available() -> bool:
    try:
        from core.orchestrator import langgraph_adapter

        return bool(langgraph_adapter.available())
    except Exception:
        return False


def _settings_view(services) -> dict:
    s = services.settings
    return {
        "data_dir": str(s.data_dir),
        "database": "postgresql" if not s.resolved_db_url.startswith("sqlite") else "sqlite",
        "host": s.host,
        "port": s.port,
        "api_token_configured": bool(s.api_token),
        "master_key_configured": bool(s.master_key),
        "browser_headless": s.browser_headless,
        "browser_min_interval_ms": s.browser_min_interval_ms,
        "max_fix_attempts": s.max_fix_attempts,
        "max_phase_attempts": s.max_phase_attempts,
        "discussion_rounds": s.discussion_rounds,
        "context_max_chars": s.context_max_chars,
        "max_provider_calls_per_project": s.max_provider_calls_per_project,
        "max_messages_per_project": s.max_messages_per_project,
        "default_max_minutes": s.default_max_minutes,
        "sandbox_mode": s.sandbox_mode,
        "sandbox_network": s.sandbox_network,
        "sandbox_timeout_s": s.sandbox_timeout_s,
        "sandbox_memory_mb": s.sandbox_memory_mb,
        "human_approval_required": s.human_approval_required,
        "approval_policy": s.approval_policy,
        "auto_resume": s.auto_resume,
        "optional_integrations": {
            "voice_stt_configured": bool(s.voice_stt_url),
            "voice_tts_configured": bool(s.voice_tts_url),
            "trace_export_configured": bool(s.trace_export_url),
            "langgraph_installed": _langgraph_available(),
        },
        "editable_keys": sorted(EDITABLE_SETTINGS),
        "restart_required_for": ["data_dir", "database", "master_key", "port"],
    }


@router.get("/dashboard")
async def dashboard(request: Request):
    services = get_services(request)
    return await services.projects.dashboard()


@router.get("/settings")
async def get_settings_view(request: Request):
    services = get_services(request)
    return _settings_view(services)


@router.patch("/settings")
async def patch_settings(request: Request, body: dict = Body(...)):
    services = get_services(request)
    from core.models import Setting

    updates = {k: v for k, v in (body or {}).items() if k in EDITABLE_SETTINGS}
    if not updates:
        raise HTTPException(400, "no editable settings provided")
    if "approval_policy" in updates and not isinstance(updates["approval_policy"], dict):
        raise HTTPException(400, "approval_policy must be an object")
    if "sandbox_mode" in updates and updates["sandbox_mode"] not in ("local", "docker"):
        raise HTTPException(400, "sandbox_mode must be local or docker")
    async with services.db.session() as s:
        row = (
            await s.execute(select(Setting).where(Setting.key == "ui_settings"))
        ).scalar_one_or_none()
        stored = dict(row.value or {}) if row else {}
        stored.update(updates)
        if row:
            row.value = stored
        else:
            s.add(Setting(key="ui_settings", value=stored))
    for k, v in updates.items():
        try:
            setattr(services.settings, k, v)
        except Exception:
            pass
    return _settings_view(services)


@router.get("/catalog")
async def catalog():
    roles = [
        {
            "key": r.key,
            "name": r.name,
            "name_fa": r.name_fa,
            "description": r.description,
            "default_service": r.default_service,
            "default_model": r.default_model,
            "tools": list(r.tools),
            "permissions": list(r.permissions),
            "max_parallel_tasks": r.max_parallel_tasks,
        }
        for r in ROLES.values()
    ]
    return {"roles": roles, "providers": provider_catalog()}


@router.get("/events")
async def events(
    request: Request,
    channels: str | None = None,
    project_id: str | None = None,
    run_id: str | None = None,
):
    services = get_services(request)
    ch = [c.strip() for c in (channels or "").split(",") if c.strip()] or None
    return sse(request, services.bus, project_id=project_id, run_id=run_id, channels=ch)


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
    services = get_services(request)
    return sse(request, services.bus, run_id=run_id)


@router.get("/events/history")
async def events_history(request: Request, limit: int = 200):
    services = get_services(request)
    rows = services.bus.recent(max(1, min(1000, limit)))
    return [
        {"type": e.type, "data": e.data, "ts": e.ts, "id": i}
        for i, e in enumerate(reversed(rows), 1)
    ]


@router.get("/audit")
async def audit(request: Request, limit: int = 200):
    services = get_services(request)
    return await services.permissions.list_audit(max(1, min(1000, limit)))


@router.post("/emergency-stop")
async def emergency_stop(request: Request, body: dict = Body(default=None)):
    services = get_services(request)
    reason = str((body or {}).get("reason") or "manual emergency stop")
    await services.permissions.emergency_stop("user", reason)
    return {"status": "emergency_stop_active", "reason": reason}


@router.post("/clear-emergency-stop")
async def clear_emergency_stop(request: Request):
    services = get_services(request)
    await services.permissions.clear_emergency_stop("user")
    return {"status": "emergency_stop_cleared"}


# ------------------------------------------------------------------ backup
@router.post("/backup")
async def create_backup(request: Request, body: dict = Body(default=None)):
    """Zip a consistent SQLite snapshot + keys + encrypted sessions (never live)."""
    services = get_services(request)
    include_ws = bool((body or {}).get("include_workspaces", False))
    try:
        return await services.backups.create(include_workspaces=include_ws)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/backups")
async def list_backups(request: Request):
    services = get_services(request)
    return {"backups": services.backups.list(), "dir": str(services.backups.backups_dir)}


@router.post("/restore")
async def restore_backup(request: Request, body: dict = Body(...)):
    """Extract a backup into a NEW empty directory; never over the live data dir."""
    services = get_services(request)
    name = str(body.get("backup") or "")
    target = str(body.get("target_dir") or "")
    if not name or not target:
        raise HTTPException(400, "backup and target_dir are required")
    try:
        return await services.backups.restore(name, target)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/sse-test")
async def sse_test(request: Request):
    """Small stream useful for checking proxies (not used by the UI)."""
    async def gen():
        for i in range(3):
            yield f"data: {json.dumps({'n': i})}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
