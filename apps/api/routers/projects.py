"""Projects, runs, tasks, messages, files, terminal, memory, documents, calls."""

from __future__ import annotations

import json

from fastapi import APIRouter, Body, HTTPException, Query, Request, UploadFile, File

from apps.api.deps import get_services
from apps.api.routers.providers import call_dict
from core.models import Agent, Artifact, MemoryEntry, Project, ProjectRun, ProviderCall, Task
from core.scheduler import serialize_task
from core.security import redact_secrets, safe_join
from packages.shared.utils import utcnow
from sqlalchemy import select

router = APIRouter()


@router.post("/projects")
async def create_project(request: Request, body: dict = Body(...)):
    services = get_services(request)
    try:
        return await services.projects.create(
            title=str(body.get("title") or ""),
            goal=str(body.get("goal") or ""),
            team_id=str(body.get("team_id") or ""),
            budget=body.get("budget") or {},
            acceptance_criteria=body.get("acceptance_criteria") or [],
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/projects")
async def list_projects(request: Request):
    services = get_services(request)
    return await services.projects.list()


@router.get("/projects/{project_id}")
async def get_project(project_id: str, request: Request):
    services = get_services(request)
    try:
        return await services.projects.get(project_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/projects/{project_id}/progress")
async def project_progress(project_id: str, request: Request):
    services = get_services(request)
    data = await services.projects.get(project_id)
    return {
        "project_id": project_id,
        "phase": data["phase"],
        "progress": data["progress"],
        "task_progress": data["task_progress"],
        "status": data["status"],
        "active": services.engine.is_active(project_id),
    }


@router.post("/projects/{project_id}/runs")
async def start_run(project_id: str, request: Request):
    services = get_services(request)
    try:
        return await services.engine.start(project_id)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/projects/{project_id}/pause")
async def pause_project(project_id: str, request: Request):
    services = get_services(request)
    return await services.engine.pause(project_id)


@router.post("/projects/{project_id}/resume")
async def resume_project(project_id: str, request: Request):
    services = get_services(request)
    try:
        return await services.engine.resume(project_id)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/projects/{project_id}/cancel")
async def cancel_project(project_id: str, request: Request):
    services = get_services(request)
    return await services.engine.cancel(project_id)


@router.get("/projects/{project_id}/runs")
async def project_runs(project_id: str, request: Request):
    services = get_services(request)
    return await services.projects.list_runs(project_id)


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request):
    services = get_services(request)
    try:
        return await services.projects.get_run(run_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/projects/{project_id}/tasks")
async def project_tasks(project_id: str, request: Request, status: str | None = None):
    services = get_services(request)
    return await services.scheduler.list_tasks(project_id, status)


@router.post("/tasks/{task_id}/priority")
async def task_priority(task_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    result = await services.scheduler.set_priority(task_id, int(body.get("priority", 0)))
    if result.get("status") == "missing":
        raise HTTPException(404, "task not found")
    return result


@router.post("/tasks/{task_id}/cancel")
async def task_cancel(task_id: str, request: Request):
    services = get_services(request)
    result = await services.scheduler.cancel(task_id)
    if result.get("status") == "missing":
        raise HTTPException(404, "task not found")
    return result


# --------------------------------------------------------------- messages
@router.get("/projects/{project_id}/messages")
async def project_messages(
    project_id: str,
    request: Request,
    channel: str | None = None,
    limit: int = 200,
):
    services = get_services(request)
    return await services.messages.history(project_id, channel=channel, limit=min(1000, limit))


@router.post("/projects/{project_id}/messages")
async def post_message(project_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    content = str(body.get("content") or "").strip()
    if not content:
        raise HTTPException(400, "content is required")
    if len(content) > 4000:
        raise HTTPException(400, "message too long (4000 chars)")
    try:
        msg = await services.messages.post(
            project_id,
            None,
            str(body.get("sender") or "user"),
            content,
            channel=str(body.get("channel") or "group"),
            recipient=str(body.get("recipient") or "group"),
            kind="text",
        )
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    await services.permissions._audit("user", "user", "message.post", project_id, "ok", {"channel": msg["channel"]})
    return msg


# ------------------------------------------------------------------ files
@router.get("/projects/{project_id}/files")
async def list_files(project_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    return services.coding.list_files(project, max_entries=1000)


@router.get("/projects/{project_id}/files/content")
async def file_content(project_id: str, request: Request, path: str = Query(...)):
    services = get_services(request)
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    try:
        content = services.coding.read_file(project, path)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"path": path, "content": content, "size": len(content)}


@router.put("/projects/{project_id}/files")
async def put_file(project_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    try:
        info = services.coding.write_file(project, str(body.get("path") or ""), str(body.get("content") or ""))
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    await services.permissions._audit("user", "user", "file.write", project_id, "ok", {"path": info["path"]})
    return info


@router.post("/projects/{project_id}/files")
async def post_file(project_id: str, request: Request, body: dict = Body(...)):
    return await put_file(project_id, request, body)


@router.delete("/projects/{project_id}/files")
async def delete_file(project_id: str, request: Request, path: str = Query(...)):
    services = get_services(request)
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    try:
        result = services.coding.delete_file(project, path)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    await services.permissions._audit("user", "user", "file.delete", project_id, "ok", {"path": path})
    return result


@router.get("/projects/{project_id}/workspace")
async def workspace(project_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    return {
        "files": services.coding.list_files(project, max_entries=1000),
        "git": services.coding.git_status(project),
        "workspace": str(services.coding.workspace(project)),
    }


# --------------------------------------------------------------- terminal
@router.post("/projects/{project_id}/terminal")
async def terminal(project_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    if await services.permissions.is_stopped():
        raise HTTPException(409, "emergency stop is active")
    command = str(body.get("command") or "").strip()
    if not command:
        raise HTTPException(400, "command is required")
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    services.coding.init_workspace(project)
    result = await services.sandbox.run(
        services.coding.workspace(project),
        command,
        timeout_s=min(300, int(body.get("timeout_s", 60))),
    )
    await services.permissions._audit(
        "user",
        "user",
        "terminal.run",
        project_id,
        "ok" if result.ok else "failed",
        {"command": redact_secrets(command)[:300], "exit_code": result.exit_code},
    )
    return {
        "command": redact_secrets(command),
        "exit_code": result.exit_code,
        "stdout": result.stdout[:20000],
        "stderr": result.stderr[:20000],
        "timed_out": result.timed_out,
        "blocked": result.blocked,
        "blocked_reason": result.blocked_reason,
        "duration_ms": result.duration_ms,
        "mode": result.mode,
        "network_isolated": result.network_isolated,
    }


# ---------------------------------------------------------------- memory
@router.get("/projects/{project_id}/memory")
async def list_memory(project_id: str, request: Request, q: str | None = None):
    services = get_services(request)
    if q:
        return await services.memory.search(project_id, q, limit=50)
    return await services.memory.list_entries(project_id, limit=200)


@router.post("/projects/{project_id}/memory")
async def add_memory(project_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    return await services.memory.add(
        project_id,
        str(body.get("content") or ""),
        kind=str(body.get("kind") or "note"),
        importance=int(body.get("importance", 2)),
        tags=body.get("tags") or [],
    )


@router.delete("/projects/{project_id}/memory/{memory_id}")
async def delete_memory(project_id: str, memory_id: str, request: Request):
    services = get_services(request)
    return {"deleted": await services.memory.delete(memory_id)}


# ------------------------------------------------------------- documents
@router.post("/projects/{project_id}/documents")
async def upload_document(project_id: str, request: Request, file: UploadFile = File(...)):
    services = get_services(request)
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty upload")
    try:
        result = await services.documents.ingest_upload(project_id, file.filename or "upload", data)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    await services.permissions._audit("user", "user", "document.ingest", project_id, "ok", result)
    return result


@router.get("/projects/{project_id}/documents")
async def list_documents(project_id: str, request: Request):
    services = get_services(request)
    return await services.documents.list_documents(project_id)


@router.get("/projects/{project_id}/documents/search")
async def search_documents(project_id: str, request: Request, q: str = Query(...)):
    services = get_services(request)
    return await services.documents.search(project_id, q, limit=10)


# ------------------------------------------------------- telemetry/validation
@router.get("/projects/{project_id}/calls")
async def project_calls(project_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        rows = (
            await s.execute(
                select(ProviderCall)
                .where(ProviderCall.project_id == project_id)
                .order_by(ProviderCall.created_at.asc())
            )
        ).scalars().all()
        return [call_dict(c) for c in rows]


@router.get("/projects/{project_id}/validation")
async def validation(project_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
        if not project:
            raise HTTPException(404, "project not found")
    req = dict(project.requirements or {})
    workflow = dict(req.get("workflow") or {})
    return {
        "project_id": project_id,
        "status": project.status.value if hasattr(project.status, "value") else str(project.status),
        "validation": workflow.get("validation") or {},
        "test_history": workflow.get("test_history") or [],
        "review_findings": workflow.get("review_findings") or [],
        "security_findings": workflow.get("security_findings") or [],
        "static_scan": workflow.get("static_scan") or {},
        "root_causes": workflow.get("root_causes") or [],
        "fix_attempts": workflow.get("fix_attempts") or {},
        "last_test": workflow.get("last_test_output") or {},
        "simulated_calls": int((project.usage or {}).get("simulated_calls", 0)),
        "total_calls": int((project.usage or {}).get("provider_calls", 0)),
    }
