# Roadmap

## Completed in 0.1.0

- **Phase 0 — Research:** reference repositories validated, licenses recorded,
  decisions in `docs/adr/0007-licenses.md` and `docs/phase0-research.md`.
- **Phase 1 — Foundation:** monorepo, FastAPI, SQLAlchemy/SQLite, contracts,
  event bus, token guard, audit, settings, CLI, Docker/Compose assets.
- **Phase 2 — Browser providers:** persistent Chromium profiles, encrypted state
  export/restore, manual login, remote screenshot/click/type, adapters for eight
  web services, health/rate-limit handling, CAPTCHA stop.
- **Phase 3 — Multi-agent engine:** roles, teams, scheduler, group chat,
  discussion/voting primitives, durable 17-phase FSM, budgets, recovery.
- **Phase 4 — Autonomous coding:** workspace, patch validation, git commits,
  local/Docker sandbox, real test runs, static scan, error detection, auto-fix,
  retest, delivery report.
- **Phase 5 — Memory/context/docs:** lexical memory, context budgeting,
  text/MD/CSV/JSON/HTML + optional PDF ingestion/search, artifacts.
- **Phase 6 — UI:** Persian RTL dashboard, 16 sections, SSE live activity,
  integrated browser, task board, files/editor, terminal, logs, evaluation,
  security, settings.
- **Phase 7 — Advanced integrations:** boundaries and docs only (Ollama adapter
  exists; Pipecat/CUA/AstrBot not integrated).
- **Phase 8 — Quality/security:** 21 tests incl. real Chromium and sandbox, token
  guard, approvals, emergency stop, path/secret controls, UI render check.
- **Phase 9 — Delivery:** README, runbook, test report, progress, ADRs,
  Dockerfile/compose, packaging.

## Not completed (blocked or next)

- Live verification of ChatGPT/Claude/Gemini/Qwen/DeepSeek/Grok/Copilot/Perplexity
  accounts — requires user accounts and ToS compliance.
- Real API inference with keys; Ollama inference with a running server.
- Docker sandbox verification — no Docker daemon in the build environment.
- OpenHands/Hindsight/OpenViking/Langfuse/Promptfoo/Pipecat/AstrBot integrations —
  optional, license-reviewed, behind adapters.
- Public deployment hardening: TLS, multi-user auth, rate limiting, signed audit.
- Browser selector verification against live DOMs.
- Desktop shell (Electron/Tauri) and noVNC for headless servers.

## Suggested next milestones

1. **Live-provider evidence pack:** three providers, dates, screenshots, call rows.
2. **Sandbox hardening:** Docker-in-Docker alternative, gVisor/Firecracker or
   OpenSandbox, network allowlist.
3. **Evaluation harness:** Promptfoo/Langfuse against real keys.
4. **Memory upgrade:** Hindsight/OpenViking adapter behind `MemoryService`.
5. **Desktop packaging:** Tauri shell with integrated browser and local data dir.
