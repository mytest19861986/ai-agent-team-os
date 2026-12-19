# Integrations (optional, behind adapters)

This directory contains optional integrations. None of them is required to run
AITOS, and restrictive licenses are not imported into the core product.

| Integration | Status in 0.2.0 | License note | Boundary |
|---|---|---|---|
| Hindsight memory | not implemented | MIT | `services/memory` adapter |
| OpenViking context DB | not implemented | AGPL-3.0 server, Apache-2.0 SDK | `services/context` adapter |
| Langfuse tracing | **export ready** (redacted JSONL + generic HTTP collector); direct Langfuse schema not wired | MIT core / EE split | `services/telemetry` |
| Promptfoo evaluation | **built-in equivalent** (`services/evaluation`: smoke/echo/contract suites over the real router) | MIT | `services/evaluation` |
| Pipecat voice | **not integrated**; minimal voice notes + optional OpenAI-compatible STT/TTS in `services/voice`; browser Web Speech in chat | BSD-2-Clause | `services/voice` |
| AstrBot messaging | **not linked**; HMAC-signed webhook channel is the bridge (`services/messaging/webhooks.py`) | AGPL-3.0 — do not link into core | separate service |
| OpenHands coding | not implemented (kept as an optional external runner; no client shipped to avoid inventing its API) | MIT | `services/coding` |
| OpenSandbox runtime | not implemented | Apache-2.0 | `services/sandbox` |
| Bifrost API gateway | **usable via config**: OpenAI-compatible `base_url` on an API account (same adapter path tested against a local mock) | Apache-2.0 | `providers/api.py` |
| Docling documents | **optional detection** in `services/documents` (used when installed, pypdf fallback) | MIT | `services/documents` |
| LangGraph orchestration | **optional adapter** (`core/orchestrator/langgraph_adapter.py`, extra `langgraph`) | MIT | `core/orchestrator` |

Rules:
- Read the license and pin a version before adding code.
- Do not copy AGPL/PolyForm Noncommercial code into the core.
- Keep the adapter interface in `services/` or `providers/` so the core remains
  replaceable.
- Record the integration in `docs/adr/` and update `docs/providers.md`.
