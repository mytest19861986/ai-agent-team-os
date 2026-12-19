# Runbook

## 1. Install and run

```bash
cd ai-agent-team-os
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,browser]"
python -m playwright install chromium
cp .env.example .env
aitos doctor
aitos serve --host 127.0.0.1 --port 8123
```

Open `http://127.0.0.1:8123`. The API docs are at `/docs`; the OpenAPI schema at
`/openapi.json`.

Production notes:
- Put TLS and authentication in front (reverse proxy or VPN). Bind to
  `127.0.0.1` by default.
- Set `AITOS_API_TOKEN` and configure the dashboard to send `X-API-Token`.
- Set `AITOS_MASTER_KEY` to a stable value before the first restart.
- Keep `AITOS_DATA_DIR` on an encrypted volume with backups.

## 2. Data and backup

`AITOS_DATA_DIR` (default `var/`) contains:

```
aitos.db              SQLite state (WAL)
keys/master.key       Fernet master key (0600)
profiles/<account>/   Chromium profiles (cookies, 0700)
sessions/<account>.state.enc   encrypted storage_state exports
workspaces/<project>/workspace   generated projects
artifacts/<project>/logs         test/compile logs
repos/                reserved
```

Backup procedure (online, preferred since 0.2.0):
1. `POST /api/backup` (optionally `{"include_workspaces": true}`). It refuses while a
   project is running and writes `artifacts/backups/aitos-backup-<ts>.zip` with a
   consistent `sqlite3` backup snapshot, `keys/`, encrypted sessions and a manifest.
2. `GET /api/backups` lists archives.
3. Restore: `POST /api/restore {"backup": "<name>.zip", "target_dir": "/abs/new/dir"}`.
   The target must be an absolute path to an empty directory outside the live data
   dir; then start with `AITOS_DATA_DIR=<target>` and restart. The manifest SHA-256
   is verified before the restore is reported successful.

Cold backup still works: stop the service, copy the whole data directory including
`keys/`, and do not commit `var/` or any `.env` file.

Restore: copy the directory back and start the service. On startup, AITOS expires
manual requests that belonged to the dead process, recovers expired task leases and
resumes projects whose status is `running` when `AITOS_AUTO_RESUME=true`.

## 3. Recovery

- Each phase transition is persisted before execution.
- Tasks have a lease; on restart, expired leases are returned to `queued`.
- A project that was `running` is set to `paused` and resumed automatically only
  when `AITOS_AUTO_RESUME=true`.
- Manual provider requests that were pending in the dead process are marked
  `expired`; a human must answer them again if the workflow is resumed.
- If a project is `failed`, resume creates a new run from its persisted phase.

Test recovery in staging:
1. Start a project with the simulated provider.
2. Stop the process mid-run (or set a project to `running` in a staging DB).
3. Restart, call `GET /api/projects/{id}` and `/api/projects/{id}/runs`.
4. Confirm the project continues from the persisted phase, not from zero.

## 4. Emergency stop

```http
POST /api/emergency-stop
{"reason": "manual stop"}
```

- Checked at phase boundaries, between tasks, and before terminal/sandbox runs.
- Does not kill an HTTP request already in flight, but prevents new work.
- Clear with `POST /api/clear-emergency-stop`.
- Verify with `GET /api/health` → `emergency_stop`.

## 5. Approvals

- `GET /api/approvals?status=pending`
- `POST /api/approvals/{id}/decide` with `{"approve": true}`.

Sensitive actions are configurable in `AITOS_APPROVAL_POLICY` / the security
page. A pending approval does not execute anything; after approval, the action
must be re-run (or the workflow resumed).

## 6. Logs and diagnostics

- `GET /api/audit` — permission/phase/terminal/file audit.
- `GET /api/calls` — provider calls with `simulated` flag.
- `GET /api/events/history` — live event history.
- `GET /api/projects/{id}/validation` — acceptance, tests, findings.
- Logs are also written to `artifacts/<project>/logs/` for tests and compile runs.

## 7. Common problems

| Symptom | Cause | Action |
|---|---|---|
| `401 invalid or missing X-API-Token` | API token configured | Send the token from the UI/settings |
| Browser login stuck on CAPTCHA | provider protection | Finish it manually; never bypass |
| `login_required` pauses project | session expired | Re-login, run health, resume |
| `pytest` not found in sandbox | PATH/login shell | Use `python -m pytest`; sandbox uses `/bin/sh -c` |
| Docker sandbox unavailable | Docker not installed | Use `local` or install Docker |
| Selector not found | provider UI changed | Override selectors in account config |
| Project stays `paused` after restart | `AITOS_AUTO_RESUME=false` | Resume from UI or API |
| Empty SSE events | proxy buffering | disable buffering for `/api/events` |

## 8. Upgrades

- Backup the data dir.
- Run `aitos test` in a staging checkout.
- Apply schema changes through `database/` migrations or SQLAlchemy `create_all`
  for additive changes. Do not downgrade a DB without a backup.
- Rotate `AITOS_MASTER_KEY` only with a re-encryption plan; losing it makes
  encrypted sessions/API keys unreadable.
