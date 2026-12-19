# External messaging (0.2.0)

`services/messaging/webhooks.py` is the messaging boundary. An external bot
(AstrBot and friends) registers a URL + shared token and receives HMAC-signed,
redacted events (`X-AITOS-Signature: sha256=<hex>`); it can create a project via
`POST /api/channels/inbound/<token>` with `{goal, title?, team_id}`.

Rules:

- tokens are encrypted at rest; listings show only a hint,
- outbound payloads never contain prompts, keys or cookies,
- inbound goals go through the normal project validation and are audited,
- when `AITOS_API_TOKEN` is configured, the channel must also send it,
- AstrBot is AGPL-3.0 and must run as a separate service; no AGPL code is linked
  into the core.
