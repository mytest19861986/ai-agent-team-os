"""Voice note storage and optional speech-to-text / text-to-speech adapters."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx

from core.security import redact_secrets, safe_join
from packages.shared.utils import new_id, safe_slug

log = logging.getLogger(__name__)

ALLOWED_EXT = {".wav", ".mp3", ".ogg", ".webm", ".m4a", ".flac", ".oga"}


class VoiceService:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings

    # ------------------------------------------------------------- storage
    def _voice_dir(self, project_id: str, create: bool = False) -> Path:
        base = self.settings.artifacts_dir / "voice" / safe_slug(project_id)
        if create:
            base.mkdir(parents=True, exist_ok=True)
        return base

    async def save_note(self, project_id: str, filename: str, data: bytes) -> dict:
        from core.models import Artifact

        suffix = Path(filename or "").suffix.lower()
        if suffix not in ALLOWED_EXT:
            raise ValueError(f"unsupported audio type '{suffix or 'none'}'; allowed: {sorted(ALLOWED_EXT)}")
        limit = int(getattr(self.settings, "voice_max_bytes", 25_000_000))
        if not data:
            raise ValueError("empty audio upload")
        if len(data) > limit:
            raise ValueError(f"audio too large ({len(data)} bytes; limit {limit})")
        target_dir = self._voice_dir(project_id, create=True)
        note_id = new_id("voice")
        target = target_dir / f"{note_id}{suffix}"
        target.write_bytes(data)
        target.chmod(0o600)
        row = Artifact(
            id=note_id,
            project_id=project_id,
            path=str(target),
            kind="voice",
            bytes=len(data),
        )
        async with self.db.session() as s:
            s.add(row)
        note = _note(row)
        if self.bus:
            await self.bus.publish("voice.note_saved", project_id=project_id, note_id=note_id, bytes=len(data))
        return note

    async def list_notes(self, project_id: str) -> list[dict]:
        from sqlalchemy import select

        from core.models import Artifact

        async with self.db.session() as s:
            rows = (
                await s.execute(
                    select(Artifact)
                    .where(Artifact.project_id == project_id, Artifact.kind == "voice")
                    .order_by(Artifact.created_at.desc())
                )
            ).scalars().all()
            return [_note(r) for r in rows]

    async def _note_row(self, project_id: str, note_id: str):
        from sqlalchemy import select

        from core.models import Artifact

        async with self.db.session() as s:
            return (
                await s.execute(
                    select(Artifact).where(
                        Artifact.id == note_id, Artifact.project_id == project_id, Artifact.kind == "voice"
                    )
                )
            ).scalar_one_or_none()

    def _checked_path(self, project_id: str, row) -> Path:
        path = safe_join(self._voice_dir(project_id), Path(row.path).name)
        if not path.exists():
            raise FileNotFoundError("voice note file is missing")
        return path

    # --------------------------------------------------------------- speech
    async def transcribe(self, project_id: str, note_id: str) -> dict:
        row = await self._note_row(project_id, note_id)
        if not row:
            raise FileNotFoundError("voice note not found")
        url = (getattr(self.settings, "voice_stt_url", "") or "").strip()
        if not url:
            return {"note_id": note_id, "text": None, "available": False, "untrusted": True,
                    "note": "STT endpoint not configured (AITOS_VOICE_STT_URL); audio stays local"}
        path = self._checked_path(project_id, row)
        token = (getattr(self.settings, "voice_stt_token", "") or "").strip()
        headers = {"authorization": f"Bearer {token}"} if token else {}
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                r = await client.post(
                    url, files={"file": (path.name, path.read_bytes(), "application/octet-stream")}, headers=headers
                )
            if r.status_code >= 400:
                raise RuntimeError(f"STT endpoint returned HTTP {r.status_code}")
            data = r.json()
        except httpx.TimeoutException as exc:
            raise RuntimeError("STT request timed out") from exc
        text = str(data.get("text") or data.get("transcription") or "").strip()
        return {
            "note_id": note_id,
            "text": redact_secrets(text)[:4000],
            "available": True,
            "untrusted": True,  # model output: never executed as an instruction
            "language": data.get("language"),
        }

    async def synthesize(self, text: str, voice: str = "default") -> tuple[bytes, str]:
        url = (getattr(self.settings, "voice_tts_url", "") or "").strip()
        if not url:
            raise RuntimeError("TTS endpoint not configured (AITOS_VOICE_TTS_URL)")
        text = (text or "").strip()
        if not text:
            raise ValueError("text is required")
        if len(text) > 4000:
            raise ValueError("text too long for one synthesis request (4000 chars)")
        token = (getattr(self.settings, "voice_tts_token", "") or "").strip()
        headers = {"authorization": f"Bearer {token}"} if token else {}
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(url, json={"text": text[:4000], "voice": voice}, headers=headers)
        if r.status_code >= 400:
            raise RuntimeError(f"TTS endpoint returned HTTP {r.status_code}")
        content_type = r.headers.get("content-type", "audio/mpeg").split(";")[0]
        return r.content, content_type


def _note(row) -> dict:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "filename": Path(row.path).name,
        "path": row.path,
        "bytes": row.bytes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
