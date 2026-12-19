"""API integration test: real FastAPI + SQLite + real sandbox/pytest + scripted model.

The model layer is explicitly SIMULATED (scripted provider); everything else
(HTTP API, DB, workflow, file writes, compile, pytest, fix loop, delivery) runs
for real in a temp data dir.
"""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from apps.api.main import create_app
from core.config import Settings

TOKEN = "test-token-123"


def test_api_end_to_end(tmp_path) -> None:
    settings = Settings(
        data_dir=tmp_path / "aitos",
        browser_headless=True,
        sandbox_mode="local",
        api_token=TOKEN,
        human_approval_required=True,
    )
    app = create_app(settings)
    headers = {"X-API-Token": TOKEN}
    with TestClient(app) as client:
        # health is public even when a token is configured
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["database"] is True

        # token guard on mutations
        assert client.post("/api/providers", json={}).status_code == 401

        catalog = client.get("/api/catalog")
        assert catalog.status_code == 200
        assert len(catalog.json()["roles"]) == 12
        assert any(p["simulated"] for p in catalog.json()["providers"])

        account = client.post(
            "/api/providers",
            json={
                "service": "scripted",
                "kind": "scripted",
                "label": "Simulated demo",
                "config": {"scenario": "todo_demo"},
            },
            headers=headers,
        )
        assert account.status_code == 200, account.text
        account_id = account.json()["id"]
        assert account.json()["simulated"] is True

        health = client.post(f"/api/providers/{account_id}/health", headers=headers)
        assert health.status_code == 200
        assert health.json()["state"] == "ok"

        team = client.post(
            "/api/teams/default",
            json={"account_id": account_id},
            headers=headers,
        )
        assert team.status_code == 200, team.text
        team_id = team.json()["team_id"]
        assert len(team.json()["agents"]) == 9

        project = client.post(
            "/api/projects",
            json={
                "title": "Todo API (API test)",
                "goal": (
                    "Build a small FastAPI todo REST API with create and list endpoints, "
                    "input validation and pytest coverage. Deliver a README and passing tests."
                ),
                "team_id": team_id,
            },
            headers=headers,
        )
        assert project.status_code == 200, project.text
        project_id = project.json()["id"]

        started = client.post(f"/api/projects/{project_id}/runs", headers=headers)
        assert started.status_code == 200, started.text

        deadline = time.monotonic() + 90
        status = None
        while time.monotonic() < deadline:
            detail = client.get(f"/api/projects/{project_id}")
            assert detail.status_code == 200
            status = detail.json()["status"]
            if status in ("delivered", "failed", "paused", "cancelled"):
                break
            time.sleep(0.5)
        assert status == "delivered", detail.json()

        final = client.get(f"/api/projects/{project_id}").json()
        assert final["phase"] == "PROJECT_DELIVERY"
        assert final["progress"] == 100.0
        assert final["simulated_calls"] == final["total_calls"]
        assert final["total_calls"] > 0
        assert len(final["tasks"]) == 4

        tasks = client.get(f"/api/projects/{project_id}/tasks").json()
        assert all(t["status"] == "passed" for t in tasks)
        assert any("Fix POST /todos" in t["title"] for t in tasks)

        files = client.get(f"/api/projects/{project_id}/files").json()
        paths = {f["path"] for f in files}
        assert {"app/main.py", "tests/test_main.py", "README.md", "DELIVERY_REPORT.md"} <= paths

        readme = client.get(
            f"/api/projects/{project_id}/files/content", params={"path": "README.md"}
        ).json()
        assert "Todo API" in readme["content"]

        # user file write + read back
        put = client.put(
            f"/api/projects/{project_id}/files",
            json={"path": "notes.txt", "content": "hello"},
            headers=headers,
        )
        assert put.status_code == 200
        assert "hello" in client.get(
            f"/api/projects/{project_id}/files/content", params={"path": "notes.txt"}
        ).json()["content"]

        # terminal executes for real in the workspace
        term = client.post(
            f"/api/projects/{project_id}/terminal",
            json={"command": "python -m pytest -q -p no:cacheprovider", "timeout_s": 60},
            headers=headers,
        )
        assert term.status_code == 200, term.text
        assert term.json()["exit_code"] == 0
        assert term.json()["blocked"] is False

        # blocked destructive command
        blocked = client.post(
            f"/api/projects/{project_id}/terminal",
            json={"command": "rm -rf /", "timeout_s": 5},
            headers=headers,
        )
        assert blocked.status_code == 200
        assert blocked.json()["blocked"] is True

        # memory add + search
        mem = client.post(
            f"/api/projects/{project_id}/memory",
            json={"content": "Use POST /todos with status 201", "kind": "decision", "importance": 4},
            headers=headers,
        )
        assert mem.status_code == 200
        found = client.get(
            f"/api/projects/{project_id}/memory", params={"q": "todo 201"}
        ).json()
        assert found and any("201" in m["content"] for m in found)

        # messages
        msg = client.post(
            f"/api/projects/{project_id}/messages",
            json={"content": "User note: keep the API small."},
            headers=headers,
        )
        assert msg.status_code == 200
        history = client.get(f"/api/projects/{project_id}/messages").json()
        assert any(m["sender_name"] == "user" for m in history)

        # document upload + search
        docs = client.post(
            f"/api/projects/{project_id}/documents",
            files={"file": ("notes.md", b"# Notes\nThe todo API returns 201 on create.", "text/markdown")},
            headers=headers,
        )
        assert docs.status_code == 200, docs.text
        hits = client.get(
            f"/api/projects/{project_id}/documents/search", params={"q": "201 create"}
        ).json()
        assert hits and "201" in hits[0]["content"]

        # validation telemetry
        validation = client.get(f"/api/projects/{project_id}/validation").json()
        assert validation["validation"]["tests"]["exit_code"] == 0
        assert validation["simulated_calls"] == validation["total_calls"]

        # provider call log
        calls = client.get(f"/api/projects/{project_id}/calls").json()
        assert calls and all(c["simulated"] for c in calls)

        # provider test endpoint
        test = client.post(
            f"/api/providers/{account_id}/test",
            json={"prompt": "[PHASE:VOTE] yes?"},
            headers=headers,
        )
        assert test.status_code == 200
        assert test.json()["simulated"] is True
        assert "VOTE" in test.json()["text"]

        # deleting an account still used by agents is refused
        blocked_delete = client.delete(f"/api/providers/{account_id}", headers=headers)
        assert blocked_delete.status_code == 409

        # approvals
        approval = client.post(
            "/api/approvals",
            json={"action": "publish", "reason": "release the sample", "payload": {"tag": "v1"}},
            headers=headers,
        )
        assert approval.status_code == 200
        decision = client.post(
            f"/api/approvals/{approval.json()['id']}/decide",
            json={"approve": True, "decided_by": "tester"},
            headers=headers,
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"

        # emergency stop blocks terminal and reports in health
        client.post("/api/emergency-stop", json={"reason": "test"}, headers=headers)
        stopped = client.post(
            f"/api/projects/{project_id}/terminal",
            json={"command": "echo hi"},
            headers=headers,
        )
        assert stopped.status_code == 409
        client.post("/api/clear-emergency-stop", headers=headers)

        # audit trail exists
        audit = client.get("/api/audit").json()
        assert any(a["action"].startswith("phase.") for a in audit)
        assert any(a["action"] == "terminal.run" for a in audit)

        # dashboard aggregates real rows
        dashboard = client.get("/api/dashboard").json()
        assert dashboard["projects"]["total"] >= 1
        assert dashboard["provider_calls"]["simulated"] == dashboard["provider_calls"]["total"]
