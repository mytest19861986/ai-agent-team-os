"""Evaluation runner: real service/router/DB with the labeled simulated provider."""

from __future__ import annotations

import pytest

from apps.api.services import build_services
from core.config import Settings
from services.evaluation.service import SUITES, suites_view
from tests.helpers import seed_project

GOAL = "Build a tiny todo API with tests and a README; keep the scope small."


@pytest.mark.asyncio
async def test_suites_and_echo_run_is_labeled_simulated(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        view = suites_view()
        assert {s["key"] for s in view} == set(SUITES)
        assert all(isinstance(c["prompt"], str) for s in view for c in s["cases"])
        seeded = await seed_project(services, goal=GOAL)

        run = await services.evaluation.run(account_id=seeded["account_id"], suite="echo")
        assert run["total"] == 2 and run["passed"] == 2 and run["failed"] == 0
        assert run["simulated"] is True  # never presented as a live model
        assert all(r["simulated"] and r["passed"] for r in run["results"])
        assert run["service"] == "scripted"

        listed = await services.evaluation.list_runs()
        assert listed[0]["id"] == run["id"]
        fetched = await services.evaluation.get_run(run["id"])
        assert fetched["suite"] == "echo"

        # provider calls were really recorded under the run's trace key
        events = await services.traces.project_events(run["trace_key"])
        kinds = [e["kind"] for e in events]
        assert kinds.count("provider_call") == 2
        assert all(e["data"]["simulated"] for e in events if e["kind"] == "provider_call")

        with pytest.raises(ValueError):
            await services.evaluation.run(account_id=seeded["account_id"], suite="nope")
        with pytest.raises(ValueError):
            await services.evaluation.run(account_id="prov_missing", suite="smoke")
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_contract_suite_fails_honestly_on_echo(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        run = await services.evaluation.run(account_id=seeded["account_id"], suite="contract", max_cases=1)
        assert run["total"] == 1 and run["passed"] == 0 and run["failed"] == 1
        assert "requirements" in run["results"][0]["reason"] or "JSON" in run["results"][0]["reason"]
        assert run["simulated"] is True
    finally:
        await services.aclose()
