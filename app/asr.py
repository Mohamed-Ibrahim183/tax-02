"""Server-side speech-to-text (Whisper) for POST /api/asr.

Providers (ASR_PROVIDER = auto | groq | faster-whisper | openai | none):

* "groq" - Groq's hosted Whisper (GROQ_API_KEY from .env, GROQ_BASE_URL, ASR_GROQ_MODEL default
  "whisper-large-v3-turbo"; use "whisper-large-v3" for the best Arabic accuracy). Fast, Arabic + English.

* "faster-whisper" - local, sovereign Whisper inference on CPU/GPU (pip install -r requirements-ml.txt).
  Model: ASR_MODEL (default "tiny"; use "small"/"medium" for better Egyptian-Arabic accuracy),
  ASR_DEVICE (default "cpu"), ASR_COMPUTE_TYPE (default "int8"). The model is downloaded once
  from the Hugging Face hub and then cached (or point ASR_MODEL to a local CTranslate2 folder).
* "openai" - any OpenAI-compatible /v1/audio/transcriptions endpoint (OPENAI_API_KEY,
  optional ASR_BASE_URL / OPENAI_BASE_URL, ASR_OPENAI_MODEL default "whisper-1").
* "auto" (default) - Groq when GROQ_API_KEY is set, else faster-whisper when installed, else OpenAI
  when OPENAI_API_KEY is set.

If nothing is configured, ASRNotConfigured is raised and the API answers HTTP 503 with an
actionable setup message. Audio is processed in memory / a temp file that is deleted right away;
nothing is stored, and the transcript is PII-masked by the API before it is returned.
"""
from __future__ import annotations

import importlib.util
import os
import re
import tempfile
import threading
from pathlib import Path

SUPPORTED_EXTENSIONS = (".webm", ".wav", ".mp3", ".m4a", ".ogg", ".oga", ".mp4", ".mpeg", ".flac")
_ARABIC_LETTER = re.compile(r"[\u0621-\u063A\u0641-\u064A]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")
_EGYPTIAN_CALL_PROMPT = "مكالمة باللهجة المصرية عن التيسيرات الضريبية. اكتب الكلام كما قيل، بما فيه الأرقام والمصطلحات بالإنجليزية."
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
    if choice == "groq":
        return "groq" if os.environ.get("GROQ_API_KEY") else "none"
    if choice in ("faster-whisper", "local", "whisper"):
        return "faster-whisper" if _faster_whisper_installed() else "none"
    if os.environ.get("GROQ_API_KEY"):
        return "groq"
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
                      else os.environ.get("ASR_OPENAI_MODEL", "whisper-1") if p == "openai"
                      else groq_model() if p == "groq" else None),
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


def groq_model() -> str:
    return os.environ.get("ASR_GROQ_MODEL") or "whisper-large-v3-turbo"


def _transcribe_groq(audio: bytes, filename: str, lang: str, *, model: str | None = None,
                     prompt: str | None = None, timeout: float = 60) -> dict:
    import httpx

    base = (os.environ.get("GROQ_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")
    model = model or groq_model()
    data = {"model": model, "response_format": "verbose_json", "temperature": "0"}
    if lang in ("ar", "en"):
        data["language"] = lang
    if prompt:
        data["prompt"] = prompt
    try:
        r = httpx.post(base + "/audio/transcriptions", data=data,
                       files={"file": (os.path.basename(filename or "audio.webm"), audio)},
                       headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]}, timeout=timeout)
        r.raise_for_status()
        j = r.json()
    except httpx.HTTPStatusError as exc:  # never echo the request (it carries the key header)
        raise ASRError("Groq Whisper transcription failed: HTTP %d" % exc.response.status_code) from None
    except Exception as exc:
        raise ASRError("Groq Whisper transcription failed: %s" % type(exc).__name__) from None
    language = (j.get("language") or lang or "").lower()
    language = {"arabic": "ar", "english": "en"}.get(language, language)
    result = {"text": (j.get("text") or "").strip(), "language": language, "provider": "groq", "model": model,
              "duration": j.get("duration")}
    segments = [segment for segment in (j.get("segments") or []) if (segment.get("text") or "").strip()]
    # These are Whisper diagnostics. A reliable segment keeps the utterance eligible.
    # A language-pinned retry can produce plausible Arabic even on noise, so require stronger evidence of speech.
    no_speech_limit = 0.5 if prompt else 0.65
    if segments and all((segment.get("avg_logprob") is not None and segment["avg_logprob"] <= -0.62)
                        or (segment.get("no_speech_prob") or 0) >= no_speech_limit for segment in segments):
        result["unclear"] = True
    return result


def transcribe_detailed(audio: bytes, filename: str = "audio.webm", lang: str = "ar") -> dict:
    if not audio:
        raise ASRError("Empty audio upload")
    p = provider()
    if p == "groq":
        return _transcribe_groq(audio, filename, lang)
    if p == "faster-whisper":
        return _transcribe_local(audio, filename, lang)
    if p == "openai":
        return _transcribe_openai(audio, filename, lang)
    raise ASRNotConfigured(SETUP_HINT)


def _usable_groq_transcript(result: dict) -> bool:
    # Numbers can be complete answers to a follow-up during a call.
    text = result["text"]
    return (not result.get("unclear") and result.get("language") in (None, "", "auto", "ar", "en")
            and bool(_ARABIC_LETTER.search(text) or _LATIN_LETTER.search(text) or any(char.isdecimal() for char in text)))


def transcribe_voice(audio: bytes, filename: str, lang: str, *, language_hint: str) -> dict:
    """Keep Auto multilingual and give doubtful speech one bounded retry."""
    result = transcribe_detailed(audio, filename, lang)
    if result.get("provider") != "groq" or _usable_groq_transcript(result):
        return result
    text, detected = result["text"], result.get("language")
    might_be_arabic = lang == "ar" or (lang == "auto" and (language_hint == "ar" or detected == "ar"))
    retry_lang = None
    if lang in ("auto", "en") and detected == "en" and _LATIN_LETTER.search(text):
        retry_lang = lang  # A short English greeting can have a low score while being transcribed correctly.
    elif might_be_arabic and any(char.isalpha() for char in text):
        retry_lang = "ar"
    if retry_lang:
        prompt = _EGYPTIAN_CALL_PROMPT if retry_lang == "ar" else None
        try:
            retry = _transcribe_groq(audio, filename, retry_lang, model="whisper-large-v3", prompt=prompt, timeout=8)
        except ASRError:
            pass  # Recognition already failed. Keep the call open and let the user repeat.
        else:
            if _usable_groq_transcript(retry) and (retry_lang != "ar" or _ARABIC_LETTER.search(retry["text"])):
                return retry
    return {**result, "text": ""}


def transcribe(audio: bytes, filename: str = "audio.webm", lang: str = "ar") -> str:
    """Return only the transcript text (backward-compatible helper)."""
    return transcribe_detailed(audio, filename, lang)["text"]
