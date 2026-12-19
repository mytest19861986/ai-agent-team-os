# Architecture (as built)

This is the actual implementation architecture, including the documented
deviations from the original reference document. The reference document is kept
as `upload/AI-Team-Architecture.md`; it is not copied into the deliverable.

## System diagram

```mermaid
flowchart TD
  U[User / Persian RTL dashboard] --> API[FastAPI REST + SSE]
  API --> ENG[Durable workflow engine]
  ENG <--> DB[(SQLite / PostgreSQL)]
  ENG --> ROUTER[ProviderRouter]
  ROUTER --> B[BrowserManager + adapters]
  ROUTER --> A[OpenAI/Anthropic/Gemini API]
  ROUTER --> O[Ollama]
  ROUTER --> M[Manual queue]
  B --> WEB[ChatGPT / Claude / Gemini / Qwen / DeepSeek / Grok / Copilot / Perplexity]
  ENG --> SCHED[Scheduler]
  ENG --> CODE[Coding service]
  CODE --> WS[(Workspace + git)]
  ENG --> SBX[Sandbox local/docker]
  ENG --> MEM[Memory / Documents]
  ENG --> AUD[Audit + approvals]
  API --> EVT[EventBus -> SSE]
```

## Module boundaries

| Module | Responsibility | Must not import |
|---|---|---|
| `packages/contracts` | DTOs only | core/providers/services |
| `packages/shared` | event bus, utils | business modules |
| `core/models` | SQLAlchemy rows | provider implementations |
| `core/workflows` | 17-phase FSM, budgets, recovery | FastAPI/Playwright |
| `core/orchestrator` | optional LangGraph compile of the same handlers (extra) | provider implementations |
| `core/scheduler` | queue/dependencies/lease | UI |
| `core/messaging` | structured messages/discussion | provider internals |
| `core/permissions` | RBAC/approvals/audit | UI |
| `providers/*` | vendor adapters | FastAPI |
| `services/*` | browser/sandbox/coding/memory/context/docs/evaluation/telemetry/backup/messaging/voice | UI |
| `apps/api` | composition root + HTTP | — |
| `apps/web` | static SPA | backend internals |

## Data model

- `provider_accounts`: service, kind, encrypted config/secret, health, usage.
- `agents`: role, model, account, system prompt, tools, team, parallelism.
- `projects`: goal, status, phase, phase attempts, requirements JSON, budget/usage.
- `project_runs`: run status and stats.
- `tasks`: title, role, dependencies, assignee, lease, attempt, artifacts.
- `messages`: channel, sender, recipient, kind, payload, injection flag.
- `provider_calls`: request/account/project/task, status, duration, simulated.
- `manual_requests`: pending human answers.
- `memory_entries`, `document_chunks`, `artifacts` (kind `file|doc|report|patch|voice`).
- `evaluation_runs`: account, suite, pass/fail counts, `simulated`, per-case results.
- `approval_requests`, `audit_entries`, `settings` (incl. encrypted webhook tokens).

SQLite WAL is the default. PostgreSQL is supported through SQLAlchemy async; it is
not tested in this environment. `database/` and `migrations/` document the additive
schema policy; the runtime currently uses `Base.metadata.create_all` plus WAL.

## Workflow state machine

```
USER_GOAL
  -> REQUIREMENTS_ANALYSIS
  -> PROJECT_PLANNING
  -> ARCHITECTURE_DESIGN
  -> TASK_DECOMPOSITION
  -> AGENT_ASSIGNMENT
  -> IMPLEMENTATION
  -> CODE_EXECUTION
  -> AUTOMATED_TESTING
  -> CODE_REVIEW
  -> SECURITY_REVIEW
  -> DOCUMENTATION
  -> FINAL_VALIDATION
  -> PROJECT_DELIVERY

failure (normal phase) -> ERROR_DETECTION -> AUTOMATIC_FIX -> RETEST
RETEST success -> phase after the failure origin
RETEST failure -> ERROR_DETECTION (up to max_fix_attempts) or failed
LOGIN_REQUIRED / RATE_LIMITED -> pause the project (no retry)
budget exhausted -> failed
emergency stop -> paused
```

Each transition and phase result is written before the next phase. Tasks carry a
lease; expired leases are requeued on restart. A paused/running project is
resumed from its persisted phase.

## API surface (summary)

- `POST /api/providers`, `PATCH/DELETE /api/providers/{id}`, health/login/test.
- `GET/POST /api/agents`, `GET /api/roles`, `POST /api/teams`.
- `POST /api/projects`, `GET /api/projects/{id}`, `POST .../runs`,
  `pause/resume/cancel`, tasks/messages/files/terminal/memory/documents/calls/
  validation/workspace.
- `GET /api/events` (SSE), `GET /api/events/history`, `GET /api/audit`,
  `GET /api/calls`, `GET /api/dashboard`.
- `GET/POST /api/approvals`, `POST /api/approvals/{id}/decide`.
- `POST /api/emergency-stop`, `POST /api/clear-emergency-stop`.
- Evaluation: `GET /api/evaluation/suites`, `POST /api/evaluation/runs`,
  `GET /api/evaluation/runs[/{id}]`.
- Telemetry: `GET /api/projects/{id}/traces` (JSONL),
  `POST /api/projects/{id}/traces/push`.
- Backup: `POST /api/backup`, `GET /api/backups`, `POST /api/restore`.
- Channels: `GET/POST /api/channels/webhooks`, `DELETE /api/channels/webhooks/{id}`,
  `POST /api/channels/inbound/{token}`.
- Voice: `POST/GET /api/projects/{id}/voice/notes`,
  `POST .../voice/notes/{id}/transcribe`, `POST /api/voice/tts`.
- Browser remote: screenshot/info/navigate/click/type/key/scroll.

## Frontend

`apps/web/static` is a dependency-free SPA (vanilla JS) with hash routing, real
API calls and one SSE connection. It renders 16 sections: dashboard, projects,
workflow, team, accounts, integrated browser, group chat, live activity, task
board, files/editor, terminal, memory/documents, logs, evaluation, security,
settings. No fake progress: all numbers come from `/api/dashboard` or project
state. Simulated provider calls are labeled everywhere.

## Security boundaries

- API token for mutating requests when configured.
- Secrets encrypted with Fernet; never sent to models.
- Browser profiles outside Git, `0700`; encrypted storage-state exports.
- Sandbox resource limits, scrubbed env, path validation, command blocklist.
- RBAC + human approvals + emergency stop + audit.
- Untrusted-content wrapping and injection heuristics.

## Known architectural gaps

- Local sandbox is not a hard boundary; network isolation unavailable here.
- Browser selectors are best-effort and not live-verified.
- No distributed scheduler; single-process queues.
- No built-in public auth/TLS; reverse proxy expected.
- No live provider verification due to missing accounts/keys.
