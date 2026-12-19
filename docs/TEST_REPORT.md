# Test report — 2026-12-19

This report separates **real execution** from **simulated model output**. It does
not claim that a live ChatGPT/Claude/Gemini connection was tested.

## Environment

- Linux sandbox, Python 3.12, Node 24, 2 CPUs, ~4 GB RAM.
- Chromium via Playwright (headless), installed at
  `~/.cache/ms-playwright/chromium-1200`.
- No Docker daemon (`docker --version` unavailable).
- No Ollama service on `localhost:11434`.
- No ChatGPT/Claude/Gemini/Qwen/DeepSeek/Grok/Copilot/Perplexity accounts and no
  OpenAI/Anthropic/Gemini API keys.
- SQLite + WAL in temporary test directories; network to external AI services
  was not used.

## Commands

```bash
python -m pytest -q -p no:cacheprovider
python scripts/smoke_demo.py
python scripts/ui_check.py
```

## Results

### Unit / security / integration / e2e

- **40 tests passed** (21 from 0.1.0 + 19 added in 0.2.0).
  - Contracts/utils/security helpers: JSON extraction, path traversal, redaction,
    injection heuristics, Fernet roundtrip, role completeness, phase transitions,
    pytest summary parsing, settings paths.
  - Scheduler: dependency order, claim/lease, completion, cancel/priority,
    restart recovery of an expired lease.
  - Messaging: persistence, injection flag, message budget.
  - Security: emergency stop, approval flow, sandbox blocked commands, timeout,
    secret scrubbing, workspace path and secret-write rejection.
  - API integration: real FastAPI + SQLite + scripted project, token guard,
    provider/team/project creation, run to delivery, file write/read, terminal,
    blocked `rm -rf /`, memory, documents, calls, approvals, emergency stop,
    audit, dashboard.
  - Browser integration: real Chromium against a local mock AI site — manual login
    simulation, encrypted storage state, removal of the persistent profile,
    restore from the encrypted export, send/capture, and a new manager instance.
  - Recovery: a persisted `running` project resumes and delivers after restart.
  - E2E: `scripts/smoke_demo.py` delivered a real project.

### 0.2.0 additions (19 tests)

- Evaluation: `echo` suite 2/2 against the scripted provider, labeled
  `simulated` end-to-end (DB, API, UI); `contract` suite fails honestly on
  echo (missing JSON keys); provider calls are recorded under `trace_key`.
- Trace export: JSONL lines for provider calls/audit/messages/tasks; message
  bodies are absent; push without a configured collector returns HTTP 400.
- Backup/restore: zip contains a sqlite3-backup snapshot + keys + manifest;
  restore checksum matches and the restored DB is readable; live data dir and
  non-empty targets are refused; backup is refused while a project runs.
- Webhooks: real signed POST to a local receiver, signature recomputed and
  matched, secret-looking fields stripped, token encrypted at rest; inbound goal
  creates a real project and bad tokens get 403.
- Voice: local note storage, unsupported extension rejected, unconfigured STT
  returns `available: false`; STT/TTS against a local mock server; transcripts
  are redacted and marked untrusted.
- LangGraph: compiled graph traverses 14 nodes on the success path (the three
  repair phases stay engine-owned); with `max_steps=1` exactly one real phase
  (`USER_GOAL`) executes and the project row is updated.
- Docling: detection false in this environment; used when available (fake
  module); falls back to pypdf on conversion errors.
- Provider HTTP paths: OpenAI-compatible, Anthropic, Gemini and Ollama adapters
  hit local mock servers through the real router; health is `ok`, responses
  parsed, calls recorded; a gateway-style `base_url` rides the same path.
- Extended API: evaluation, traces, backup, voice and channels endpoints under
  the token guard.

### Real autonomous demo

`python scripts/smoke_demo.py` (scripted provider, labeled simulated):

- Wrote real files: `app/main.py`, `tests/test_main.py`, `README.md`,
  `docs/architecture.md`, `docs/API.md`, `DELIVERY_REPORT.md`.
- Ran `python -m pytest -q -p no:cacheprovider` for real.
- First run: **2 tests failed** (status 200 instead of 201; empty title returned
  200 instead of 422). This is a real error, not a mock failure.
- `ERROR_DETECTION` created a corrective task; `AUTOMATIC_FIX` wrote the fixed
  implementation; `RETEST` passed **3/3**.
- Code review and security review ran; documentation and final validation ran.
- Delivered in ~10 s with `DELIVERY_REPORT.md`; all 14 provider calls marked
  `simulated`.

### UI

- 16 pages rendered in Chromium: dashboard, projects, workflow, team, accounts,
  browser, chat, activity, tasks, files, terminal, memory, logs, evaluation,
  security, settings.
- Project detail tabs: overview, tasks, chat, files, validation.
- **No console/page JS errors** in the final run.
- Integrated browser page rendered a real screenshot of the local mock site.
- Persian RTL text renders correctly; code/terminal areas remain LTR.

## Acceptance criteria status

| Criterion | Status | Evidence / blocker |
|---|---|---|
| Install and run with documented command | **Passed (local)** | `aitos serve` / uvicorn; API + UI served |
| Manual login to AI accounts in browser | **Implemented; mock-tested** | Chromium login flow against local mock; live account not available |
| Valid session persists after restart | **Passed (mechanism)** | Encrypted state restored into a new Chromium profile; live service not tested |
| At least three real providers | **Blocked** | No accounts/API keys; adapter layer ready |
| Multi-agent team formation | **Passed** | 12 roles, 9-agent default team, team builder |
| Real agent-to-agent dialogue | **Messages real; model simulated** | Discussion messages persisted and visible; scripted model |
| Automatic task division | **Passed** | Task decomposition + dependency-aware assignment |
| Real file creation/edit | **Passed** | Workspace files, patch validation, git commits |
| Code execution in sandbox | **Passed (local)** | Real pytest/compile; network isolation not available |
| Automated tests | **Passed** | 3/3 after fix; terminal endpoint |
| Automatic fix of a real error | **Passed** | 200→201 and validation bug fixed, retest green |
| Project state save/restore | **Passed** | SQLite persistence, lease recovery, restart recovery test |
| Live activity in UI | **Passed** | SSE + activity feed; Chromium render |
| End-to-end sample project | **Passed** | Todo API delivered with report |
| Model evaluation with honest labels | **Passed (simulated + mock HTTP)** | scripted 2/2 labeled simulated; mock OpenAI 2/2 not simulated; live model not tested |
| Redacted trace export | **Passed** | JSONL without prompts/secrets |
| Backup + safe restore | **Passed** | checksum verified; live dir refused |
| Signed webhook channel | **Passed (local receiver)** | HMAC matched; inbound project created |
| Voice notes + optional STT/TTS | **Passed (mock endpoints)** | audio local; transcripts untrusted |
| Optional LangGraph adapter | **Passed (extra installed)** | 14-node success path; one real phase |
| Complete install/use docs | **Passed** | README, runbook, providers, security, ADRs |

## Simulated vs real

- **Real:** FastAPI, SQLite, scheduler, sandbox, pytest, files, git, browser
  automation, encrypted session restore, UI, audit, approvals, emergency stop.
- **Simulated:** all model responses in the demo/tests (`kind=scripted`). The
  scripted provider is labeled in DB (`simulated_calls`), UI badges and
  `DELIVERY_REPORT.md`.
- **Not tested:** any live external AI provider, real API inference, Ollama
  daemon, Docker sandbox, CUA/Pipecat/AstrBot processes. The mock HTTP servers
  prove adapter request/response parsing, not that a real key or account works.

## To close the live-provider gap

1. Add a browser account and complete login manually (do not bypass CAPTCHA).
2. Run `POST /api/providers/{id}/health`; record the result.
3. Run a small send; verify the visible response and `ProviderCall` row.
4. Repeat for at least three providers; update the table in
   `docs/providers.md` and this report with dates and evidence.
5. Add a real API key or local Ollama and repeat `health/send`.
