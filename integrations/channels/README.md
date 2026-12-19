# Optional channels

`services/messaging/webhooks.py` (0.2.0) is the channel boundary:

- registered webhooks receive HMAC-signed, redacted events,
- `POST /api/channels/inbound/{token}` creates a project from an external bot,
- tokens are encrypted at rest and never appear in listings or payloads,
- when `AITOS_API_TOKEN` is configured, the channel must also send it.

AstrBot itself is AGPL-3.0 and stays a separate service; no AstrBot code is
linked into the core. A channel never gets raw provider cookies or prompts.
