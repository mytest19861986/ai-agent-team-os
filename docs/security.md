# Security model and operating rules

This document describes what AITOS actually enforces, and what it explicitly does
**not** promise. It is written for operators, not as marketing.

## Threat model

- **Model output is untrusted.** Any text produced by a browser page, API model,
  document or another agent can contain prompt injection. AITOS wraps it in
  `UNTRUSTED DATA` markers when it is embedded in a prompt and scans for obvious
  injection patterns. This is defense in depth, not a guarantee.
- **Provider sessions are credentials.** A logged-in browser profile can act as
  the user. It must never be exposed to the model, logs, task rows, messages or
  the sandbox.
- **Generated code is untrusted.** It runs in a restricted workspace, not in the
  host environment.
- **The local sandbox is not a hard security boundary.** It limits resources,
  paths and obvious destructive commands, but it runs as the same OS user and
  network isolation is unavailable in this environment.

## Controls implemented

### Secrets
- `SecretBox` encrypts browser storage state and API keys with Fernet. The master
  key lives in `AITOS_DATA_DIR/keys/master.key` with `0600`; use a fixed
  `AITOS_MASTER_KEY` in multi-container deployments.
- Browser profiles are stored under `var/profiles/<account>/` with `0700`.
- API keys are decrypted only inside the provider adapter for the HTTP call.
- Log/output redaction (`redact_secrets`) is applied to prompts stored in memory,
  sandbox output, provider errors and audit details.
- Generated files containing real token prefixes (`sk-...`, `ghp_...`, AWS keys,
  PEM blocks) are rejected by the coding service.
- Raw cookies are never returned by the API; the session endpoint only reports
  existence, size and encryption status.

### Browser sessions
- One Chromium persistent profile per provider account, plus an encrypted
  `storage_state` export after login and every send.
- Manual login only. CAPTCHA, rate limits, 2FA and account controls are never
  bypassed. If a CAPTCHA/rate-limit page is detected, the operation stops and the
  project pauses with a clear message.
- The remote browser API allows only http/https navigation and a small set of
  keys; it is intended for manual login.
- **Known limitation:** while Chromium runs, its profile files (including
  cookies) are plaintext on disk. Protect the data directory with OS permissions
  and full-disk encryption. `AITOS_BROWSER_PERSISTENT_PROFILES=false` can keep
  only the encrypted export, at the cost of durability for some logins.

### Sandbox
- Workspace paths are resolved under the project workspace; `..`, absolute paths
  and Windows-style paths are rejected.
- Environment is scrubbed: only `PATH`, `HOME`, `LANG`, `LC_ALL`, `TZ`, `TMPDIR`,
  `PYTHONIOENCODING`, `PYTHONUNBUFFERED`, `VIRTUAL_ENV`, `SSL_CERT_*`, `NODE_PATH`
  are passed. `AITOS_*`, API tokens and master keys are removed.
- `RLIMIT_CPU`, `RLIMIT_AS`, `RLIMIT_NOFILE`, `RLIMIT_FSIZE`, `RLIMIT_NPROC` and a
  hard wall-clock timeout are applied.
- A blocklist rejects destructive commands, secret paths, Docker socket access,
  `sudo`, `mkfs`, `dd`, fork bombs, `shutdown`, etc.
- Output is capped and redacted.
- Docker mode adds `--network none`, read-only rootfs, cap-drop ALL,
  no-new-privileges, pids and memory limits.
- **Not enforced in local mode:** network isolation (namespace creation was not
  permitted in this environment) and a separate OS user. Use Docker/VM/OpenSandbox
  for untrusted code.

### Permissions and approvals
- Role permissions are checked for agent tool use (`files.write`, `sandbox.execute`,
  etc.).
- Sensitive actions (`delete_project`, `delete_outside_workspace`, `external_send`,
  `payment`, `publish`, `provider_secret_change`) create a pending approval.
  Nothing executes while an approval is pending.
- An emergency stop is checked at every phase boundary, between tasks and before
  terminal execution. It blocks provider calls, sandbox execution and workflow
  continuation until cleared.
- Every permission decision, approval, phase transition, terminal command and file
  change writes an audit row.

### Prompt injection
- External and model content is wrapped as untrusted data in prompts.
- A heuristic scanner flags obvious injection patterns and stores
  `injection_flag` on messages.
- Agents cannot approve their own sensitive actions; only a user can decide.
- Tool output is never executed as a command without the sandbox policy.
- The platform does not claim that prompt injection is solved.

## Operational rules

1. Run the service on `127.0.0.1` unless you have authentication and TLS in front.
   `AITOS_API_TOKEN` protects mutating requests; set it for any exposed deployment.
2. Keep `AITOS_DATA_DIR` outside Git, on an encrypted volume, with backups.
3. Use Docker/VM/OpenSandbox for code produced by untrusted models.
4. Do not mount the Docker socket or the host home directory into the API or a
   sandbox.
5. Review `docs/providers.md` and the provider's terms before automating a web
   account. Web subscription automation may not be permitted by the provider.
6. Rotate the master key by re-encrypting sessions (not implemented as a one-click
   operation yet); do not lose it, or encrypted sessions/API keys become unreadable.
7. Test recovery in a staging environment: stop the process during a run, restart,
   and confirm the project resumes from its persisted phase.

## Known gaps

- No full-disk encryption inside AITOS.
- No rate-limit coordination across multiple API processes (single-process queue).
- Browser selectors are best-effort and unverified against live accounts.
- No cryptographic audit log (SQLite WAL, not append-only signed log).
- No built-in WAF/auth for public exposure.
