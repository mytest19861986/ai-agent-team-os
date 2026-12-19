"""Voice notes: local storage, optional STT/TTS against local mock endpoints."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from apps.api.services import build_services
from core.config import Settings
from tests.helpers import seed_project

GOAL = "Build a tiny todo API with tests and a README; keep the scope small."


class _SpeechMock(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        body = self.rfile.read(length)
        if self.path == "/stt":
            data = json.dumps({"text": "mock transcript sk-1234567890abcdef", "language": "fa"})
            self._send(200, data.encode(), "application/json")
        elif self.path == "/tts":
            req = json.loads(body or b"{}")
            audio = b"RIFF" + req.get("text", "")[:16].encode()
            self._send(200, audio, "audio/wav")
        else:
            self._send(404, b"{}", "application/json")

    def _send(self, code, payload, ctype):
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture()
def speech():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _SpeechMock)
    port = server.server_address[1]
    import threading

    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


@pytest.mark.asyncio
async def test_voice_note_storage_and_unconfigured_stt(tmp_path) -> None:
    services = await build_services(Settings(data_dir=tmp_path / "data"))
    try:
        seeded = await seed_project(services, goal=GOAL)
        pid = seeded["project"]["id"]
        note = await services.voice.save_note(pid, "memo.webm", b"RIFF-webm-bytes")
        assert note["bytes"] == 15 and note["filename"].endswith(".webm")
        assert Path(note["path"]).exists()
        listed = await services.voice.list_notes(pid)
        assert listed[0]["id"] == note["id"]

        result = await services.voice.transcribe(pid, note["id"])
        assert result["available"] is False and result["text"] is None
        with pytest.raises(ValueError):
            await services.voice.save_note(pid, "evil.exe", b"MZ")
        with pytest.raises(RuntimeError, match="not configured"):
            await services.voice.synthesize("hello")
    finally:
        await services.aclose()


@pytest.mark.asyncio
async def test_voice_stt_tts_against_local_mock(tmp_path, speech) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    services = await build_services(settings)
    try:
        services.settings.voice_stt_url = speech + "/stt"
        services.settings.voice_stt_token = "test-token"
        services.settings.voice_tts_url = speech + "/tts"
        seeded = await seed_project(services, goal=GOAL)
        pid = seeded["project"]["id"]
        note = await services.voice.save_note(pid, "memo.wav", b"RIFF-wave")

        transcript = await services.voice.transcribe(pid, note["id"])
        assert transcript["available"] is True and transcript["untrusted"] is True
        assert "mock transcript" in transcript["text"]
        assert "sk-1234567890abcdef" not in transcript["text"]  # secrets redacted

        audio, ctype = await services.voice.synthesize("سلام")
        assert audio.startswith(b"RIFF") and ctype == "audio/wav"
        with pytest.raises(ValueError):
            await services.voice.synthesize("   ")
    finally:
        await services.aclose()
