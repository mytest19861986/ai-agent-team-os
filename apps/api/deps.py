"""Shared FastAPI dependencies."""

from __future__ import annotations

from fastapi import Request

from apps.api.services import Services


def get_services(request: Request) -> Services:
    services = getattr(request.app.state, "services", None)
    if services is None:
        raise RuntimeError("services not initialized")
    return services


__all__ = ["get_services"]
