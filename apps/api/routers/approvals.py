"""Approvals: list, decide, create (for tests/manual workflows)."""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request

from apps.api.deps import get_services

router = APIRouter()


@router.get("/approvals")
async def list_approvals(request: Request, status: str | None = None):
    services = get_services(request)
    return await services.permissions.list_approvals(status)


@router.post("/approvals")
async def create_approval(request: Request, body: dict = Body(...)):
    services = get_services(request)
    action = str(body.get("action") or "")
    if not action:
        raise HTTPException(400, "action is required")
    row = await services.permissions.request_approval(
        action=action,
        payload=body.get("payload") or {},
        reason=str(body.get("reason") or ""),
        requested_by=str(body.get("requested_by") or "user"),
        project_id=body.get("project_id"),
        run_id=body.get("run_id"),
    )
    return {"id": row.id, "status": "pending", "action": action}


@router.post("/approvals/{approval_id}/decide")
async def decide(approval_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    approve = bool(body.get("approve"))
    try:
        return await services.permissions.decide(approval_id, approve, str(body.get("decided_by") or "user"))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
