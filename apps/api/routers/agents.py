"""Agents, roles and team builder."""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request

from apps.api.deps import get_services
from core.roles import ROLES, default_team

router = APIRouter()


@router.get("/roles")
async def roles():
    return [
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


@router.get("/agents")
async def list_agents(request: Request, team_id: str | None = None):
    services = get_services(request)
    return await services.agents.list(team_id)


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str, request: Request):
    services = get_services(request)
    try:
        return await services.agents.get(agent_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/agents")
async def create_agent(request: Request, body: dict = Body(...)):
    services = get_services(request)
    try:
        return await services.agents.create(
            name=str(body.get("name") or ""),
            role=str(body.get("role") or ""),
            account_id=body.get("account_id"),
            model=str(body.get("model") or ""),
            system_prompt=str(body.get("system_prompt") or ""),
            tools_override=body.get("tools_override") or [],
            team_id=body.get("team_id"),
            max_parallel_tasks=int(body.get("max_parallel_tasks", 1)),
            description=str(body.get("description") or ""),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.patch("/agents/{agent_id}")
async def update_agent(agent_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    try:
        return await services.agents.update(agent_id, **body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: str, request: Request):
    services = get_services(request)
    try:
        return {"deleted": await services.agents.delete(agent_id)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/teams")
async def create_team(request: Request, body: dict = Body(...)):
    services = get_services(request)
    members = body.get("members") or []
    if not isinstance(members, list):
        raise HTTPException(400, "members must be a list")
    try:
        return await services.agents.create_team(
            team_id=body.get("team_id"),
            members=members,
            name_suffix=str(body.get("name_suffix") or ""),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/teams/default")
async def create_default_team(request: Request, body: dict = Body(...)):
    services = get_services(request)
    account_id = body.get("account_id")
    if not account_id:
        raise HTTPException(400, "account_id is required")
    try:
        return await services.agents.default_team(account_id=account_id, team_id=body.get("team_id"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/teams/{team_id}/agents")
async def team_agents(team_id: str, request: Request):
    services = get_services(request)
    return await services.agents.list(team_id)


@router.get("/defaults/team")
async def default_team_spec():
    return {"members": default_team(), "roles": list(ROLES.keys())}
