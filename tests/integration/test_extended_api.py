"""Extended API integration: evaluation, traces, backup, voice and channels."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from apps.api.main import create_app
from core.config import Settings

TOKEN = "test-token-123"
HOOK_TOKEN = "webhook-shared-secret-123456"
GOAL = "Build a tiny todo API with tests and a README; keep the scope small."


class _Receiver(BaseHTTPRequestHandler):
    hits: list = []

    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        _Receiver.hits.append((self.headers.get("X-AITOS-Signature"), self.rfile.read(length)))
        self.send_response(200)
        self.send_header("content-length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


@pytest.fixture()
def receiver():
    _Receiver.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Receiver)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}/hook", _Receiver.hits
    server.shutdown()
    server.server_close()


@pytest.fixture()
def client(tmp_path):
    app = create_app(
        Settings(
            data_dir=tmp_path / "aitos",
            browser_headless=True,
            sandbox_mode="local",
            api_token=TOKEN,
            human_approval_required=True,
        )
    )
    with TestClient(app) as c:
        yield c


def _seed(client) -> tuple[str, str]:
    headers = {"X-API-Token": TOKEN}
    account = client.post(
        "/api/providers",
        json={"service": "scripted", "kind": "scripted", "label": "Simulated", "config": {"scenario": "echo"}},
        headers=headers,
    ).json()
    team = client.post("/api/teams/default", json={"account_id": account["id"]}, headers=headers).json()
    project = client.post(
        "/api/projects", json={"title": "Extended API", "goal": GOAL, "team_id": team["team_id"]}, headers=headers
    ).json()
    return account["id"], project["id"]


def test_evaluation_and_traces(client) -> None:
    headers = {"X-API-Token": TOKEN}
    account_id, project_id = _seed(client)
    suites = client.get("/api/evaluation/suites").json()["suites"]
    assert {s["key"] for s in suites} == {"smoke", "echo", "contract"}

    run = client.post(
        "/api/evaluation/runs", json={"account_id": account_id, "suite": "echo"}, headers=headers
    )
    assert run.status_code == 200, run.text
    assert run.json()["passed"] == 2 and run.json()["simulated"] is True
    assert client.get("/api/evaluation/runs").json()[0]["suite"] == "echo"
    assert client.get(f"/api/evaluation/runs/{run.json()['id']}").json()["total"] == 2
    assert client.post(
        "/api/evaluation/runs", json={"account_id": "prov_missing", "suite": "echo"}, headers=headers
    ).status_code == 400

    client.post(f"/api/projects/{project_id}/messages", json={"content": "trace me"}, headers=headers)
    export = client.get(f"/api/projects/{project_id}/traces")
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(line) for line in export.text.splitlines() if line.strip()]
    assert lines and any(line["kind"] == "message" for line in lines)
    assert "trace me" not in export.text  # message bodies never leave the host
    push = client.post(f"/api/projects/{project_id}/traces/push", headers=headers)
    assert push.status_code == 400 and "not configured" in push.json()["detail"]


def test_backup_endpoints(client, tmp_path) -> None:
    headers = {"X-API-Token": TOKEN}
    _seed(client)
    created = client.post("/api/backup", headers=headers)
    assert created.status_code == 200, created.text
    name = created.json()["name"]
    assert client.get("/api/backups").json()["backups"][0]["name"] == name
    restored = client.post(
        "/api/restore", json={"backup": name, "target_dir": str(tmp_path / "restored")}, headers=headers
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["db_checksum_ok"] is True
    assert client.post(
        "/api/restore", json={"backup": name, "target_dir": "nope"}, headers=headers
    ).status_code == 400


def test_voice_notes_endpoints(client) -> None:
    headers = {"X-API-Token": TOKEN}
    _, project_id = _seed(client)
    upload = client.post(
        f"/api/projects/{project_id}/voice/notes",
        files={"file": ("memo.webm", b"RIFF-webm-bytes", "audio/webm")},
        headers=headers,
    )
    assert upload.status_code == 200, upload.text
    note_id = upload.json()["id"]
    assert client.get(f"/api/projects/{project_id}/voice/notes").json()["notes"][0]["id"] == note_id
    stt = client.post(f"/api/projects/{project_id}/voice/notes/{note_id}/transcribe", headers=headers)
    assert stt.status_code == 200 and stt.json()["available"] is False
    tts = client.post("/api/voice/tts", json={"text": "hello"}, headers=headers)
    assert tts.status_code == 501 and "not configured" in tts.json()["detail"]
    bad = client.post(
        f"/api/projects/{project_id}/voice/notes",
        files={"file": ("x.exe", b"MZ", "application/octet-stream")},
        headers=headers,
    )
    assert bad.status_code == 400


def test_webhook_channel_endpoints(client, receiver) -> None:
    headers = {"X-API-Token": TOKEN}
    url, hits = receiver
    _, project_id = _seed(client)
    _, team_id = _seed_team(client)

    registered = client.post(
        "/api/channels/webhooks",
        json={"url": url, "token": HOOK_TOKEN, "label": "bot"},
        headers=headers,
    )
    assert registered.status_code == 200, registered.text
    assert HOOK_TOKEN not in registered.text
    listed = client.get("/api/channels/webhooks").json()
    assert len(listed["webhooks"]) == 1 and "project.created" in listed["events"]

    # publishing a message triggers a real signed POST to the local receiver
    client.post(f"/api/projects/{project_id}/messages", json={"content": "hi"}, headers=headers)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not hits:
        time.sleep(0.05)
    assert hits, "webhook was not delivered"
    signature, body = hits[-1]
    assert signature and signature.startswith("sha256=")
    assert json.loads(body)["event"]

    inbound = client.post(
        f"/api/channels/inbound/{HOOK_TOKEN}",
        json={"goal": GOAL, "title": "From channel", "team_id": team_id},
        headers=headers,
    )
    assert inbound.status_code == 200, inbound.text
    assert inbound.json()["source"] == "channel"
    assert client.post(
        "/api/channels/inbound/wrong-token", json={"goal": GOAL, "team_id": team_id}, headers=headers
    ).status_code == 403
    assert client.delete(f"/api/channels/webhooks/{registered.json()['id']}", headers=headers).status_code == 200


def _seed_team(client) -> tuple[str, str]:
    headers = {"X-API-Token": TOKEN}
    accounts = client.get("/api/providers").json()
    account = accounts[0] if accounts else client.post(
        "/api/providers",
        json={"service": "scripted", "kind": "scripted", "config": {"scenario": "echo"}},
        headers=headers,
    ).json()
    team = client.post("/api/teams/default", json={"account_id": account["id"]}, headers=headers).json()
    return account["id"], team["team_id"]
