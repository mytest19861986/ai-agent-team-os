"""Webhook channel: signed delivery, encrypted token at rest, redacted payload."""

from __future__ import annotations

import asyncio
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from apps.api.services import build_services
from core.config import Settings
from services.messaging.webhooks import sign_payload
from tests.helpers import seed_project

GOAL = "Build a tiny todo API with tests and a README; keep the scope small."
TOKEN = "webhook-shared-secret-123456"


class _Receiver(BaseHTTPRequestHandler):
    received: list[dict] = []

    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        body = self.rfile.read(length)
        _Receiver.received.append(
            {
                "path": self.path,
                "signature": self.headers.get("X-AITOS-Signature"),
                "event": self.headers.get("X-AITOS-Event"),
                "body": body,
            }
        )
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):  # silence
        pass


@pytest.fixture()
def receiver():
    _Receiver.received = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Receiver)
    port = server.server_address[1]
    thread = __import__("threading").Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/hook", _Receiver.received
    server.shutdown()
    server.server_close()


@pytest.mark.asyncio
async def test_webhook_delivery_is_signed_and_redacted(tmp_path, receiver) -> None:
    url, received = receiver
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        hook = await services.webhooks.register(
            url=url, token=TOKEN, label="bot", events=["project.created", "provider.call"]
        )
        assert hook["token_hint"].endswith(TOKEN[-4:])
        assert "token_enc" not in hook and TOKEN not in json.dumps(hook)

        # token is encrypted at rest, never stored in plaintext
        from sqlalchemy import select

        from core.models import Setting

        async with services.db.session() as s:
            stored = (await s.execute(select(Setting).where(Setting.key == "channel_webhooks"))).scalar_one()
            raw = json.dumps(stored.value)
            assert TOKEN not in raw and "token_enc" in raw

        services.webhooks.start()
        await services.bus.publish(
            "project.created",
            project_id=seeded["project"]["id"],
            api_key="sk-secret-must-not-leak",
            note="hello",
        )
        await services.bus.publish("sandbox.run", ignored="should-not-be-delivered")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not received:
            await asyncio.sleep(0.05)
        await services.webhooks.aclose()
        assert len(received) == 1, received
        hit = received[0]
        assert hit["event"] == "project.created"
        assert hit["signature"] == sign_payload(TOKEN, hit["body"])
        payload = json.loads(hit["body"])
        assert "sk-secret-must-not-leak" not in hit["body"].decode()
        assert "api_key" not in payload["data"]

        hooks = await services.webhooks.list()
        assert hooks[0]["last_status"] == 200 and hooks[0]["last_error"] == ""
        assert await services.webhooks.delete(hook["id"]) is True
        assert await services.webhooks.delete(hook["id"]) is False
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_webhook_validation_and_inbound_goal(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        with pytest.raises(ValueError):
            await services.webhooks.register(url="ftp://x", token=TOKEN)
        with pytest.raises(ValueError):
            await services.webhooks.register(url="http://127.0.0.1:9/hook", token="short")
        await services.webhooks.register(url="http://127.0.0.1:9/hook", token=TOKEN)
        with pytest.raises(ValueError):
            await services.webhooks.register(url="http://127.0.0.1:9/hook", token=TOKEN)

        with pytest.raises(PermissionError):
            await services.webhooks.accept_inbound("wrong-token", {"goal": GOAL, "team_id": "t"})
        with pytest.raises(ValueError):
            await services.webhooks.accept_inbound(TOKEN, {"goal": "short", "team_id": seeded["team"]["team_id"]})
        with pytest.raises(ValueError):
            await services.webhooks.accept_inbound(TOKEN, {"goal": GOAL})
        project = await services.webhooks.accept_inbound(
            TOKEN,
            {"goal": GOAL, "title": "From channel", "team_id": seeded["team"]["team_id"]},
        )
        assert project["source"] == "channel" and project["status"] == "draft"
        assert project["id"] != seeded["project"]["id"]
    finally:
        await services.aclose()
