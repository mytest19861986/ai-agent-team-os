"""Optional LangGraph adapter: compiled graph over the same 17 phase handlers."""

from __future__ import annotations

import pytest

from apps.api.services import build_services
from core.config import Settings
from core.orchestrator import langgraph_adapter
from tests.helpers import seed_project

GOAL = "Build a tiny todo API with tests and a README; keep the scope small."

pytestmark = pytest.mark.skipif(
    not langgraph_adapter.available(), reason="langgraph extra is not installed"
)


@pytest.mark.asyncio
async def test_compiled_graph_traverses_all_phases_without_execution(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        graph = langgraph_adapter.compile_workflow(services.engine, project_id=seeded["project"]["id"])
        assert set(langgraph_adapter.nodes()) == {
            "USER_GOAL",
            "REQUIREMENTS_ANALYSIS",
            "PROJECT_PLANNING",
            "ARCHITECTURE_DESIGN",
            "TASK_DECOMPOSITION",
            "AGENT_ASSIGNMENT",
            "IMPLEMENTATION",
            "CODE_EXECUTION",
            "AUTOMATED_TESTING",
            "CODE_REVIEW",
            "SECURITY_REVIEW",
            "ERROR_DETECTION",
            "AUTOMATIC_FIX",
            "RETEST",
            "DOCUMENTATION",
            "FINAL_VALIDATION",
            "PROJECT_DELIVERY",
        }
        state = await graph.ainvoke({"phase": "", "steps": 0, "outcomes": [], "stopped": False})
        # the success path visits 14 of the 17 nodes: the three repair phases
        # (ERROR_DETECTION, AUTOMATIC_FIX, RETEST) are only entered on failure
        assert state["steps"] == 14
        assert len(state["outcomes"]) == 14
        assert all(o["skipped"] for o in state["outcomes"])
        assert not {"ERROR_DETECTION", "AUTOMATIC_FIX", "RETEST"} & {o["phase"] for o in state["outcomes"]}
        assert state["outcomes"][-1]["phase"] == "PROJECT_DELIVERY"
        # no side effects: project untouched
        detail = await services.projects.get(seeded["project"]["id"])
        assert detail["phase"] == "USER_GOAL" and detail["status"] == "draft"
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_compiled_graph_executes_exactly_one_real_phase(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        graph = langgraph_adapter.compile_workflow(
            services.engine, project_id=seeded["project"]["id"], execute=True, max_steps=1
        )
        state = await graph.ainvoke({"phase": "", "steps": 0, "outcomes": [], "stopped": False})
        first, second = state["outcomes"][0], state["outcomes"][1]
        assert first["phase"] == "USER_GOAL" and first["success"] is True and first["skipped"] is False
        assert second["skipped"] is True and state["stopped"] is True
        detail = await services.projects.get(seeded["project"]["id"])
        assert detail["requirements"]["goal"] == GOAL
        assert detail["requirements"]["workflow"]["test_history"] == []
    finally:
        await services.aclose()
