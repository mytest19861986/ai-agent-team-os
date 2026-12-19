"""UI smoke check: start the real API, seed a scripted demo, render pages with Chromium.

Screenshots are written to /tmp/render for a visual check; console/page errors are
reported. This is a real browser render, not a DOM mock.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PORT = 8123
BASE = f"http://127.0.0.1:{PORT}"
OUT = Path("/tmp/render")


def wait_health() -> None:
    for _ in range(80):
        try:
            r = httpx.get(BASE + "/api/health", timeout=2)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError("API did not become healthy")


def seed(mock_base: str) -> dict:
    account = httpx.post(
        BASE + "/api/providers",
        json={
            "service": "scripted",
            "kind": "scripted",
            "label": "Simulated demo (UI check)",
            "config": {"scenario": "todo_demo"},
        },
        timeout=10,
    ).json()
    browser = httpx.post(
        BASE + "/api/providers",
        json={
            "service": "chatgpt",
            "kind": "browser",
            "label": "Mock browser (UI check)",
            "config": {
                "base_url": mock_base,
                "new_chat_url": mock_base + "/chat",
                "selectors": {
                    "composer": "#prompt-textarea",
                    "send": "[data-testid='send-button']",
                    "response": "[data-message-author-role='assistant']",
                    "logged_in": "#user",
                    "logged_out": "#login-link",
                },
            },
        },
        timeout=10,
    ).json()
    team = httpx.post(
        BASE + "/api/teams/default", json={"account_id": account["id"]}, timeout=20
    ).json()
    project = httpx.post(
        BASE + "/api/projects",
        json={
            "title": "Todo API (UI check)",
            "goal": "Build a small FastAPI todo REST API with create and list endpoints, input validation and pytest coverage. Deliver a README and passing tests.",
            "team_id": team["team_id"],
        },
        timeout=10,
    ).json()
    httpx.post(BASE + f"/api/projects/{project['id']}/runs", timeout=10)
    deadline = time.monotonic() + 90
    status = None
    while time.monotonic() < deadline:
        p = httpx.get(BASE + f"/api/projects/{project['id']}", timeout=5).json()
        status = p["status"]
        if status in ("delivered", "failed", "paused", "cancelled"):
            break
        time.sleep(0.5)
    print("seeded project status:", status)
    # one evaluation run so the evaluation page shows a real (simulated) result
    eval_account = httpx.post(
        BASE + "/api/providers",
        json={
            "service": "scripted",
            "kind": "scripted",
            "label": "Simulated eval (UI check)",
            "config": {"scenario": "echo"},
        },
        timeout=10,
    ).json()
    ev = httpx.post(
        BASE + "/api/evaluation/runs",
        json={"account_id": eval_account["id"], "suite": "echo"},
        timeout=30,
    )
    print("evaluation run:", ev.status_code, ev.json().get("passed"), "/", ev.json().get("total"))
    if ev.json().get("passed") != ev.json().get("total"):
        for r in ev.json().get("results", []):
            print("  case:", r.get("name"), r.get("passed"), r.get("reason"))
    return {"account": account, "browser": browser, "team": team, "project": project, "status": status}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = ROOT / "var" / "uicheck"
    if data.exists():
        import shutil

        shutil.rmtree(data)
    env = dict(os.environ)
    env.update(
        {
            "AITOS_DATA_DIR": str(data),
            "AITOS_BROWSER_HEADLESS": "true",
            "AITOS_SANDBOX_MODE": "local",
            "AITOS_AUTO_RESUME": "true",
            "PYTHONUNBUFFERED": "1",
        }
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "apps.api.main:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        wait_health()
        from tests.browser_mock import start_mock_server

        mock_server, mock_base, mock_thread = start_mock_server()
        seed_info = seed(mock_base)
        from playwright.sync_api import sync_playwright

        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("console", lambda msg: errors.append(f"console.{msg.type}: {msg.text}") if msg.type == "error" else None)
            page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
            routes = [
                "dashboard", "projects", "workflow", "team", "accounts", "browser",
                "chat", "activity", "tasks", "files", "terminal", "memory",
                "logs", "evaluation", "security", "settings",
            ]
            for route in routes:
                page.goto(BASE + "/#/" + route, wait_until="networkidle")
                page.wait_for_timeout(1500 if route == "browser" else 900)
                title = page.locator("#page-title").inner_text()
                body = page.locator("body").inner_text()
                print(f"{route:12s} title={title!r} chars={len(body)}")
                page.screenshot(path=str(OUT / f"ui-{route}.png"), full_page=False)
            # project detail
            pid = seed_info["project"]["id"]
            page.goto(BASE + f"/#/projects/{pid}", wait_until="networkidle")
            page.wait_for_timeout(700)
            page.screenshot(path=str(OUT / "ui-project.png"), full_page=False)
            for tab in ["tasks", "chat", "files", "validation"]:
                page.goto(BASE + f"/#/projects/{pid}/{tab}", wait_until="networkidle")
                page.wait_for_timeout(500)
                page.screenshot(path=str(OUT / f"ui-project-{tab}.png"), full_page=False)
            browser.close()
        if errors:
            print("JS ERRORS:")
            for e in errors[:30]:
                print(" -", e)
        else:
            print("JS OK (no console/page errors)")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        try:
            mock_server.shutdown()
            mock_thread.join(timeout=2)
        except Exception:
            pass


if __name__ == "__main__":
    main()
