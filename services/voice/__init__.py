"""Voice notes: local storage + optional OpenAI-compatible STT/TTS endpoints.

Raw audio is stored under `artifacts/voice/<project>/` and never leaves the host
unless an operator configures `AITOS_VOICE_STT_URL` / `AITOS_VOICE_TTS_URL` and
the user explicitly triggers transcription/synthesis. Transcripts are untrusted
model output (redacted, labeled), not instructions. Pipecat remains an optional
separate pipeline; this service is the minimal usable boundary.
"""

from services.voice.service import VoiceService

__all__ = ["VoiceService"]
