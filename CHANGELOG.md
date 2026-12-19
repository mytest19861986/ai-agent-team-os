# Changelog

## 0.2.0 — 2026-12-19

### Added
- Evaluation runner (Promptfoo-style): three suites (`smoke`, `echo`,
  `contract`) run against one provider account through the real router; results
  are stored in `evaluation_runs`, exposed over REST and rendered in the
  Evaluation page. Simulated accounts are labeled end-to-end.
- Trace export: redacted JSONL of provider calls, phases, messages and tasks per
  project (`GET /projects/{id}/traces`) plus a generic HTTP exporter
  (`AITOS_TRACE_EXPORT_URL`, off by default).
- Backup/restore: consistent SQLite snapshot (sqlite3 backup API) + keys +
  encrypted sessions in `artifacts/backups`; refuses while a project runs;
  restore only into a new empty directory outside the live data dir.
- Webhook channel service: registered hooks receive HMAC-signed
  (`X-AITOS-Signature`), redacted events; inbound goal creation via
  `POST /channels/inbound/{token}`; tokens encrypted at rest.
- Voice service: local voice-note storage, optional OpenAI-compatible STT/TTS
  endpoints, browser Web Speech API (dictation + read-aloud) in the chat page.
- Optional LangGraph adapter (`core/orchestrator/langgraph_adapter.py`) that
  compiles the same 17 phase handlers; success path visits 14 nodes, the three
  repair phases stay engine-owned. Requires the `langgraph` extra.
- Optional Docling detection for PDF extraction with pypdf fallback.
- Provider adapter HTTP tests against local mock servers (OpenAI-compatible,
  Anthropic, Gemini, Ollama) exercising the real request/response code paths.
- Settings page: webhook management, backup now/list, optional-integration
  status; `GET /settings` reports `optional_integrations`.

### Changed
- Version 0.2.0; `langgraph` and `docling` extras in `pyproject.toml`.
- `scripts/ui_check.py` also records an evaluation run before rendering.

### Not done (unchanged blockers)
- No live provider account/key: live ChatGPT/Claude/Gemini connections remain
  untested. Docker sandbox, Ollama daemon, CUA and Pipecat/AstrBot processes are
  not available in this environment.

## 0.1.0 — 2026-12-19

### Added
- Durable 17-phase autonomous workflow with budgets, pause/resume/cancel,
  checkpointing and restart recovery.
- Provider Adapter Layer: browser (ChatGPT, Claude, Gemini, Qwen, DeepSeek, Grok,
  Copilot, Perplexity, custom), OpenAI-compatible/Anthropic/Gemini API, Ollama,
  manual human-in-the-loop, labeled scripted simulator.
- Playwright browser manager: persistent profiles, encrypted storage state,
  manual login, remote screenshot/click/type, health and rate-limit stop.
- Scheduler with dependencies, leases, retries and recovery.
- Structured agent messaging, group discussion, voting/consensus primitives.
- Local/Docker sandbox with resource limits, scrubbed env, path/command policy.
- Coding service with patch validation, git commits, real test runs, static scan.
- Memory, context budgeting and document ingestion/search.
- Persian RTL dashboard with 16 sections, SSE live activity, integrated browser,
  terminal, evaluation, security and settings.
- FastAPI REST/SSE API, token guard, approvals, emergency stop and audit.
- CLI (`aitos serve|demo|test|doctor`), Dockerfile, Compose, docs and ADRs.
- 21 tests including real Chromium session restore and a real fix loop.

### Known limitations
- No live AI provider connection was tested (no accounts/API keys).
- Local sandbox does not enforce network isolation.
- Browser selectors are unverified against live DOMs.
- Docker sandbox, Ollama, CUA/Pipecat/AstrBot and OpenHands integrations are not
  verified in this environment.
