# Infrastructure

- `Dockerfile` at the repository root builds the API + UI with Playwright
  Chromium. Docker build was **not executed** in this environment (no Docker
  daemon); the file is provided for operators and follows the same dependency
  set as the local install.
- `docker-compose.yml` runs a single API container with a `/data` volume, health
  check, `no-new-privileges`, `init` and a large `/dev/shm` for Chromium.
- Production hardening still needs TLS, authentication, backup, log rotation and
  a reverse proxy. Bind to `127.0.0.1` unless you have that in place.
- The container uses `AITOS_SANDBOX_MODE=local`; Docker-in-Docker is not mounted
  (the Docker socket is deliberately not exposed). For a hard sandbox, use a
  separate OpenSandbox/VM service.

## Local alternative

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,browser]"
python -m playwright install chromium
aitos serve --host 127.0.0.1 --port 8123
```
