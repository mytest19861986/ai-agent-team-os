"""Optional LangGraph compile of the 17-phase workflow (ADR-0002 / ADR-0008).

The durable state machine in `core.workflows.engine` remains the source of truth:
persistence, leases, budgets, stop checks, failure routing and recovery live
there. This adapter compiles the SUCCESS transitions into a LangGraph graph so
the same phase handlers can be inspected and stepped under LangGraph tooling.

Rules:
- nothing is imported unless the `langgraph` extra is installed (`available()`)
- `execute=False` compiles/traverses the graph without touching the engine
- with `execute=True`, each node runs the real handler for one phase; the graph
  stops at the first unsuccessful outcome (retry policy is NOT duplicated)
- `max_steps` bounds how many real phases one invocation may execute
"""

from __future__ import annotations

from typing import Any

from core.workflows.engine import PHASES, SUCCESS_NEXT, PhaseContext, WorkflowEngine


def available() -> bool:
    try:
        import langgraph.graph  # noqa: F401
    except Exception:
        return False
    return True


def compile_workflow(
    engine: WorkflowEngine,
    *,
    project_id: str,
    run_id: str = "",
    execute: bool = False,
    max_steps: int | None = None,
) -> Any:
    """Return a compiled LangGraph CompiledGraph over the 17 phase nodes."""
    if not available():
        raise RuntimeError("langgraph is not installed; install the 'langgraph' extra")
    from langgraph.graph import END, START, StateGraph
    from typing_extensions import TypedDict

    class State(TypedDict, total=False):
        phase: str
        steps: int
        outcomes: list
        stopped: bool

    def make_node(phase: str):
        async def node(state) -> dict:
            steps = int(state.get("steps", 0)) + 1
            outcomes = list(state.get("outcomes", []))
            if not execute:
                outcomes.append({"phase": phase, "skipped": True})
                return {"phase": phase, "steps": steps, "outcomes": outcomes, "stopped": False}
            if max_steps is not None and steps > max_steps:
                outcomes.append({"phase": phase, "skipped": True})
                return {"phase": phase, "steps": steps, "outcomes": outcomes, "stopped": True}
            project = await engine._reload_project(project_id)
            if not project:
                outcomes.append({"phase": phase, "skipped": False, "success": False, "summary": "project not found"})
                return {"phase": phase, "steps": steps, "outcomes": outcomes, "stopped": True}
            outcome = await engine._dispatch(
                PhaseContext(engine, project, run_id or f"langgraph:{project_id}", phase)
            )
            outcomes.append(
                {
                    "phase": phase,
                    "skipped": False,
                    "success": bool(outcome.success),
                    "summary": (outcome.summary or "")[:200],
                }
            )
            return {"phase": phase, "steps": steps, "outcomes": outcomes, "stopped": not outcome.success}

        return node

    def route(phase: str):
        def _route(state) -> str:
            if state.get("stopped"):
                return END
            if phase == "PROJECT_DELIVERY":
                return END
            return SUCCESS_NEXT.get(phase, END)

        return _route

    graph = StateGraph(State)
    for phase in PHASES:
        graph.add_node(phase, make_node(phase))
    graph.add_edge(START, PHASES[0])
    for phase in PHASES:
        graph.add_conditional_edges(phase, route(phase))
    return graph.compile()


def nodes() -> list[str]:
    """Phase node names, in workflow order (no langgraph import needed)."""
    return list(PHASES)
