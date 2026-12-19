"""Optional orchestration adapters (LangGraph can be added without touching handlers).

The MVP runs on the dependency-free durable state machine in core.workflows.
This package keeps the boundary explicit: `langgraph_adapter.compile_workflow`
compiles the same phase handlers into a LangGraph graph, while persistence,
budgets and recovery stay in the engine. Importing this package does NOT import
langgraph; `langgraph_adapter.available()` tells whether the extra is installed.
"""

from core.orchestrator import langgraph_adapter

__all__ = ["langgraph_adapter"]
