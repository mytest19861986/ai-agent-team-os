"""Integration: real Chromium session persistence against a local mock site.

This validates the mechanism (manual login simulation, encrypted storage state,
restart restore, send/capture) without claiming a live ChatGPT account was used.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core.config import Settings
from core.security import SecretBox
from packages.shared.events import EventBus
from providers.profiles import get_profile
from services.browser import BrowserManager
from tests.browser_mock import start_mock_server


@pytest.mark.asyncio
async def test_browser_session_persists_and_send(tmp_path: Path) -> None:
    server, base, thread = start_mock_server()
    settings = Settings(data_dir=tmp_path / "aitos", browser_headless=True)
    settings.ensure_dirs()
    box = SecretBox(settings)
    bus = EventBus()
    account_id = "acct_mock_1"
    profile = get_profile(
        "chatgpt",
        {
            "base_url": base,
            "new_chat_url": base + "/chat",
            "selectors": {
                "composer": "#prompt-textarea",
                "send": "[data-testid='send-button']",
                "response": "[data-message-author-role='assistant']",
                "logged_in": "#user",
                "logged_out": "#login-link",
            },
        },
    )
    manager = BrowserManager(settings, box, bus)
    try:
        handle = await manager.open(account_id, "chatgpt", headless=True, profile=profile)
        await handle.page.goto(base + "/login", wait_until="domcontentloaded")
        await handle.page.click("#login-link")
        await handle.page.wait_for_selector("#user", timeout=10_000)
        assert await handle.page.locator("#user").is_visible()
        await manager.save_state(account_id)
        state_file = settings.sessions_dir / f"{account_id}.state.enc"
        assert state_file.exists()
        assert state_file.stat().st_size > 100
        # the export must not contain the cookie in plaintext
        assert b"session=ok" not in state_file.read_bytes()
        await manager.close_account(account_id)

        # remove the persistent profile: the encrypted export alone must restore
        shutil.rmtree(settings.profiles_dir / account_id, ignore_errors=True)
        handle2 = await manager.open(account_id, "chatgpt", headless=True, profile=profile)
        await handle2.page.goto(base + "/", wait_until="domcontentloaded")
        await handle2.page.wait_for_selector("#user", timeout=10_000)
        assert await handle2.page.locator("#user").is_visible()

        result = await manager.send(
            account_id,
            "chatgpt",
            "hello from AITOS",
            profile=profile,
            timeout_ms=15_000,
        )
        assert result["status"] == "ok", result
        assert "Echo: hello from AITOS" in result["text"]
        await manager.close()

        # a new manager (simulated process restart) restores the same session
        manager2 = BrowserManager(settings, box, bus)
        report = await manager2.health(account_id, "chatgpt", base_url=base, profile=profile)
        assert report.state == "logged_in", report
        await manager2.close()
    finally:
        await manager.close()
        server.shutdown()
        thread.join(timeout=2)
