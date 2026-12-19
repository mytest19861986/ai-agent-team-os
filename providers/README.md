# Provider adapters

All provider adapters live in this package and implement `providers/base.py`.
Vendor-specific code is kept out of `core/`.

- `profiles.py` — browser URLs and selectors; overridable per account.
- `browser.py` — Playwright-backed browser adapter.
- `api.py` — OpenAI-compatible, Anthropic, Gemini.
- `ollama.py` — local models.
- `manual.py` — human-in-the-loop answer queue.
- `scripted.py` — labeled simulation for tests/demo only.
- `registry.py` — factory and public catalog.
- `router.py` — budgets, rate limit, telemetry and status translation.

Do not add CAPTCHA/rate-limit bypasses. Do not return cookies to the model. If a
selector changes, update `profiles.py` defaults and the account override docs in
`docs/providers.md`.
