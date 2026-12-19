"""FastAPI application factory and shared dependencies."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from apps.api.deps import get_services
from apps.api.services import build_services
from core.config import get_settings
from core.security import constant_time_equals

log = logging.getLogger(__name__)


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        services = await build_services(settings)
        app.state.services = services
        log.info("AITOS API ready on %s:%s", settings.host, settings.port)
        try:
            result = await services.engine.recover()
            if result.get("resumed_projects"):
                log.info("resumed projects: %s", result["resumed_projects"])
        except Exception:
            log.exception("recovery failed")
        try:
            yield
        finally:
            await services.aclose()

    app = FastAPI(
        title="AI Agent Team OS",
        version="0.2.0",
        description="Self-hosted autonomous multi-AI-agent platform (evaluation, tracing, backup, channels, voice)",
        lifespan=lifespan,
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def token_guard(request: Request, call_next):
        if settings.api_token and request.url.path.startswith("/api/"):
            safe = request.method in ("GET", "HEAD", "OPTIONS")
            if not safe:
                token = request.headers.get("X-API-Token", "")
                if not token or not constant_time_equals(token, settings.api_token):
                    return JSONResponse({"detail": "invalid or missing X-API-Token"}, status_code=401)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def value_error(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(PermissionError)
    async def permission_error(request: Request, exc: PermissionError):
        return JSONResponse({"detail": str(exc)}, status_code=403)

    @app.exception_handler(FileNotFoundError)
    async def file_error(request: Request, exc: FileNotFoundError):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    from apps.api.routers import (
        agents,
        approvals,
        channels,
        evaluation,
        projects,
        providers,
        system,
        telemetry,
        voice,
    )

    app.include_router(system.router, prefix="/api", tags=["system"])
    app.include_router(providers.router, prefix="/api", tags=["providers"])
    app.include_router(agents.router, prefix="/api", tags=["agents"])
    app.include_router(projects.router, prefix="/api", tags=["projects"])
    app.include_router(approvals.router, prefix="/api", tags=["approvals"])
    app.include_router(evaluation.router, prefix="/api", tags=["evaluation"])
    app.include_router(telemetry.router, prefix="/api", tags=["telemetry"])
    app.include_router(channels.router, prefix="/api", tags=["channels"])
    app.include_router(voice.router, prefix="/api", tags=["voice"])

    web = Path(settings.web_dir)
    if web.exists():
        app.mount("/static", StaticFiles(directory=str(web)), name="static")

        @app.get("/", include_in_schema=False)
        async def index():
            return FileResponse(web / "index.html")

        @app.get("/favicon.ico", include_in_schema=False)
        async def favicon():
            target = web / "favicon.svg"
            if target.exists():
                return FileResponse(target)
            return JSONResponse({"detail": "no favicon"}, status_code=404)
    else:
        @app.get("/", include_in_schema=False)
        async def index():
            return JSONResponse(
                {
                    "name": "AI Agent Team OS",
                    "api": "/docs",
                    "ui": "missing: apps/web/static/index.html",
                }
            )

    @app.get("/api/health", tags=["system"])
    async def health(request: Request):
        services = get_services(request)
        from sqlalchemy import text

        db_ok = True
        try:
            async with services.db.session() as s:
                await s.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        stopped = await services.permissions.is_stopped()
        return {
            "status": "ok" if db_ok else "degraded",
            "database": db_ok,
            "version": app.version,
            "emergency_stop": stopped,
            "active_runs": len(services.engine._active),
            "data_dir": str(services.settings.data_dir),
            "sandbox_mode": services.settings.sandbox_mode,
        }

    return app
