"""Phase 0 research: reference repositories, licenses and actual decisions.

Verified on 2026-12-19 through the GitHub API. Star counts are not a quality
signal here; the goal is license and architectural fit. No repository code was
copied into this project unless stated otherwise.
"""

from __future__ import annotations

# See docs/phase0-research.md for the full table. This module intentionally has
# no runtime dependency; it keeps the research traceable in the monorepo.
RESEARCH = [
    {
        "area": "Orchestration",
        "repo": "langchain-ai/langgraph",
        "url": "https://github.com/langchain-ai/langgraph",
        "license": "MIT",
        "status": "active; used as optional reference, not a core dependency",
        "decision": "Keep a dependency-free durable FSM; add a LangGraph adapter later if graph features are needed.",
    },
    {
        "area": "Multi-agent team",
        "repo": "afumu/openteam",
        "url": "https://github.com/afumu/openteam",
        "license": "PolyForm Noncommercial 1.0.0",
        "status": "Chrome extension; active",
        "decision": "Do not use as a dependency. UX reference only; commercial use needs a separate license.",
    },
    {
        "area": "Browser AI",
        "repo": "alexandrutodor/10x-chat (fork) / MikeChongCan/10x-chat (README source)",
        "url": "https://github.com/MikeChongCan/10x-chat",
        "license": "MIT; research/educational disclaimer and provider ToS caveats",
        "status": "active; the architecture link points to a zero-star fork",
        "decision": "Do not import code. Build an independent adapter layer; reuse the concept of persisted profiles.",
    },
    {
        "area": "Browser automation",
        "repo": "microsoft/playwright",
        "url": "https://github.com/microsoft/playwright",
        "license": "Apache-2.0",
        "status": "active",
        "decision": "Use directly for persistent contexts, screenshots and remote control.",
    },
    {
        "area": "Element detection",
        "repo": "browserbase/stagehand",
        "url": "https://github.com/browserbase/stagehand",
        "license": "MIT",
        "status": "active",
        "decision": "Not used in MVP; keep selectors configurable and add Stagehand behind an adapter.",
    },
    {
        "area": "Memory",
        "repo": "hindsightai/hindsight (vectorize-io redirect)",
        "url": "https://github.com/hindsightai/hindsight",
        "license": "MIT",
        "status": "active; server requires Postgres + LLM",
        "decision": "Optional integration; built-in offline lexical memory for MVP.",
    },
    {
        "area": "Context database",
        "repo": "volcengine/OpenViking",
        "url": "https://github.com/volcengine/OpenViking",
        "license": "AGPL-3.0 (server), Apache-2.0 (SDKs)",
        "status": "active",
        "decision": "Do not embed in MVP; optional adapter only after license review.",
    },
    {
        "area": "Documents",
        "repo": "docling-project/docling",
        "url": "https://github.com/docling-project/docling",
        "license": "MIT",
        "status": "active",
        "decision": "Optional heavy document adapter; built-in text/MD/CSV/JSON/HTML + optional PDF for MVP.",
    },
    {
        "area": "Coding agent",
        "repo": "OpenHands/OpenHands",
        "url": "https://github.com/OpenHands/OpenHands",
        "license": "MIT",
        "status": "active",
        "decision": "Optional; MVP uses an independent patch/test runner so the loop is testable without a full OpenHands stack.",
    },
    {
        "area": "Sandbox",
        "repo": "opensandbox-group/OpenSandbox (alibaba redirect)",
        "url": "https://github.com/opensandbox-group/OpenSandbox",
        "license": "Apache-2.0",
        "status": "active; Docker/Kubernetes required",
        "decision": "Optional external runtime; built-in local/Docker modes for MVP.",
    },
    {
        "area": "Local models",
        "repo": "ollama/ollama",
        "url": "https://github.com/ollama/ollama",
        "license": "MIT",
        "status": "active",
        "decision": "Supported via an adapter; not running in this environment.",
    },
    {
        "area": "API gateway",
        "repo": "maximhq/bifrost",
        "url": "https://github.com/maximhq/bifrost",
        "license": "Apache-2.0",
        "status": "active",
        "decision": "Optional gateway; direct OpenAI-compatible adapter used for MVP.",
    },
    {
        "area": "Voice",
        "repo": "pipecat-ai/pipecat",
        "url": "https://github.com/pipecat-ai/pipecat",
        "license": "BSD-2-Clause",
        "status": "active",
        "decision": "Not in MVP; optional integration in phase 7.",
    },
    {
        "area": "Messaging",
        "repo": "AstrBotDevs/AstrBot",
        "url": "https://github.com/AstrBotDevs/AstrBot",
        "license": "AGPL-3.0",
        "status": "active",
        "decision": "Not included as a dependency; optional separate integration only after license review.",
    },
    {
        "area": "UI reference",
        "repo": "iOfficeAI/AionUi",
        "url": "https://github.com/iOfficeAI/AionUi",
        "license": "Apache-2.0",
        "status": "active",
        "decision": "Design reference only; custom Persian RTL dashboard built.",
    },
    {
        "area": "Observability",
        "repo": "langfuse/langfuse",
        "url": "https://github.com/langfuse/langfuse",
        "license": "MIT (core), separate license for ee/",
        "status": "active",
        "decision": "Optional trace sink; built-in provider-call telemetry for MVP.",
    },
    {
        "area": "Evaluation",
        "repo": "promptfoo/promptfoo",
        "url": "https://github.com/promptfoo/promptfoo",
        "license": "MIT",
        "status": "active",
        "decision": "Optional evaluation harness when real API keys are available.",
    },
    {
        "area": "Development workflow",
        "repo": "obra/superpowers",
        "url": "https://github.com/obra/superpowers",
        "license": "MIT",
        "status": "active",
        "decision": "Workflow reference only; not a runtime dependency.",
    },
]
