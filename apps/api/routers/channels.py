"""Webhook channels: register outbound hooks and accept inbound goals."""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request

from apps.api.deps import get_services
from services.messaging.webhooks import DEFAULT_EVENTS

router = APIRouter()


@router.get("/channels/webhooks")
async def list_webhooks(request: Request):
    services = get_services(request)
    return {"webhooks": await services.webhooks.list(), "events": DEFAULT_EVENTS}


@router.post("/channels/webhooks")
async def register_webhook(request: Request, body: dict = Body(...)):
    services = get_services(request)
    try:
        hook = await services.webhooks.register(
            url=str(body.get("url") or ""),
            token=str(body.get("token") or ""),
            events=body.get("events") or None,
            label=str(body.get("label") or ""),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return hook


@router.delete("/channels/webhooks/{hook_id}")
async def delete_webhook(hook_id: str, request: Request):
    services = get_services(request)
    deleted = await services.webhooks.delete(hook_id)
    if not deleted:
        raise HTTPException(404, "webhook not found")
    return {"status": "deleted"}


@router.post("/channels/inbound/{token}")
async def inbound_goal(token: str, request: Request, body: dict = Body(...)):
    """Create a project from an external channel (AstrBot-style bridge).

    When `AITOS_API_TOKEN` is configured the request must also carry
    `X-API-Token`; the channel token in the URL is the second factor.
    """
    services = get_services(request)
    try:
        return await services.webhooks.accept_inbound(token, body)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
