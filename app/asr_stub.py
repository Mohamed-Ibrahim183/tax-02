"""Speech-to-text (Whisper) adapter STUB.

MVP: the browser's Web Speech API does live dictation client-side.
Full version: audio is uploaded to POST /api/asr and transcribed server-side by a
self-hosted / sovereign Whisper model (better Egyptian-Arabic accuracy, works in every browser).
Wire it by implementing transcribe() (e.g. faster-whisper, or an OpenAI-compatible
/audio/transcriptions endpoint) and setting ASR_ENABLED=1.
"""
from __future__ import annotations

import os


class ASRNotConfigured(RuntimeError):
    pass


def is_enabled() -> bool:
    return os.environ.get("ASR_ENABLED") == "1"


def transcribe(audio: bytes, filename: str = "audio.webm", lang: str = "ar") -> str:
    """Return the transcript of the audio. Stub: always raises until implemented."""
    if not is_enabled():
        raise ASRNotConfigured(
            "Whisper ASR is a stub in the MVP. Use the browser mic button (Web Speech API) "
            "or implement app/asr_stub.py:transcribe and set ASR_ENABLED=1."
        )
    raise ASRNotConfigured("ASR_ENABLED=1 but transcribe() is not implemented yet.")
