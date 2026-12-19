# PROGRESS — 2026-12-19

## Development phases

| Phase | Status | Notes |
|---|---|---|
| 0 — Research | ✅ Done | Licenses and repo status in `docs/phase0-research.md`; no restrictive code imported. |
| 1 — Foundation | ✅ Done | Monorepo, API, SQLite/WAL, contracts, SSE, audit, CLI. |
| 2 — Browser providers | ✅ Implemented / mock-tested | 8 adapters, encrypted sessions, remote control; live accounts not available. |
| 3 — Multi-agent engine | ✅ Done | Roles, teams, scheduler, messages, discussion, durable FSM, budgets. |
| 4 — Autonomous coding | ✅ Done (local) | Real files, git, sandbox pytest, auto-fix, retest, delivery. Docker untested. |
| 5 — Memory/context/docs | ✅ Done (offline) | Lexical memory, context budget, text/PDF ingestion/search. |
| 6 — UI | ✅ Done | 16 Persian RTL pages, SSE, integrated browser, terminal, evaluation. |
| 7 — Advanced integrations | ✅ Done for testable scope | Ollama adapter; evaluation runner, trace export, backup, webhook channels, voice notes/STT/TTS, optional LangGraph and Docling. CUA/OpenHands/Pipecat/AstrBot remain documented boundaries. |
| 8 — Quality/security | ✅ Done for scope | 40 tests; real Chromium; sandbox; token; approvals; emergency stop; signed/redacted webhooks; SQLite snapshot restore. |
| 9 — Final delivery | ✅ Done for offline scope | Docs, ADRs, Docker assets, packaged zip. GitHub repo creation is blocked by the plugin authorization (user must create it manually before the push). |

## Final acceptance checklist

| Criterion | Status |
|---|---|
| Install/run with documented command | ✅ `aitos serve`, `/api/health` |
| Manual login in browser | ✅ implemented; real Chromium tested against local mock; live account blocked |
| Session persists after restart | ✅ encrypted state restore test |
| ≥3 real providers | ❌ blocked: no accounts/keys |
| Team formation | ✅ 12 roles, team builder, default team |
| Agent dialogue | ✅ real structured messages; model output simulated |
| Automatic task division | ✅ |
| Real file generation/edit | ✅ |
| Sandbox code execution | ✅ local; Docker untested |
| Automated tests | ✅ real pytest |
| Auto-fix a real error | ✅ 2 failures → fixed → 3/3 pass |
| Save/restore project state | ✅ persistence + lease + restart recovery |
| Live activity UI | ✅ SSE + Chromium render |
| Sample project delivered | ✅ Todo API + report |
| Model evaluation with honest labels | ✅ scripted run 2/2 labeled simulated; mock OpenAI run 2/2 not simulated |
| Trace export without prompts/secrets | ✅ JSONL; message bodies absent |
| Backup + safe restore | ✅ checksum verified; live dir refused |
| Webhook channel (signed) | ✅ HMAC verified against local receiver; inbound creates project |
| Voice notes + optional STT/TTS | ✅ local storage; mock STT/TTS |
| Docs complete | ✅ README/runbook/providers/security/test report + ADR-0008 |

## Test evidence

- `python -m pytest -q -p no:cacheprovider` → **40 tests passed** (21 core + 19 added in 0.2.0).
- New in 0.2.0: evaluation suites/labels, JSONL traces, backup/restore checksum, signed webhook delivery + inbound, voice storage and mock STT/TTS, LangGraph compile (14-node success path) and one real phase execution, Docling detection/fallback, OpenAI/Anthropic/Gemini/Ollama adapter HTTP paths against local mock servers, extended API endpoints.
- `python scripts/smoke_demo.py` → delivered, 3 passed, simulated calls labeled.
- `python scripts/ui_check.py` → 16 pages, no JS errors, screenshots (evaluation page shows a real simulated run).
- `tests/integration/test_browser_session.py` → real Chromium, encrypted restore.
- `tests/integration/test_recovery.py` → persisted running project resumes.

## Blockers for full live acceptance

- No AI provider accounts or API keys in this environment. This is the only
  blocker for the "three real providers" criterion.
- No Docker daemon for sandbox verification.
- No Ollama server.
- Provider terms may restrict automation; no CAPTCHA/rate-limit bypass is
  implemented.

## Next actions

1. Add real accounts/keys and record health/send evidence with the `smoke` and `contract` evaluation suites.
2. Verify selectors against live DOMs; commit updated defaults.
3. Run Docker/VM sandbox tests in a Docker-enabled environment.
4. Point `AITOS_TRACE_EXPORT_URL` at a Langfuse/OTel collector and confirm ingestion.
5. Keep CUA/OpenHands/Pipecat/AstrBot as separate services; do not link restrictive licenses into the core.
