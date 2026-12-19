"""Provider adapters against local mock HTTP servers (no live accounts needed).

These tests exercise the REAL adapter HTTP code (OpenAI-compatible, Anthropic,
Gemini, Ollama) end-to-end over HTTP. The servers are local mocks, so a pass
here proves the request/response parsing path, never that a live provider key
works. That distinction is also what the UI and test report state.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from apps.api.services import build_services
from core.config import Settings
from core.models import ProviderAccount, ProviderKind
from packages.shared.utils import utcnow


class _ProviderMock(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/v1/models":
            self._json(200, {"data": [{"id": "mock-model"}]})
        elif self.path == "/api/tags":
            self._json(200, {"models": [{"name": "mock-llm"}]})
        else:
            self._json(404, {"error": "unknown path"})

    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        body = self.rfile.read(length)
        if self.path == "/v1/chat/completions":
            req = json.loads(body or b"{}")
            prompt = str((req.get("messages") or [{}])[0].get("content", ""))
            if "AITOS_OK" in prompt:
                text = "AITOS_OK"
            elif "PONG" in prompt:
                text = "PONG"
            else:
                text = "mock openai reply"
            self._json(200, {"id": "chatcmpl-mock", "choices": [{"message": {"content": text}}]})
        elif self.path == "/v1/messages":
            self._json(200, {"content": [{"type": "text", "text": "mock anthropic reply"}]})
        elif self.path.endswith(":generateContent"):
            self._json(200, {"candidates": [{"content": {"parts": [{"text": "mock gemini reply"}]}}]})
        elif self.path == "/api/chat":
            self._json(200, {"message": {"content": "mock ollama reply"}})
        else:
            self._json(404, {"error": "unknown path"})

    def _json(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture()
def provider_mock():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ProviderMock)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


async def _add_account(services, *, service: str, kind: ProviderKind, config: dict, key: str) -> str:
    from packages.shared.utils import new_id

    account_id = new_id("prov")
    async with services.db.session() as s:
        s.add(
            ProviderAccount(
                id=account_id,
                service=service,
                label=f"mock {service}",
                kind=kind,
                config=config,
                secret_enc=services.crypto.encrypt(key),
                enabled=True,
            )
        )
    return account_id


async def _send(services, account_id: str, prompt: str):
    return await services.router.call(
        agent=SimpleNamespace(id="agent_mock", account_id=account_id, model=""),
        project=SimpleNamespace(id="prj_mock", created_at=utcnow(), usage={}, budget={}),
        prompt=prompt,
        phase="TEST",
    )


@pytest.mark.asyncio
async def test_openai_anthropic_gemini_ollama_http_paths(tmp_path, provider_mock) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data", browser_min_interval_ms=0))
    try:
        cases = [
            ("openai", ProviderKind.api, {"base_url": provider_mock + "/v1", "model": "mock-model"}, "mock openai reply"),
            ("anthropic", ProviderKind.api, {"base_url": provider_mock + "/v1", "model": "mock-model"}, "mock anthropic reply"),
            ("gemini", ProviderKind.api, {"base_url": provider_mock + "/v1", "model": "mock-model"}, "mock gemini reply"),
            ("ollama", ProviderKind.ollama, {"base_url": provider_mock, "model": "mock-llm"}, "mock ollama reply"),
        ]
        for service, kind, config, expected in cases:
            account_id = await _add_account(services, service=service, kind=kind, config=config, key="test-key")
            report = await services.router.health_check(account_id)
            assert report.state == "ok", f"{service}: {report.detail}"
            result = await _send(services, account_id, f"ping {service}")
            assert result.ok, f"{service}: {result.error}"
            assert expected in result.text
            assert result.simulated is False  # real adapter path, mock server, no fake success

        # Bifrost/LiteLLM-style gateways ride the same OpenAI-compatible path via base_url
        gateway = await _add_account(
            services, service="openai", kind=ProviderKind.api,
            config={"base_url": provider_mock + "/v1", "model": "mock-model"}, key="gateway-key",
        )
        assert (await _send(services, gateway, "ping gateway")).ok

        # calls were recorded with the real provider service name
        listed = await services.traces.project_events("prj_mock")
        assert {e["name"].split("/")[0] for e in listed if e["kind"] == "provider_call"} >= {"openai", "anthropic", "gemini", "ollama"}
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_evaluation_against_mock_openai_is_not_marked_simulated(tmp_path, provider_mock) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data", browser_min_interval_ms=0))
    try:
        account_id = await _add_account(
            services, service="openai", kind=ProviderKind.api,
            config={"base_url": provider_mock + "/v1", "model": "mock-model"}, key="test-key",
        )
        run = await services.evaluation.run(account_id=account_id, suite="smoke")
        assert run["total"] == 2 and run["passed"] == 2
        assert run["simulated"] is False
        assert run["service"] == "openai"
    finally:
        await services.aclose()
