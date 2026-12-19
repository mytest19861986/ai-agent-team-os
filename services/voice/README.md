# Voice (0.2.0)

`services/voice` is the minimal voice boundary: voice notes are stored locally
under `artifacts/voice/<project>/`, and transcription/synthesis only leaves the
host when an operator configures OpenAI-compatible endpoints
(`AITOS_VOICE_STT_URL`, `AITOS_VOICE_TTS_URL`).

Rules kept:

- raw audio never leaves the host without an explicit user action,
- transcripts are untrusted text (redacted, labeled `untrusted: true`),
- credentials come from settings, never from prompts or logs,
- the service remains optional and behind a small interface.

The chat page uses the browser Web Speech API (dictation + read-aloud) with
graceful degradation; it needs no server endpoint.

Pipecat (BSD-2-Clause) remains an optional separate pipeline for real-time voice;
it is not linked into the core. See ADR-0008.
