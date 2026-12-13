"""Server-side text-to-speech for voice calls (POST /api/tts and the /api/voice/ws stream).

Engines (TTS_PROVIDER = auto | groq | espeak | browser):

* "groq"    - Groq's hosted Orpheus voices (GROQ_API_KEY): canopylabs/orpheus-v1-english (voice GROQ_TTS_VOICE_EN,
              default "troy") and canopylabs/orpheus-arabic-saudi (GROQ_TTS_VOICE_AR, default "fahad"). The Groq
              organisation admin must accept the model terms once in the Groq console; until then Groq answers
              HTTP 400 "model_terms_required" and the next engine is used (the reason is shown in /api/health).
* "espeak"  - local espeak-ng binary (robotic but offline; handy on servers / CI).
* "browser" - no server audio: the UI speaks the text with the browser's speechSynthesis (ar / en voice).
* "auto"    - groq -> espeak -> browser, skipping engines that are not available.

Text is synthesised sentence by sentence so the first audio is ready while the LLM is still writing.
Nothing is stored. The API key is never logged or returned.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading

import httpx

GROQ_TTS_MODELS = {"en": "canopylabs/orpheus-v1-english", "ar": "canopylabs/orpheus-arabic-saudi"}
GROQ_TTS_VOICES = {"en": "troy", "ar": "fahad"}
MAX_CHARS = 200  # Orpheus input limit per request

_lock = threading.Lock()
_groq_disabled: dict[str, str] = {}  # lang -> reason (e.g. model_terms_required), remembered for the process
TRANSPORT: httpx.BaseTransport | None = None  # tests inject an httpx.MockTransport


class TTSUnavailable(RuntimeError):
    """No server-side engine could speak this text: the browser should use speechSynthesis."""


def _choice() -> str:
    return (os.environ.get("TTS_PROVIDER") or "auto").strip().lower()


def _espeak() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


def engines(lang: str) -> list[str]:
    c = _choice()
    if c in ("browser", "none", "off"):
        return []
    out = []
    if c in ("auto", "groq") and os.environ.get("GROQ_API_KEY") and lang not in _groq_disabled:
        out.append("groq")
    if c in ("auto", "espeak") and _espeak():
        out.append("espeak")
    return out


def status() -> dict:
    return {"provider": _choice(), "engines": {"ar": engines("ar") or ["browser"], "en": engines("en") or ["browser"]},
            "groq_models": GROQ_TTS_MODELS, "groq_disabled": dict(_groq_disabled), "browser_fallback": True}


_MD = re.compile(r"[【〔［]\s*\d+[^】〕］]*[】〕］]|(?m:^\s*[-–•]\s+)|\[\d+\]|\*\*|__|[#>*•\x60]|https?://\S+")


def speakable(text: str) -> str:
    """Strip citations [1], markdown and URLs so they are not read aloud."""
    return re.sub(r"\s+", " ", _MD.sub(" ", text or "")).strip()


_SENT_END = re.compile(r"[.!?؟…]+\s+|[:;؛]\s+|\n+")


def split_sentences(buffer: str, final: bool = False, min_len: int = 12) -> tuple[list[str], str]:
    """Split streamed text into speakable sentences. Returns (complete sentences, remainder still being written)."""
    out, start = [], 0
    for m in _SENT_END.finditer(buffer):
        piece = buffer[start:m.end()].strip()
        if len(speakable(piece)) >= min_len:
            out.append(piece)
            start = m.end()
    rest = buffer[start:]
    if final and speakable(rest):
        out.append(rest.strip())
        rest = ""
    final_out = []
    for s in out:  # keep every chunk within the TTS input limit
        while len(s) > MAX_CHARS:
            cut = s.rfind(" ", 0, MAX_CHARS)
            cut = cut if cut > 40 else MAX_CHARS
            final_out.append(s[:cut].strip())
            s = s[cut:].strip()
        if s:
            final_out.append(s)
    return final_out, rest


def _groq(text: str, lang: str) -> bytes:
    base = (os.environ.get("GROQ_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")
    model = os.environ.get("GROQ_TTS_MODEL_" + lang.upper()) or GROQ_TTS_MODELS[lang]
    voice = os.environ.get("GROQ_TTS_VOICE_" + lang.upper()) or GROQ_TTS_VOICES[lang]
    with httpx.Client(timeout=30, transport=TRANSPORT) as c:
        r = c.post(base + "/audio/speech", headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]},
                   json={"model": model, "voice": voice, "input": text[:MAX_CHARS], "response_format": "wav"})
    if r.status_code != 200:
        code = ""
        try:
            code = (r.json().get("error") or {}).get("code") or ""
        except ValueError:
            pass
        if r.status_code in (400, 401, 403, 404):  # a config problem (terms, model, key): stop retrying it
            with _lock:
                _groq_disabled[lang] = code or ("HTTP %d" % r.status_code)
        raise TTSUnavailable("groq HTTP %d %s" % (r.status_code, code))
    return r.content


def _espeak_wav(text: str, lang: str) -> bytes:
    exe = _espeak()
    if not exe:
        raise TTSUnavailable("espeak-ng not installed")
    voice = "ar" if lang == "ar" else "en-us"
    p = subprocess.run([exe, "-v", voice, "-s", "165", "--stdout", "--stdin"], input=text.encode("utf-8"),
                       capture_output=True, timeout=30)  # stdin: text starting with "-" is never read as an option
    if p.returncode != 0 or not p.stdout:
        raise TTSUnavailable("espeak-ng failed")
    return p.stdout


def synthesize(text: str, lang: str) -> dict:
    """-> {"engine", "model", "format": "wav", "audio": bytes}; raises TTSUnavailable (use the browser voice)."""
    lang = "ar" if lang == "ar" else "en"
    text = speakable(text)
    if not text:
        raise TTSUnavailable("nothing to say")
    errors = []
    for engine in engines(lang):
        try:
            if engine == "groq":
                model = os.environ.get("GROQ_TTS_MODEL_" + lang.upper()) or GROQ_TTS_MODELS[lang]
                return {"engine": "groq", "model": model, "format": "wav", "audio": _groq(text, lang)}
            return {"engine": "espeak", "model": "espeak-ng", "format": "wav", "audio": _espeak_wav(text, lang)}
        except (TTSUnavailable, httpx.HTTPError, subprocess.SubprocessError, OSError) as exc:
            errors.append("%s: %s" % (engine, exc if isinstance(exc, TTSUnavailable) else type(exc).__name__))
    raise TTSUnavailable("; ".join(errors) or "no server TTS engine configured")
