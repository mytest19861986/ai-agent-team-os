# Provider adapters: configuration, capabilities and honest status

The Provider Adapter Layer is the only path from the workflow to a model. All
adapters implement the same `BaseProvider` contract: `health()`, `send()`, and
capabilities (files, conversation, login). The workflow never imports a vendor.

## Catalog

| Kind | Services | Login | Files | Status in this environment |
|---|---|---|---|---|
| browser | chatgpt, claude, gemini, qwen, deepseek, grok, copilot, perplexity, custom | manual | yes | Implemented; real live accounts not tested |
| api | openai, anthropic, gemini, deepseek, qwen/dashscope, xai/grok, openrouter, groq, mistral, custom | API key | no | Implemented; no keys available |
| ollama | local Ollama | none | no | Implemented; Ollama not installed |
| manual | any (human pastes answer) | none | no | Implemented and tested |
| scripted | simulation | none | no | **Tests/demo only**, clearly labeled |

## Browser account configuration

Add a browser account through the UI or API. Minimum:

```json
{
  "service": "chatgpt",
  "kind": "browser",
  "label": "Personal ChatGPT",
  "config": {
    "base_url": "https://chatgpt.com/",
    "new_chat_url": "https://chatgpt.com/",
    "selectors": {
      "composer": "#prompt-textarea",
      "send": "button[data-testid='send-button']",
      "response": "[data-message-author-role='assistant']",
      "logged_in": "[data-testid='profile-button']",
      "logged_out": "a[href*='auth']",
      "file_input": "input[type='file']"
    }
  }
}
```

- Selectors are **best-effort** and unverified against live services. Override them
  when the UI changes. Do not add CAPTCHA-solving or access-control bypasses.
- `login` opens a persistent Chromium context. Use the integrated browser to finish
  login, then run health. The session is exported encrypted.
- The adapter sends only the visible assistant text back. Cookies, tokens and
  page HTML are never included in prompts.
- Per-account minimum interval and one-active-request lock are enforced. A
  rate-limit/CAPTCHA result stops the run; it is never retried automatically.

## API account configuration

```json
{
  "service": "openai",
  "kind": "api",
  "label": "OpenAI",
  "config": {
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "api_style": "openai",
    "max_tokens": 4096,
    "temperature": 0.2,
    "extra_body": {}
  },
  "api_key": "sk-..."
}
```

- `api_style`: `openai` (default), `anthropic`, `gemini`.
- Default base URLs are provided for OpenAI, DeepSeek, Qwen/DashScope, xAI,
  Anthropic, Gemini, OpenRouter, Mistral, Groq and Ollama's OpenAI-compatible API.
- API keys are encrypted with Fernet. `GET /api/providers` never returns them.
- `health()` for OpenAI-compatible accounts calls `/models`; for Anthropic/Gemini
  it checks that a key is configured (to avoid paid calls).

## Ollama

```json
{"service": "ollama", "kind": "ollama", "label": "Local", "config": {"base_url": "http://localhost:11434", "model": "llama3.1:8b"}}
```

`health()` calls `/api/tags`; `send()` uses `/api/chat`. No model was available in
this environment, so live inference was not tested. The adapter HTTP path is
exercised against a **local mock Ollama server** in
`tests/integration/test_provider_http.py` (real code, mock daemon).

## Manual provider

Create a `manual` account. When a workflow needs a response, a `manual_requests`
row is created and the project waits for a human answer in the UI. This is a
human-in-the-loop fallback, not autonomous AI. It is never counted as a real model
connection.

## Scripted provider

- `kind=scripted`, `service=scripted`, `config.scenario`: `todo_demo` or `echo`.
- `simulated=True` is recorded on every `ProviderCall`; the UI and delivery report
  show "simulated". It exists only so the workflow can be tested offline.
- Do not use it to claim that a real provider works.

## Gateways (Bifrost/LiteLLM) and mock-tested adapter paths

- Any OpenAI-compatible gateway is configured like a custom API account:
  `{"service": "openai", "kind": "api", "config": {"base_url": "http://gateway:8000/v1", "model": "..."}}`.
- Anthropic and Gemini styles are selected by `service`/`api_style` and also accept
  a custom `base_url` (self-hosted proxies, gateways).
- `tests/integration/test_provider_http.py` starts local mock servers and drives the
  **real adapter code** (OpenAI-compatible, Anthropic, Gemini, Ollama) through the
  router. It proves request/response parsing and telemetry, **not** that a live
  key, gateway or daemon works.

## Live-provider verification status

| Provider | Adapter | Selector verified | Live send tested | Blocker |
|---|---|---|---|---|
| ChatGPT | browser | no | no | no account |
| Claude | browser | no | no | no account |
| Gemini | browser | no | no | no account |
| Qwen | browser | no | no | no account |
| DeepSeek | browser | no | no | no account |
| Grok | browser | no | no | no account |
| Copilot | browser | no | no | no account |
| Perplexity | browser | no | no | no account |
| OpenAI/Anthropic/Gemini API | api | n/a | no | no API key |
| Ollama | ollama | n/a | no | not installed |

This table is intentionally explicit. To change it, add a real account/key, run
health and a send test, and record the evidence in `docs/TEST_REPORT.md`.
