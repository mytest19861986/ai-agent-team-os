"""Playwright browser session manager.

Design:
- one Chromium persistent profile per provider account (0700, outside git)
- an encrypted storage_state export is written after login and after every send
- login is manual: the platform never solves CAPTCHA and never bypasses limits
- a remote-control API lets a user finish login from the web UI
- only the model's visible response text is returned; cookies/tokens never
  enter prompts, logs, messages or the model context

Known limitation: while Chromium runs, its profile files (including cookies)
are plaintext on disk under AITOS_DATA_DIR/profiles. Protect the data dir,
use full-disk encryption, and set AITOS_BROWSER_PERSISTENT_PROFILES=false to
keep only the encrypted storage_state export (less durable for some logins).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from packages.contracts.schemas import HealthReport, ProviderStatus
from providers.profiles import BrowserProfile, get_profile

log = logging.getLogger(__name__)

CAPTCHA_PATTERNS = (
    "verify you are human",
    "unusual traffic",
    "unusual usage",
    "rate limit",
    "too many requests",
    "temporarily blocked",
    "access denied",
    "captcha",
    "just a moment",
    "security check",
)
LOGIN_TEXT_PATTERNS = ("log in", "sign in", "登录", "_sign in")


class BrowserError(RuntimeError):
    pass


class LoginRequired(BrowserError):
    pass


class RateLimited(BrowserError):
    pass


@dataclass
class BrowserHandle:
    account_id: str
    service: str
    profile: BrowserProfile
    context: Any
    page: Any
    headless: bool
    opened_at: float = field(default_factory=time.time)
    busy: asyncio.Lock = field(default_factory=asyncio.Lock)


class BrowserManager:
    def __init__(self, settings, box, event_bus=None) -> None:
        self.settings = settings
        self.box = box
        self.bus = event_bus
        self._pw = None
        self._handles: dict[str, BrowserHandle] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_call: dict[str, float] = {}
        self._login_tasks: dict[str, asyncio.Task] = {}
        self._xvfb: subprocess.Popen | None = None
        self._display = os.environ.get("DISPLAY", "")

    # ------------------------------------------------------------------ util
    def _lock(self, account_id: str) -> asyncio.Lock:
        return self._locks.setdefault(account_id, asyncio.Lock())

    def _profile_dir(self, account_id: str) -> Path:
        p = self.settings.profiles_dir / account_id
        p.mkdir(parents=True, exist_ok=True)
        try:
            p.chmod(0o700)
        except OSError:
            pass
        return p

    def _state_path(self, account_id: str) -> Path:
        return self.settings.sessions_dir / f"{account_id}.state.enc"

    async def _ensure_playwright(self):
        if self._pw is None:
            from playwright.async_api import async_playwright

            self._pw = await async_playwright().start()
        return self._pw

    def _ensure_display(self) -> None:
        if os.environ.get("DISPLAY"):
            return
        if self._xvfb and self._xvfb.poll() is None:
            os.environ["DISPLAY"] = self._display
            return
        display = self.settings.xvfb_display or ":99"
        try:
            proc = subprocess.Popen(
                ["Xvfb", display, "-screen", "0", "1280x900x24", "-nolisten", "tcp"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(0.8)
            if proc.poll() is None:
                self._xvfb = proc
                self._display = display
                os.environ["DISPLAY"] = display
                log.info("started Xvfb on %s for headed browser automation", display)
        except Exception as exc:  # pragma: no cover - environment dependent
            log.warning("could not start Xvfb: %s", exc)

    async def _start(self, account_id: str, service: str, headless: bool, profile: BrowserProfile | None = None) -> BrowserHandle:
        pw = await self._ensure_playwright()
        if not headless:
            self._ensure_display()
        profile_dir = self._profile_dir(account_id)
        context = await pw.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=headless,
            viewport={"width": 1280, "height": 900},
            locale="en-US",
            timezone_id="UTC",
            accept_downloads=True,
        )
        page = context.pages[0] if context.pages else await context.new_page()
        page.set_default_timeout(20_000)
        profile = profile or get_profile(service)
        handle = BrowserHandle(
            account_id=account_id,
            service=service,
            profile=profile,
            context=context,
            page=page,
            headless=headless,
        )
        await self._apply_saved_state(handle)
        self._handles[account_id] = handle
        return handle

    async def open(
        self,
        account_id: str,
        service: str,
        headless: bool | None = None,
        profile: BrowserProfile | None = None,
    ) -> BrowserHandle:
        async with self._lock(account_id):
            existing = self._handles.get(account_id)
            if existing:
                try:
                    if existing.context.pages:  # still alive
                        return existing
                except Exception:
                    self._handles.pop(account_id, None)
            return await self._start(
                account_id, service, self.settings.browser_headless if headless is None else headless, profile
            )

    async def close_account(self, account_id: str) -> None:
        async with self._lock(account_id):
            handle = self._handles.pop(account_id, None)
            if handle:
                with contextlib.suppress(Exception):
                    await handle.context.close()
        self._login_tasks.pop(account_id, None)

    async def close(self) -> None:
        for account_id in list(self._handles):
            with contextlib.suppress(Exception):
                await self.close_account(account_id)
        if self._pw:
            with contextlib.suppress(Exception):
                await self._pw.stop()
            self._pw = None
        if self._xvfb:
            with contextlib.suppress(Exception):
                self._xvfb.terminate()
            self._xvfb = None

    # ------------------------------------------------------------- sessions
    def load_state(self, account_id: str) -> dict | None:
        path = self._state_path(account_id)
        if not path.exists():
            return None
        try:
            return self.box.decrypt_json(path.read_text())
        except Exception as exc:
            log.warning("cannot decrypt browser state for %s: %s", account_id, exc)
            return None

    async def save_state(self, account_id: str, context=None) -> dict | None:
        handle = self._handles.get(account_id)
        ctx = context or (handle.context if handle else None)
        if not ctx:
            return None
        try:
            state = await ctx.storage_state()
            token = self.box.encrypt_json(state)
            path = self._state_path(account_id)
            path.write_text(token)
            path.chmod(0o600)
            return state
        except Exception as exc:
            log.warning("could not save browser state for %s: %s", account_id, exc)
            return None

    async def _apply_saved_state(self, handle: BrowserHandle) -> None:
        state = self.load_state(handle.account_id)
        if not state:
            return
        try:
            cookies = state.get("cookies") or []
            if cookies:
                await handle.context.add_cookies(cookies)
            origins = state.get("origins") or []
            if origins:
                page = await handle.context.new_page()
                for origin in origins[:5]:
                    items = origin.get("localStorage") or []
                    if not items:
                        continue
                    try:
                        await page.goto(origin["origin"], wait_until="domcontentloaded", timeout=15_000)
                        data = {i["name"]: i["value"] for i in items}
                        await page.evaluate(
                            "items => { for (const [k, v] of Object.entries(items)) "
                            "localStorage.setItem(k, v); }",
                            data,
                        )
                    except Exception:
                        continue
                with contextlib.suppress(Exception):
                    await page.close()
        except Exception as exc:
            log.info("could not restore browser state for %s: %s", handle.account_id, exc)

    def has_saved_state(self, account_id: str) -> bool:
        return self._state_path(account_id).exists()

    # --------------------------------------------------------------- detect
    async def _visible(self, page, selector: str) -> bool:
        if not selector:
            return False
        try:
            loc = page.locator(selector).first
            return bool(await loc.is_visible())
        except Exception:
            return False

    async def detect_state(self, page, profile: BrowserProfile, url: str = "") -> str:
        current = (url or page.url or "").lower()
        for part in profile.login_url_parts:
            if part.lower() in current:
                return "needs_login"
        if await self._visible(page, profile.logged_out):
            return "needs_login"
        if await self._visible(page, profile.logged_in):
            return "logged_in"
        if await self._visible(page, profile.composer):
            return "logged_in"
        body = ""
        with contextlib.suppress(Exception):
            body = (await page.locator("body").inner_text())[:4000].lower()
        if any(p in body for p in CAPTCHA_PATTERNS):
            return "rate_limited"
        if any(p in body for p in LOGIN_TEXT_PATTERNS) and not profile.composer:
            return "needs_login"
        return "unknown"

    async def health(
        self,
        account_id: str,
        service: str,
        base_url: str = "",
        headless: bool = True,
        profile: BrowserProfile | None = None,
    ) -> HealthReport:
        profile = profile or get_profile(service)
        url = base_url or profile.base_url
        if not url:
            return HealthReport("error", "no base_url configured")
        try:
            handle = await self.open(account_id, service, headless=headless, profile=profile)
            page = handle.page
            await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            await page.wait_for_timeout(1_500)
            state = await self.detect_state(page, profile, page.url)
            await self.save_state(account_id, handle.context)
            if state == "logged_in":
                return HealthReport("logged_in", f"session active on {page.url}")
            if state == "needs_login":
                return HealthReport("needs_login", "manual login required (or session expired)")
            if state == "rate_limited":
                return HealthReport("error", "provider presented a CAPTCHA/rate-limit page; not bypassed")
            return HealthReport("ok", f"reachable at {page.url}; login state unknown")
        except Exception as exc:
            return HealthReport("unavailable", f"{type(exc).__name__}: {str(exc)[:180]}")

    async def login(
        self,
        account_id: str,
        service: str,
        headless: bool | None = None,
        timeout_s: int = 900,
        profile: BrowserProfile | None = None,
    ) -> HealthReport:
        """Open a browser for manual login and wait until a logged-in indicator appears."""
        profile = profile or get_profile(service)
        if not profile.base_url:
            return HealthReport("error", "no base_url configured")
        try:
            handle = await self.open(account_id, service, headless=headless, profile=profile)
            await handle.page.goto(profile.base_url, wait_until="domcontentloaded", timeout=45_000)
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                body = ""
                with contextlib.suppress(Exception):
                    body = (await handle.page.locator("body").inner_text())[:4000].lower()
                if any(p in body for p in CAPTCHA_PATTERNS):
                    return HealthReport(
                        "error",
                        "CAPTCHA/rate-limit page detected; the platform does not bypass it. "
                        "Finish the challenge manually in the remote browser, then retry health.",
                    )
                state = await self.detect_state(handle.page, profile, handle.page.url)
                if state == "logged_in":
                    await self.save_state(account_id, handle.context)
                    if self.bus:
                        await self.bus.publish("provider.health", account_id=account_id, state="logged_in")
                    return HealthReport("logged_in", f"login detected at {handle.page.url}")
                await asyncio.sleep(2)
            return HealthReport("needs_login", f"login not completed within {timeout_s}s")
        except Exception as exc:
            return HealthReport("error", f"{type(exc).__name__}: {str(exc)[:180]}")

    # ---------------------------------------------------------------- send
    async def _wait_rate_limit(self, account_id: str) -> None:
        interval = max(0, self.settings.browser_min_interval_ms) / 1000
        last = self._last_call.get(account_id, 0)
        wait = interval - (time.monotonic() - last)
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_call[account_id] = time.monotonic()

    async def _response_snapshot(self, page, profile: BrowserProfile) -> tuple[int, str]:
        texts: list[str] = []
        for selector in (profile.response, profile.response_fallback):
            if not selector:
                continue
            try:
                loc = page.locator(selector)
                n = await loc.count()
                if n:
                    for i in range(max(0, n - 3), n):
                        try:
                            t = await loc.nth(i).inner_text()
                        except Exception:
                            continue
                        if t.strip():
                            texts.append(t.strip())
                if texts:
                    break
            except Exception:
                continue
        return len(texts), texts[-1] if texts else ""

    async def _capture_response(
        self,
        page,
        profile: BrowserProfile,
        before_count: int,
        before_text: str,
        deadline: float,
    ) -> str:
        last = ""
        stable = 0
        while time.monotonic() < deadline:
            await page.wait_for_timeout(1_200)
            count, text = await self._response_snapshot(page, profile)
            if text and (count > before_count or (text != before_text and text)):
                if text == last:
                    stable += 1
                else:
                    stable = 0
                last = text
                if stable >= 2:
                    return text[: profile.max_response_chars]
            body = ""
            with contextlib.suppress(Exception):
                body = (await page.locator("body").inner_text())[:4000].lower()
            if any(p in body for p in CAPTCHA_PATTERNS):
                raise RateLimited("provider reported a CAPTCHA or rate limit; not bypassed")
        if last:
            return last[: profile.max_response_chars]
        raise BrowserError("no response captured before timeout")

    async def send(
        self,
        account_id: str,
        service: str,
        prompt: str,
        conversation_id: str | None = None,
        timeout_ms: int | None = None,
        attachments: list[str] | None = None,
        headless: bool | None = None,
        profile: BrowserProfile | None = None,
    ) -> dict[str, Any]:
        profile = profile or get_profile(service)
        timeout = (timeout_ms or self.settings.browser_timeout_ms) / 1000
        handle = await self.open(account_id, service, headless=headless, profile=profile)
        async with self._lock(account_id):
            await self._wait_rate_limit(account_id)
            page = handle.page
            state = await self.detect_state(page, profile, page.url)
            if state == "needs_login":
                return {"status": ProviderStatus.LOGIN_REQUIRED, "error": "manual login required"}
            if state == "rate_limited":
                return {"status": ProviderStatus.RATE_LIMITED, "error": "provider rate limit/CAPTCHA; not bypassed"}

            target = profile.new_chat_url or profile.base_url
            if conversation_id and profile.conversation_url_pattern:
                target = profile.conversation_url_pattern.format(conversation_id=conversation_id)
            if not target:
                return {"status": ProviderStatus.ERROR, "error": "no URL configured for this service"}
            if target != page.url:
                await page.goto(target, wait_until="domcontentloaded", timeout=45_000)
                await page.wait_for_timeout(1_000)
                state = await self.detect_state(page, profile, page.url)
                if state == "needs_login":
                    return {"status": ProviderStatus.LOGIN_REQUIRED, "error": "manual login required"}

            composer = page.locator(profile.composer).first
            try:
                await composer.wait_for(state="visible", timeout=20_000)
            except Exception as exc:
                return {"status": ProviderStatus.ERROR, "error": f"composer not found: {exc}"}
            before_count, before_text = await self._response_snapshot(page, profile)
            await composer.click()
            await composer.fill(prompt)
            if attachments:
                try:
                    await page.set_input_files(profile.file_input, attachments)
                except Exception as exc:
                    log.info("file upload skipped: %s", exc)

            sent = False
            if profile.send:
                try:
                    btn = page.locator(profile.send).first
                    if await btn.is_visible() and await btn.is_enabled():
                        await btn.click()
                        sent = True
                except Exception:
                    sent = False
            if not sent:
                await page.keyboard.press("Enter")

            deadline = time.monotonic() + timeout
            try:
                text = await self._capture_response(page, profile, before_count, before_text, deadline)
            except RateLimited:
                await self.save_state(account_id)
                return {"status": ProviderStatus.RATE_LIMITED, "error": "rate limited/CAPTCHA during send"}
            except BrowserError as exc:
                await self.save_state(account_id)
                return {"status": ProviderStatus.TIMEOUT, "error": str(exc)}

            await self.save_state(account_id)
            return {
                "status": ProviderStatus.OK,
                "text": text,
                "conversation_id": page.url,
                "url": page.url,
            }

    # --------------------------------------------------------------- remote
    def _handle(self, account_id: str) -> BrowserHandle:
        handle = self._handles.get(account_id)
        if not handle:
            raise BrowserError("browser is not open for this account")
        return handle

    async def screenshot(self, account_id: str, full_page: bool = False) -> bytes:
        handle = self._handle(account_id)
        return await handle.page.screenshot(full_page=full_page, type="png")

    async def page_info(self, account_id: str) -> dict[str, Any]:
        handle = self._handle(account_id)
        profile = handle.profile
        state = await self.detect_state(handle.page, profile, handle.page.url)
        return {
            "url": handle.page.url,
            "title": await handle.page.title(),
            "login_state": state,
            "headless": handle.headless,
        }

    async def remote_navigate(self, account_id: str, url: str) -> dict[str, Any]:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise BrowserError("only http/https navigation is allowed")
        handle = self._handle(account_id)
        await handle.page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        return await self.page_info(account_id)

    async def remote_click(self, account_id: str, x: float, y: float) -> None:
        handle = self._handle(account_id)
        await handle.page.mouse.click(float(x), float(y))

    async def remote_type(self, account_id: str, text: str, submit: bool = False) -> None:
        handle = self._handle(account_id)
        await handle.page.keyboard.type(text[:5000], delay=5)
        if submit:
            await handle.page.keyboard.press("Enter")

    async def remote_key(self, account_id: str, key: str) -> None:
        allowed = {"Enter", "Tab", "Escape", "Backspace", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Delete"}
        if key not in allowed:
            raise BrowserError(f"key not allowed: {key}")
        handle = self._handle(account_id)
        await handle.page.keyboard.press(key)

    async def remote_scroll(self, account_id: str, dy: int, dx: int = 0) -> None:
        handle = self._handle(account_id)
        await handle.page.mouse.wheel(int(dx), int(dy))

    async def remote_screenshot_b64(self, account_id: str) -> str:
        import base64

        return base64.b64encode(await self.screenshot(account_id)).decode("ascii")

    async def login_start_background(
        self,
        account_id: str,
        service: str,
        headless: bool | None = None,
        profile: BrowserProfile | None = None,
    ) -> None:
        task = self._login_tasks.get(account_id)
        if task and not task.done():
            return
        task = asyncio.create_task(self.login(account_id, service, headless=headless, profile=profile))
        self._login_tasks[account_id] = task

    async def login_wait(self, account_id: str, timeout_s: int = 900) -> HealthReport:
        task = self._login_tasks.get(account_id)
        if not task:
            return HealthReport("error", "no login flow is running")
        try:
            return await asyncio.wait_for(task, timeout=timeout_s)
        except asyncio.TimeoutError:
            return HealthReport("needs_login", "login still pending")


def safe_remote_url(url: str) -> bool:
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False
