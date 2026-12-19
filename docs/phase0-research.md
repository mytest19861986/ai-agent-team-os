# Phase 0 — Reference repository validation

Verified 2026-12-19 through GitHub API and repository license files. Star counts
are deliberately not used as a quality signal. The goal is: license, maintenance,
dependency weight, and architectural fit.

| Area | Repository | License | Maintenance | Fit / decision |
|---|---|---|---|---|
| Orchestration | [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | MIT | active | Good library, but core uses a durable dependency-free FSM; optional adapter. |
| Multi-agent team | [afumu/openteam](https://github.com/afumu/openteam) | **PolyForm Noncommercial 1.0.0** | active Chrome extension | **Not used** in a commercial product without a separate license. UX reference only. |
| Browser AI | [MikeChongCan/10x-chat](https://github.com/MikeChongCan/10x-chat) (README source; architecture links a zero-star fork `alexandrutodor/10x-chat`) | MIT; research/educational disclaimer | active | Concept reference only; no code imported. Independent adapter built. |
| Browser automation | [microsoft/playwright](https://github.com/microsoft/playwright) | Apache-2.0 | active | Used directly for sessions, screenshots and remote control. |
| Element detection | [browserbase/stagehand](https://github.com/browserbase/stagehand) | MIT | active | Not in MVP; selectors configurable. Optional adapter. |
| Memory | [hindsightai/hindsight](https://github.com/hindsightai/hindsight) | MIT | active; Postgres + LLM | Optional integration; offline lexical memory for MVP. |
| Context database | [volcengine/OpenViking](https://github.com/volcengine/OpenViking) | **AGPL-3.0** server; Apache-2.0 SDKs | active | **Not embedded**; optional adapter after license review. |
| Documents | [docling-project/docling](https://github.com/docling-project/docling) | MIT | active | Optional heavy parser; built-in text/MD/CSV/JSON/HTML/PDF for MVP. |
| Coding agent | [OpenHands/OpenHands](https://github.com/OpenHands/OpenHands) | MIT | active | Optional; independent patch/test runner for MVP. |
| Sandbox | [opensandbox-group/OpenSandbox](https://github.com/opensandbox-group/OpenSandbox) (alibaba redirect) | Apache-2.0 | active; Docker/K8s | Optional external runtime; built-in local/Docker modes. |
| Local models | [ollama/ollama](https://github.com/ollama/ollama) | MIT | active | Supported; not installed here. |
| API gateway | [maximhq/bifrost](https://github.com/maximhq/bifrost) | Apache-2.0 | active | Optional; direct OpenAI-compatible adapter used. |
| Voice | [pipecat-ai/pipecat](https://github.com/pipecat-ai/pipecat) | BSD-2-Clause | active | Phase 7 optional. |
| Messaging | [AstrBotDevs/AstrBot](https://github.com/AstrBotDevs/AstrBot) | **AGPL-3.0** | active | **Not included**; optional separate integration after license review. |
| UI reference | [iOfficeAI/AionUi](https://github.com/iOfficeAI/AionUi) | Apache-2.0 | active | Design reference only. |
| Observability | [langfuse/langfuse](https://github.com/langfuse/langfuse) | MIT core; separate `ee/` license | active | Optional trace sink. |
| Evaluation | [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | MIT | active | Optional harness when real keys exist. |
| Workflow method | [obra/superpowers](https://github.com/obra/superpowers) | MIT | active | Workflow reference, not runtime. |
| CUA | [trycua/cua](https://github.com/trycua/cua) | not uniform at repo root | active | Not in MVP; desktop isolation required. |
| API/UI framework | [fastapi/fastapi](https://github.com/fastapi/fastapi) | MIT | active | Used. |
| DB | [sqlite/sqlite](https://github.com/sqlite/sqlite) | public domain | stable | Used in tests/runtime. |
| DB | [postgres/postgres](https://github.com/postgres/postgres) | PostgreSQL License | active | Optional via `AITOS_DB_URL`. |

## Decisions

1. **Do not copy code from restrictive licenses.** OpenTeam and AstrBot are not
   linked or imported. OpenViking is not embedded.
2. **Do not reinvent stable low-level libraries.** Playwright is used directly.
3. **Do not add heavy services for an MVP.** Hindsight/OpenViking/Docling/OpenHands/
   OpenSandbox/Bifrost/Pipecat are optional adapters behind existing boundaries.
4. **Be honest about live validation.** No ChatGPT/Claude/Gemini account or API key
   was available; live provider connections are marked untested, not mocked as
   success.
5. **10x-chat link issue.** The architecture file points to a fork with zero stars
   while the README names the upstream MIT project. This is documented and no code
   was taken.
6. **OpenTeam license issue.** PolyForm Noncommercial blocks normal commercial use;
   it remains a reference only.

## Evidence

- License files read: `langgraph` (MIT), `playwright` (Apache-2.0), `docling`
  (MIT), `OpenHands` (MIT), `ollama` (MIT), `bifrost` (Apache-2.0), `pipecat`
  (BSD-2-Clause), `AstrBot` (AGPL-3.0), `AionUi` (Apache-2.0), `langfuse`
  (MIT/EE split), `promptfoo` (MIT), `superpowers` (MIT), `stagehand` (MIT).
- `OpenViking` README: AGPLv3 for the main server, Apache-2.0 for SDKs; explicit
  restriction on wholesale rewriting/translation.
- `OpenTeam` LICENSE: PolyForm Noncommercial 1.0.0.
- `10x-chat` README: MIT © Mike Chong, research/educational disclaimer, supported
  providers ChatGPT/Gemini/Claude/Grok/Perplexity/NotebookLM.
- `OpenSandbox` README: Apache-2.0, Docker/Kubernetes runtime, sandbox API.
- `Hindsight` README: MIT, production Postgres, LLM required.
