"""Provider accounts, browser sessions/remote control, health, manual answers."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from types import SimpleNamespace

from fastapi import APIRouter, Body, HTTPException, Query, Request, Response
from sqlalchemy import func, select

from apps.api.deps import get_services
from core.models import Agent, HealthState, ManualRequest, ProviderAccount, ProviderCall, ProviderKind
from core.security import redact_secrets
from packages.contracts.schemas import ProviderRequest
from packages.shared.utils import new_id, utcnow
from providers.profiles import BROWSER_PROFILES
from providers.registry import API_SERVICE_LABELS, build_provider, provider_catalog

router = APIRouter()

SECRETISH = ("key", "token", "secret", "password", "credential", "cookie")


def _sanitize_config(config: dict) -> dict:
    out = {}
    for k, v in dict(config or {}).items():
        if any(s in k.lower() for s in SECRETISH):
            continue
        out[k] = v
    return out


def provider_dict(account: ProviderAccount, services, detail: bool = False) -> dict:
    kind = account.kind.value if hasattr(account.kind, "value") else str(account.kind)
    state_path = services.settings.sessions_dir / f"{account.id}.state.enc"
    profile_dir = services.settings.profiles_dir / account.id
    agents = 0
    out = {
        "id": account.id,
        "service": account.service,
        "label": account.label,
        "kind": kind,
        "config": _sanitize_config(account.config or {}),
        "model": (account.config or {}).get("model", ""),
        "has_secret": bool(account.secret_enc),
        "health": account.health.value if hasattr(account.health, "value") else str(account.health),
        "health_detail": account.health_detail,
        "last_health_at": account.last_health_at.isoformat() if account.last_health_at else None,
        "last_used_at": account.last_used_at.isoformat() if account.last_used_at else None,
        "calls_count": account.calls_count,
        "enabled": account.enabled,
        "simulated": kind == "scripted",
        "manual": kind == "manual",
        "session": {
            "encrypted_state": state_path.exists(),
            "state_bytes": state_path.stat().st_size if state_path.exists() else 0,
            "profile_dir": profile_dir.exists(),
        },
        "created_at": account.created_at.isoformat() if account.created_at else None,
    }
    return out


@router.get("/providers")
async def list_providers(request: Request, kind: str | None = None):
    services = get_services(request)
    async with services.db.session() as s:
        q = select(ProviderAccount).order_by(ProviderAccount.created_at.asc())
        rows = (await s.execute(q)).scalars().all()
    out = [provider_dict(a, services) for a in rows]
    if kind:
        out = [p for p in out if p["kind"] == kind]
    return out


@router.get("/providers/catalog")
async def catalog():
    return provider_catalog()


@router.post("/providers")
async def create_provider(request: Request, body: dict = Body(...)):
    services = get_services(request)
    service = str(body.get("service") or "").strip()
    kind = str(body.get("kind") or "").strip()
    config = dict(body.get("config") or {})
    api_key = body.get("api_key") or config.pop("api_key", None)
    if not service:
        raise HTTPException(400, "service is required")
    if not kind:
        if service in BROWSER_PROFILES:
            kind = "browser"
        elif service in API_SERVICE_LABELS:
            kind = "api"
        elif service in ("ollama", "manual", "scripted"):
            kind = service
        else:
            raise HTTPException(400, f"unknown service '{service}'; choose a catalog entry")
    if kind not in ("browser", "api", "ollama", "manual", "scripted"):
        raise HTTPException(400, f"unsupported kind '{kind}'")
    if kind == "browser" and service not in BROWSER_PROFILES and not (config.get("base_url") and config.get("selectors")):
        raise HTTPException(400, "custom browser services need base_url and selectors")
    if kind == "api" and service not in API_SERVICE_LABELS and not config.get("base_url"):
        raise HTTPException(400, "custom API services need base_url")
    if kind == "scripted" and not config.get("scenario"):
        config["scenario"] = "echo"
    secret_enc = services.crypto.encrypt(str(api_key)) if api_key else None
    async with services.db.session() as s:
        account = ProviderAccount(
            id=new_id("prov"),
            service=service,
            label=str(body.get("label") or service)[:120],
            kind=ProviderKind(kind),
            config=config,
            secret_enc=secret_enc,
            enabled=bool(body.get("enabled", True)),
        )
        s.add(account)
        result = provider_dict(account, services)
    await services.permissions._audit("user", "user", "provider.create", account.id, "ok", {"service": service, "kind": kind})
    return result


@router.get("/providers/{account_id}")
async def get_provider(account_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        return provider_dict(row, services, detail=True)


@router.patch("/providers/{account_id}")
async def update_provider(account_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    async with services.db.session() as s:
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        if "label" in body:
            row.label = str(body["label"])[:120]
        if "enabled" in body:
            row.enabled = bool(body["enabled"])
        if "config" in body and isinstance(body["config"], dict):
            cfg = dict(row.config or {})
            cfg.update(body["config"])
            row.config = _sanitize_config(cfg)
        api_key = body.get("api_key")
        if api_key:
            row.secret_enc = services.crypto.encrypt(str(api_key))
            row.health = HealthState.unknown
        result = provider_dict(row, services)
    await services.permissions._audit("user", "user", "provider.update", account_id, "ok", {})
    return result


@router.delete("/providers/{account_id}")
async def delete_provider(account_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        agents = (
            await s.execute(select(func.count(Agent.id)).where(Agent.account_id == account_id))
        ).scalar_one()
        if agents:
            raise HTTPException(409, f"{agents} agents still use this account; reassign them first")
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        service = row.service
        await s.delete(row)
    try:
        await services.browser.close_account(account_id)
    except Exception:
        pass
    profile = services.settings.profiles_dir / account_id
    state = services.settings.sessions_dir / f"{account_id}.state.enc"
    await asyncio.to_thread(shutil.rmtree, profile, ignore_errors=True)
    await asyncio.to_thread(Path(state).unlink, missing_ok=True)
    await services.permissions._audit("user", "user", "provider.delete", account_id, "ok", {"service": service})
    return {"deleted": account_id, "service": service, "profile_removed": True}


@router.post("/providers/{account_id}/health")
async def provider_health(account_id: str, request: Request):
    services = get_services(request)
    report = await services.router.health_check(account_id)
    return {"id": account_id, "state": report.state, "detail": report.detail}


@router.post("/providers/{account_id}/login")
async def provider_login(account_id: str, request: Request, body: dict = Body(default=None)):
    services = get_services(request)
    async with services.db.session() as s:
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        if row.kind.value != "browser":
            raise HTTPException(400, "login flow is only for browser accounts")
        service = row.service
        config = dict(row.config or {})
    headless = (body or {}).get("headless")
    from providers.profiles import get_profile

    profile = get_profile(service, config)
    await services.browser.login_start_background(account_id, service, headless=headless, profile=profile)
    await services.permissions._audit("user", "user", "provider.login_start", account_id, "ok", {"service": service})
    return {"id": account_id, "status": "login_started", "detail": "Use the integrated browser to finish login, then run health."}


@router.post("/providers/{account_id}/login/stop")
async def provider_login_stop(account_id: str, request: Request):
    services = get_services(request)
    await services.browser.close_account(account_id)
    return {"id": account_id, "status": "browser_closed"}


@router.post("/providers/{account_id}/test")
async def provider_test(account_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "prompt is required")
    async with services.db.session() as s:
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        if row.kind.value == "manual":
            raise HTTPException(400, "manual accounts are answered from the pending-requests queue")
        if row.kind.value == "scripted":
            simulated = True
        else:
            simulated = False
        service = row.service
    fake_agent = SimpleNamespace(id="user_test", account_id=account_id, name="user test", role="project_manager", model="")
    fake_project = SimpleNamespace(
        id="",
        created_at=utcnow(),
        usage={},
        budget={},
    )
    result = await services.router.call(
        agent=fake_agent,
        project=fake_project,
        prompt=prompt,
        phase="USER_TEST",
        request_id=new_id("req"),
    )
    return {
        "status": result.status.value,
        "text": result.text[:8000],
        "error": result.error,
        "duration_ms": result.duration_ms,
        "simulated": result.simulated or simulated,
    }


@router.get("/providers/{account_id}/sessions")
async def provider_sessions(account_id: str, request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        return {
            "id": row.id,
            "service": row.service,
            **provider_dict(row, services)["session"],
            "note": "Session exports are encrypted with the master key; raw cookies are never exposed.",
        }


@router.get("/providers/manual/pending")
async def manual_pending(request: Request):
    services = get_services(request)
    async with services.db.session() as s:
        rows = (
            await s.execute(
                select(ManualRequest).where(ManualRequest.status == "pending").order_by(ManualRequest.created_at.asc())
            )
        ).scalars().all()
        return [
            {
                "id": r.id,
                "account_id": r.account_id,
                "project_id": r.project_id,
                "task_id": r.task_id,
                "prompt": r.prompt,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


@router.post("/providers/manual/{request_id}/answer")
async def manual_answer(request_id: str, request: Request, body: dict = Body(...)):
    services = get_services(request)
    answer = str(body.get("response") or body.get("answer") or "").strip()
    if not answer:
        raise HTTPException(400, "response is required")
    async with services.db.session() as s:
        row = (await s.execute(select(ManualRequest).where(ManualRequest.id == request_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "manual request not found")
        if row.status != "pending":
            raise HTTPException(409, f"request is {row.status}")
    from providers.manual import ManualProvider, _mark

    delivered = ManualProvider.submit(request_id, answer, services.db)
    if not delivered:
        raise HTTPException(409, "request is not waiting in this process (it may belong to a previous run)")
    await _mark(services.db, request_id, "answered", answer)
    await services.permissions._audit("user", "user", "manual.answer", request_id, "ok", {})
    return {"id": request_id, "status": "answered"}


# ------------------------------------------------------------- remote browser
async def _browser(request: Request, account_id: str):
    services = get_services(request)
    async with services.db.session() as s:
        row = (await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))).scalar_one_or_none()
        if not row:
            raise HTTPException(404, "provider account not found")
        if row.kind.value != "browser":
            raise HTTPException(400, "remote browser is only for browser accounts")
        service = row.service
        config = dict(row.config or {})
    from providers.profiles import get_profile

    profile = get_profile(service, config)
    handle = await services.browser.open(account_id, service, headless=True, profile=profile)
    if handle.page.url in ("about:blank", "") and profile.base_url:
        try:
            await handle.page.goto(profile.base_url, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass
    return services, service


@router.get("/browser/{account_id}/screenshot")
async def browser_screenshot(account_id: str, request: Request):
    services, _ = await _browser(request, account_id)
    try:
        png = await services.browser.screenshot(account_id)
    except Exception as exc:
        raise HTTPException(409, str(exc)) from exc
    return Response(content=png, media_type="image/png")


@router.get("/browser/{account_id}/info")
async def browser_info(account_id: str, request: Request):
    services, _ = await _browser(request, account_id)
    try:
        return await services.browser.page_info(account_id)
    except Exception as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/browser/{account_id}/navigate")
async def browser_navigate(account_id: str, request: Request, body: dict = Body(...)):
    services, _ = await _browser(request, account_id)
    try:
        return await services.browser.remote_navigate(account_id, str(body.get("url") or ""))
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/browser/{account_id}/click")
async def browser_click(account_id: str, request: Request, body: dict = Body(...)):
    services, _ = await _browser(request, account_id)
    try:
        await services.browser.remote_click(account_id, float(body.get("x", 0)), float(body.get("y", 0)))
        return await services.browser.page_info(account_id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/browser/{account_id}/type")
async def browser_type(account_id: str, request: Request, body: dict = Body(...)):
    services, _ = await _browser(request, account_id)
    try:
        await services.browser.remote_type(
            account_id, str(body.get("text") or ""), submit=bool(body.get("submit"))
        )
        return await services.browser.page_info(account_id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/browser/{account_id}/key")
async def browser_key(account_id: str, request: Request, body: dict = Body(...)):
    services, _ = await _browser(request, account_id)
    try:
        await services.browser.remote_key(account_id, str(body.get("key") or ""))
        return await services.browser.page_info(account_id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/browser/{account_id}/scroll")
async def browser_scroll(account_id: str, request: Request, body: dict = Body(...)):
    services, _ = await _browser(request, account_id)
    try:
        await services.browser.remote_scroll(account_id, int(body.get("dy", 0)), int(body.get("dx", 0)))
        return await services.browser.page_info(account_id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


# ------------------------------------------------------------- telemetry
def call_dict(c: ProviderCall) -> dict:
    return {
        "id": c.id,
        "project_id": c.project_id,
        "run_id": c.run_id,
        "task_id": c.task_id,
        "account_id": c.account_id,
        "agent_id": c.agent_id,
        "request_id": c.request_id,
        "provider": c.provider,
        "model": c.model,
        "status": c.status,
        "prompt_chars": c.prompt_chars,
        "response_chars": c.response_chars,
        "duration_ms": c.duration_ms,
        "conversation_id": c.conversation_id,
        "error": redact_secrets(c.error or ""),
        "simulated": c.simulated,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("/calls")
async def calls(request: Request, limit: int = 200):
    services = get_services(request)
    async with services.db.session() as s:
        rows = (
            await s.execute(select(ProviderCall).order_by(ProviderCall.created_at.desc()).limit(min(1000, limit)))
        ).scalars().all()
        return [call_dict(c) for c in rows]
