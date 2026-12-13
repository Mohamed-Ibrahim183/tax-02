"""Server-side speech-to-text (Whisper) for POST /api/asr.

Providers (ASR_PROVIDER = auto | faster-whisper | openai | none):

* "faster-whisper" - local, sovereign Whisper inference on CPU/GPU (pip install -r requirements-ml.txt).
  Model: ASR_MODEL (default "tiny"; use "small"/"medium" for better Egyptian-Arabic accuracy),
  ASR_DEVICE (default "cpu"), ASR_COMPUTE_TYPE (default "int8"). The model is downloaded once
  from the Hugging Face hub and then cached (or point ASR_MODEL to a local CTranslate2 folder).
* "openai" - any OpenAI-compatible /v1/audio/transcriptions endpoint (OPENAI_API_KEY,
  optional ASR_BASE_URL / OPENAI_BASE_URL, ASR_OPENAI_MODEL default "whisper-1").
* "auto" (default) - faster-whisper when installed, else OpenAI when OPENAI_API_KEY is set.

If nothing is configured, ASRNotConfigured is raised and the API answers HTTP 503 with an
actionable setup message. Audio is processed in memory / a temp file that is deleted right away;
nothing is stored, and the transcript is PII-masked by the API before it is returned.
"""
from __future__ import annotations

import importlib.util
import os
import tempfile
import threading
from pathlib import Path

SUPPORTED_EXTENSIONS = (".webm", ".wav", ".mp3", ".m4a", ".ogg", ".oga", ".mp4", ".mpeg", ".flac")
SETUP_HINT = ("Server-side Whisper ASR is not configured. Either install local Whisper "
              "(pip install -r requirements-ml.txt, then optionally set ASR_MODEL=small) or set "
              "OPENAI_API_KEY (and ASR_PROVIDER=openai) for an OpenAI-compatible /audio/transcriptions API. "
              "Meanwhile the browser mic falls back to the Web Speech API.")


class ASRNotConfigured(RuntimeError):
    """No ASR backend is available (maps to HTTP 503)."""


class ASRError(RuntimeError):
    """The backend exists but transcription failed (bad audio, model download failed, API error)."""


def _faster_whisper_installed() -> bool:
    try:
        return importlib.util.find_spec("faster_whisper") is not None
    except (ImportError, ValueError):
        return False


def provider() -> str:
    """Resolve the active provider name: faster-whisper | openai | none."""
    choice = (os.environ.get("ASR_PROVIDER") or "auto").strip().lower()
    if os.environ.get("ASR_ENABLED") == "0":
        return "none"
    if choice in ("none", "off", "disabled"):
        return "none"
    if choice == "openai":
        return "openai" if os.environ.get("OPENAI_API_KEY") else "none"
    if choice in ("faster-whisper", "local", "whisper"):
        return "faster-whisper" if _faster_whisper_installed() else "none"
    if _faster_whisper_installed():
        return "faster-whisper"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return "none"


def is_enabled() -> bool:
    return provider() != "none"


def status() -> dict:
    p = provider()
    return {"enabled": p != "none", "provider": p,
            "model": (os.environ.get("ASR_MODEL", "tiny") if p == "faster-whisper"
                      else os.environ.get("ASR_OPENAI_MODEL", "whisper-1") if p == "openai" else None),
            "formats": list(SUPPORTED_EXTENSIONS)}


_model = None
_model_lock = threading.Lock()


def _load_local_model():
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel

            _model = WhisperModel(os.environ.get("ASR_MODEL", "tiny"), device=os.environ.get("ASR_DEVICE", "cpu"),
                                  compute_type=os.environ.get("ASR_COMPUTE_TYPE", "int8"))
        return _model


def _suffix(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    return ext if ext in SUPPORTED_EXTENSIONS else ".webm"


def _transcribe_local(audio: bytes, filename: str, lang: str) -> dict:
    try:
        model = _load_local_model()
    except Exception as exc:  # e.g. first-time model download without internet
        raise ASRError("Could not load the local Whisper model (%s). Pre-download it or set ASR_MODEL to a local path." % exc) from exc
    with tempfile.NamedTemporaryFile(suffix=_suffix(filename), delete=True) as tmp:
        tmp.write(audio)
        tmp.flush()
        try:
            segments, info = model.transcribe(tmp.name, language=lang if lang in ("ar", "en") else None,
                                              beam_size=1, temperature=0.0, vad_filter=False)
            text = " ".join(s.text.strip() for s in segments).strip()
        except Exception as exc:
            raise ASRError("Could not decode/transcribe the audio: %s" % exc) from exc
    return {"text": text, "language": getattr(info, "language", lang), "provider": "faster-whisper",
            "model": os.environ.get("ASR_MODEL", "tiny"), "duration": round(float(getattr(info, "duration", 0.0) or 0.0), 2)}


def _transcribe_openai(audio: bytes, filename: str, lang: str) -> dict:
    import httpx

    base = (os.environ.get("ASR_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("ASR_OPENAI_MODEL", "whisper-1")
    data = {"model": model}
    if lang in ("ar", "en"):
        data["language"] = lang
    try:
        r = httpx.post(base + "/audio/transcriptions", data=data,
                       files={"file": (os.path.basename(filename or "audio.webm"), audio)},
                       headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}, timeout=60)
        r.raise_for_status()
        text = (r.json().get("text") or "").strip()
    except Exception as exc:
        raise ASRError("Whisper API transcription failed: %s" % exc) from exc
    return {"text": text, "language": lang, "provider": "openai", "model": model, "duration": None}


def transcribe_detailed(audio: bytes, filename: str = "audio.webm", lang: str = "ar") -> dict:
    if not audio:
        raise ASRError("Empty audio upload")
    p = provider()
    if p == "faster-whisper":
        return _transcribe_local(audio, filename, lang)
    if p == "openai":
        return _transcribe_openai(audio, filename, lang)
    raise ASRNotConfigured(SETUP_HINT)


def transcribe(audio: bytes, filename: str = "audio.webm", lang: str = "ar") -> str:
    """Return only the transcript text (backward-compatible helper)."""
    return transcribe_detailed(audio, filename, lang)["text"]
