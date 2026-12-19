"""Evaluation suites/runs (Promptfoo-style) over real provider accounts."""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request

from apps.api.deps import get_services
from services.evaluation.service import suites_view

router = APIRouter()


@router.get("/evaluation/suites")
async def evaluation_suites():
    return {"suites": suites_view()}


@router.post("/evaluation/runs")
async def run_evaluation(request: Request, body: dict = Body(...)):
    services = get_services(request)
    account_id = str(body.get("account_id") or "").strip()
    suite = str(body.get("suite") or "").strip()
    if not account_id:
        raise HTTPException(400, "account_id is required")
    try:
        run = await services.evaluation.run(
            account_id=account_id,
            suite=suite,
            max_cases=body.get("max_cases"),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return run


@router.get("/evaluation/runs")
async def list_evaluation_runs(request: Request, limit: int = 50):
    services = get_services(request)
    return await services.evaluation.list_runs(limit=limit)


@router.get("/evaluation/runs/{run_id}")
async def get_evaluation_run(run_id: str, request: Request):
    services = get_services(request)
    run = await services.evaluation.get_run(run_id)
    if not run:
        raise HTTPException(404, "evaluation run not found")
    return run
