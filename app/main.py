"""FastAPI application: web UI + REST API for the TAX-02 bilingual tax facilitation assistant."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os
import re
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

log = logging.getLogger("tax02")
ROOT = Path(__file__).resolve().parent.parent
if os.environ.get("TAX_AI_DOTENV", "1") == "1":  # .env settings (GROQ_*, LLM_PROVIDER, tokens); real env vars win
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:  # python-dotenv is in requirements.txt; tolerate a bare install
        pass

from . import analytics, asr, auth, crm_handoff_stub, ingest, ocr, tts  # noqa: E402
from .llm_adapter import get_adapter  # noqa: E402
from .models import FacilitationPackage, parse_date  # noqa: E402
from .official import load_corpus  # noqa: E402
from .privacy import mask_pii  # noqa: E402
from .rag import DEFAULT_FOLLOW_UPS, DISCLAIMER, Assistant, detect_lang, tokenize  # noqa: E402
from .store import Store  # noqa: E402

DB_PATH = os.environ.get("TAX_AI_DB", str(ROOT / "data" / "tax02.db"))
SEED_PATH = ROOT / "data" / "tax_packages.json"
OFFICIAL_CORPUS = Path(os.environ.get("TAX_AI_OFFICIAL_CORPUS", str(ROOT / "data" / "official_corpus.json")))
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_AUDIO_BYTES = 25 * 1024 * 1024
_REDACTED = re.compile(r"\[[A-Z_]+_REDACTED\]")

store = Store(DB_PATH)
store.seed_from_json(SEED_PATH)
OFFICIAL_LOADED = load_corpus(store, OFFICIAL_CORPUS) if os.environ.get("TAX_AI_LOAD_OFFICIAL", "1") == "1" else 0
assistant = Assistant(store, get_adapter())  # embeds every passage (startup indexing) for hybrid retrieval

app = FastAPI(title="TAX-02 Tax Facilitation AI Assistant",
              description="Bilingual (AR/EN) grounded assistant for Egyptian tax facilitation packages — "
                          "ITIDA Impact Hackathon 2026, Track TAX-02. Starter sample data, advisory only.",
              version="1.0.0")
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")


# ---------------------------------------------------------------- schemas
class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: Literal["external", "internal"] = "external"
    lang: Literal["auto", "ar", "en"] = "auto"
    history: list[HistoryItem] | None = None
    session_id: str | None = None


class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    lang: Literal["auto", "ar", "en"] = "auto"
    mode: Literal["external", "internal"] = "external"
    history: list[HistoryItem] | None = Field(default=None, max_length=40)
    session_id: str | None = None


class UrlIngestIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    title: str = Field(default="", max_length=200)
    effective_date: str | None = None
    expiry_date: str | None = None


_SLUG = re.compile(r"^[a-z0-9][a-z0-9_:-]{0,47}$")


class TrackIn(BaseModel):
    event: Literal["page_view", "tab_view", "role_switch", "mode_switch", "lang_switch", "chat_mode"]
    target: str = Field(min_length=1, max_length=48)
    role: Literal["customer", "admin", "superadmin"] = "customer"
    session_id: str | None = Field(default=None, max_length=64)

    @field_validator("target")
    @classmethod
    def _target(cls, v: str) -> str:
        v = v.strip().lower()
        if not _SLUG.match(v):
            raise ValueError("target must be a short slug (letters, digits, _ : -)")
        return v


class KnowledgeIn(BaseModel):
    id: str | None = None
    category: str = "custom"
    title_ar: str = ""
    title_en: str = ""
    source_reference_ar: str = ""
    source_reference_en: str = ""
    source_url: str = ""
    effective_date: str
    expiry_date: str | None = None
    summary_ar: str = ""
    summary_en: str = ""
    details_ar: str = ""
    details_en: str = ""
    keywords_ar: list[str] | str = Field(default_factory=list)
    keywords_en: list[str] | str = Field(default_factory=list)
    follow_ups_ar: list[str] | str = Field(default_factory=list)
    follow_ups_en: list[str] | str = Field(default_factory=list)

    @field_validator("effective_date")
    @classmethod
    def _eff(cls, v: str) -> str:
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError("effective_date must be YYYY-MM-DD") from exc
        return v

    @field_validator("expiry_date")
    @classmethod
    def _exp(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError("expiry_date must be YYYY-MM-DD or null") from exc
        return v


def _as_list(value: list[str] | str) -> list[str]:
    if isinstance(value, str):
        value = re.split(r"[,\n،;؛]", value)
    return [x.strip() for x in value if x and x.strip()]


# ---------------------------------------------------------------- chat core
def _blank_response(lang: str, mode: str, answer: str) -> dict:
    return {"lang": lang, "mode": mode, "answer": answer, "disclaimer": DISCLAIMER[lang], "disclaimer_i18n": DISCLAIMER,
            "sample_data_note": "", "llm_used": False, "model": None, "llm_provider": None, "answered_by": "privacy-guard",
            "llm_fallback_reason": "pii_only_message", "confidence": 0.0, "topic_id": None, "matched": [], "citations": [],
            "evidence": [], "is_expired": False, "is_expiring_soon": False, "expiry_warning": None,
            "expiry_warning_i18n": None, "follow_ups": DEFAULT_FOLLOW_UPS[lang][:3], "escalate": False,
            "escalation_reason": None, "escalation_summary": None, "clarifying_question": None, "structured": None}


_HAS_WORD = re.compile(r"\w")


def run_chat(message: str, mode: str, lang: str, history: list[dict] | None, session_id: str | None,
             query_override: str | None = None, extra_pii=None, channel: str = "qa", voice: bool = False,
             on_delta=None) -> dict:
    """The single chat path (text UI, voice calls, /api/ai-chat alias): PII masking -> RAG retrieval ->
    Groq LLM answer with citations and the model name (template answer, labelled as fallback, if the LLM fails)."""
    pii = mask_pii(message)
    if extra_pii is not None and extra_pii.detected:
        pii.detected = True
        pii.count += extra_pii.count
        pii.types = sorted(set(pii.types) | set(extra_pii.types))
        pii.reminder_ar, pii.reminder_en = extra_pii.reminder_ar, extra_pii.reminder_en
    masked = pii.text
    resolved_lang = lang if lang in ("ar", "en") else detect_lang(_REDACTED.sub(" ", masked))
    session = store.ensure_session(session_id, resolved_lang, mode)

    if history is None:
        hist = [{"role": t.role, "content": t.content} for t in store.get_turns(session.id, 12)]
    else:
        hist = [{"role": h["role"], "content": mask_pii(h["content"]).text} for h in history]

    query = _REDACTED.sub(" ", query_override if query_override is not None else masked).strip()
    if not _HAS_WORD.search(query):
        # Nothing but personal identifiers (or punctuation): remind about privacy, do not escalate.
        # (Greetings and stopword-only messages such as "hi" / "مرحبا" are NOT blocked here any more:
        # they go to the assistant, which lets the LLM reply.)
        text = ("لم أستلم سؤالًا واضحًا. يرجى كتابة سؤالك عن التيسيرات الضريبية دون إرسال أرقام قومية أو أرقام تسجيل ضريبي."
                if resolved_lang == "ar" else
                "I did not receive a clear question. Please ask about tax facilitations without sharing national IDs or tax registration numbers.")
        resp = _blank_response(resolved_lang, mode, text)
    else:
        resp = assistant.answer(query, mode=mode, lang=resolved_lang, history=hist, session_id=session.id,
                                conversational=True, voice=voice, on_delta=on_delta)

    store.new_turn(session.id, "user", masked, resolved_lang)
    store.new_turn(session.id, "assistant", resp["answer"], resolved_lang,
                   [m["id"] for m in resp["matched"]], resp["escalate"])

    resp["ticket"] = None
    if resp["escalate"]:
        ticket = store.create_ticket(session_id=session.id, reason=resp["escalation_reason"], lang=resolved_lang,
                                     mode=mode, question=masked, summary=resp["escalation_summary"])
        resp["ticket"] = ticket.to_dict()
    if tokenize(query):
        store.new_event(session_id=session.id, lang=resolved_lang, mode=mode, topic_id=resp["topic_id"],
                        question=masked, escalated=resp["escalate"], expired_hit=resp["is_expired"], channel=channel)
    resp["pii"] = pii.as_dict()
    resp["masked_message"] = masked  # lets the UI replace the user's bubble with the PII-masked text
    resp["session_id"] = session.id
    resp["channel"] = channel
    return resp


# ---------------------------------------------------------------- routes
@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(ROOT / "static" / "favicon.svg", media_type="image/svg+xml")


@app.get("/embed.js", include_in_schema=False)
def embed_js() -> FileResponse:
    return FileResponse(ROOT / "static" / "embed.js", media_type="application/javascript")


@app.get("/api/health")
def health() -> dict:
    pkgs = store.list_packages()
    info = assistant.retrieval_info()
    return {"status": "ok", "packages": len(pkgs), "official_documents": sum(1 for p in pkgs if p.source == "official"),
            "llm": assistant.adapter.name, "llm_status": assistant.adapter.status(), "auth": auth.status(), "database": "sqlite", "today": date.today().isoformat(),
            "retrieval_backend": info["retrieval_backend"], "embedding_provider": info["embedding_provider"],
            "retrieval": info, "asr_enabled": asr.is_enabled(), "asr": asr.status(), "ocr": ocr.status(),
            "tts": tts.status(), "voice_call": {"websocket": "/api/voice/ws", "websocket_supported": ws_supported(),
                                                "http_fallback": "/api/voice/turn", "asr_enabled": asr.is_enabled()}}


@app.get("/api/search")
def search(q: str, k: int = 5) -> dict:
    """Retrieval debug view for judges: hybrid scores (dense cosine + BM25) per entry. Query is PII-masked."""
    masked = _REDACTED.sub(" ", mask_pii(q).text)
    assistant._ensure_fresh()
    hits, best_cov = assistant.retrieve(masked)
    return {"query": masked, "retrieval": assistant.retrieval_info(), "best_coverage": round(best_cov, 3),
            "hits": [{"id": h.pkg.id, "title_ar": h.pkg.title_ar, "title_en": h.pkg.title_en, "source": h.pkg.source,
                      "score": round(h.score, 3), "bm25": round(h.lexical, 3), "dense": round(h.dense, 3),
                      "coverage": round(h.coverage, 3)} for h in hits[:max(1, min(k, 20))]]}


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict:
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty")
    history = [h.model_dump() for h in req.history] if req.history is not None else None
    return run_chat(req.message, req.mode, req.lang, history, req.session_id)


@app.post("/api/ai-chat")
def ai_chat(req: AIChatRequest) -> dict:
    """Deprecated alias of /api/chat (the separate "Chat with AI" tab was merged into the Assistant tab).
    Same pipeline: retrieval -> LLM with history -> cited answer naming the model; counted as channel ai_chat."""
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty")
    history = [h.model_dump() for h in req.history] if req.history is not None else None
    return run_chat(req.message, req.mode, req.lang, history, req.session_id, channel="ai_chat")


@app.get("/api/roles")
def roles_info() -> dict:
    return auth.status()


@app.get("/api/auth/check")
def auth_check(role: Literal["admin", "superadmin"] = "admin", x_role_token: str | None = Header(default=None)) -> dict:
    granted = auth.role_for_token(x_role_token)
    ok = granted == "superadmin" or (role == "admin" and granted == "admin")
    if not ok:
        raise HTTPException(status_code=401 if not x_role_token else 403, detail="Invalid token for role %s" % role)
    return {"ok": True, "role": role, "granted": granted, "dev_mode": auth.dev_mode()}


@app.post("/api/track", status_code=204)
def track(ev: TrackIn) -> None:
    """Navigation trends (page/tab views, role switches). Stores slugs only: no PII, no free text."""
    store.add_nav_event(session_id=ev.session_id, role=ev.role, event=ev.event, target=ev.target)


UPLOAD_TYPES = (".txt", ".pdf") + ocr.IMAGE_EXTENSIONS


def _extract_text(filename: str, data: bytes) -> tuple[str, str]:
    """Return (text, method): plain-text | text-layer | ocr (scanned PDFs and images, ara+eng)."""
    if not (filename or "").lower().endswith(UPLOAD_TYPES):
        raise HTTPException(status_code=415, detail="Supported files: .txt, .pdf, .png, .jpg, .jpeg, .webp, .tif, .tiff, .bmp")
    try:
        return ocr.extract_document(filename, data)
    except ocr.OCRUnavailable as exc:
        raise HTTPException(status_code=501, detail="OCR unavailable: %s" % exc) from exc
    except ocr.ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/chat/upload")
async def chat_upload(file: UploadFile = File(...), question: str = Form(""), mode: str = Form("external"),
                      lang: str = Form("auto"), session_id: str | None = Form(None)) -> dict:
    if mode not in ("external", "internal") or lang not in ("auto", "ar", "en"):
        raise HTTPException(status_code=422, detail="invalid mode or lang")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File larger than 5 MB")
    text, method = _extract_text(file.filename or "", data)
    text = text.strip()
    doc_pii = mask_pii(text)
    doc_text = doc_pii.text
    if not question.strip() and not doc_text:
        raise HTTPException(status_code=422, detail="No question and no extractable text was found in the file (OCR found no readable text)")
    q_masked = mask_pii(question).text
    query = q_masked if len(tokenize(_REDACTED.sub(" ", q_masked))) >= 2 else (q_masked + " " + doc_text[:800]).strip()
    shown = (q_masked or "(document)") + " [attached: %s]" % (file.filename or "file")
    resp = run_chat(shown, mode, lang, None, session_id, query_override=query, extra_pii=doc_pii)
    resp["attachment"] = {"filename": file.filename, "chars": len(text), "preview": doc_text[:300],
                          "pii_in_document": doc_pii.detected, "extraction": method}
    return resp


@app.post("/api/asr")
async def asr_transcribe(file: UploadFile = File(...), lang: str = Form("auto")) -> dict:
    """Server-side Whisper transcription of a recorded / uploaded audio clip. The transcript is PII-masked."""
    data = await file.read()
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio larger than 25 MB")
    try:
        result = await run_in_threadpool(asr.transcribe_detailed, data, file.filename or "audio.webm", lang)
    except asr.ASRNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"error": "asr_not_configured", "message": str(exc),
                                                     "fallback": "browser Web Speech API"}) from exc
    except asr.ASRError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    pii = mask_pii(result["text"])
    return {**result, "text": pii.text, "pii": pii.as_dict()}


class TTSIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: Literal["ar", "en"] = "ar"


@app.post("/api/tts")
def tts_speak(body: TTSIn) -> Response:
    """Speak one sentence (WAV). 503 + {"fallback": "browser"} when no server voice is available."""
    try:
        out = tts.synthesize(body.text, body.lang)
    except tts.TTSUnavailable as exc:
        raise HTTPException(status_code=503, detail={"error": "tts_unavailable", "message": str(exc),
                                                     "fallback": "browser speechSynthesis"}) from exc
    return Response(out["audio"], media_type="audio/wav", headers={"X-TTS-Engine": out["engine"], "X-TTS-Model": out["model"]})


# ---------------------------------------------------------------- real-time voice call (WebSocket)
def ws_supported() -> bool:
    """True when the ASGI server has a WebSocket implementation (uvicorn needs 'websockets' or 'wsproto';
    without one the browser's upgrade request gets a 404 and the call closes at once)."""
    import importlib.util
    return any(importlib.util.find_spec(m) is not None for m in ("websockets", "wsproto"))


_AUDIO_EXT = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/wav": "wav", "audio/x-wav": "wav",
              "audio/mpeg": "mp3"}


@app.websocket("/api/voice/ws")
async def voice_ws(ws: WebSocket) -> None:
    """Real-time voice conversation.

    client -> {"type":"start","lang":"auto|ar|en","mode":"external|internal","session_id":..,"mime":"audio/webm"}
              binary audio frames (MediaRecorder chunks of the current utterance, streamed while the user speaks)
              {"type":"end"}  (end of utterance: VAD silence or push-to-talk release)   |  {"type":"text","text":..}
    server -> ready, transcribing, transcript, delta (LLM tokens), audio (base64 WAV per sentence, in order) or
              speak (browser speechSynthesis fallback), answer (the full /api/chat response), turn_end (+timings), error
    Same pipeline as /api/chat: Groq Whisper -> PII masking -> RAG -> Groq LLM (streamed) -> sentence TTS."""
    await ws.accept()
    cfg = {"lang": "auto", "mode": "external", "session_id": None, "mime": "audio/webm"}
    buf = bytearray()
    send_lock = asyncio.Lock()

    async def send(obj: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(obj, ensure_ascii=False, default=str))

    try:
        await send({"type": "ready", "asr": asr.status(), "tts": tts.status(), "llm": assistant.adapter.status()})
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                buf += msg["bytes"]
                if len(buf) > MAX_AUDIO_BYTES:
                    buf.clear()
                    await send({"type": "error", "message": "Audio larger than 25 MB"})
                continue
            try:
                data = json.loads(msg.get("text") or "{}")
            except ValueError:
                await send({"type": "error", "message": "invalid JSON"})
                continue
            kind = data.get("type")
            if kind in ("start", "config"):
                for k in ("lang", "mode", "session_id", "mime"):
                    if data.get(k) is not None:
                        cfg[k] = data[k]
                cfg["lang"] = cfg["lang"] if cfg["lang"] in ("auto", "ar", "en") else "auto"
                cfg["mode"] = cfg["mode"] if cfg["mode"] in ("external", "internal") else "external"
                if kind == "start":
                    buf.clear()
            elif kind == "end":
                audio = bytes(buf)
                buf.clear()
                await _voice_turn(send, cfg, audio=audio)
            elif kind == "text" and str(data.get("text") or "").strip():
                await _voice_turn(send, cfg, text=str(data["text"])[:4000])
            elif kind == "ping":
                await send({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # never drop the socket silently: tell the page which part failed
        log.exception("voice websocket failed")
        try:
            await send({"type": "error", "error": "voice_server_error",
                        "message": "Voice server error (%s: %s)" % (type(exc).__name__, str(exc)[:200])})
            await ws.close(code=1011)
        except Exception:
            pass


@app.post("/api/voice/turn")
async def voice_turn_http(file: UploadFile = File(...), lang: str = Form("auto"), mode: str = Form("external"),
                          session_id: str | None = Form(None)) -> dict:
    """Turn-by-turn voice (no WebSocket needed): audio in -> transcript + cited LLM answer + sentence audio out.
    The UI switches to this automatically when the WebSocket cannot be opened."""
    if lang not in ("auto", "ar", "en") or mode not in ("external", "internal"):
        raise HTTPException(status_code=422, detail="invalid mode or lang")
    data = await file.read()
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio larger than 25 MB")
    if len(data) < 800:
        return {"no_speech": True}
    try:
        result = await run_in_threadpool(asr.transcribe_detailed, data, file.filename or "turn.webm", lang)
    except asr.ASRNotConfigured as exc:
        raise HTTPException(status_code=503, detail={"error": "asr_not_configured", "message": str(exc)}) from exc
    except asr.ASRError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    pii = mask_pii(result["text"])
    if not pii.text.strip():
        return {"no_speech": True}
    resp = await run_in_threadpool(run_chat, pii.text, mode, lang, None, session_id, None, None, "qa", True, None)
    out_lang = resp.get("lang") or "en"
    audio, speak = [], []
    for seq, snt in enumerate(tts.split_sentences(resp.get("answer") or "", final=True)[0][:12]):
        try:
            a = await run_in_threadpool(tts.synthesize, snt, out_lang)
            audio.append({"type": "audio", "seq": seq, "text": snt, "lang": out_lang, "format": a["format"], "engine": a["engine"],
                          "model": a["model"], "data": base64.b64encode(a["audio"]).decode()})
        except tts.TTSUnavailable as exc:
            speak.append({"type": "speak", "seq": seq, "text": tts.speakable(snt), "lang": out_lang, "engine": "browser", "reason": str(exc)})
    return {"transcript": {"text": pii.text, "language": result.get("language"), "provider": result.get("provider"),
                           "model": result.get("model"), "pii": pii.as_dict()},
            "response": resp, "items": sorted(audio + speak, key=lambda x: x["seq"])}


async def _voice_turn(send, cfg: dict, *, audio: bytes | None = None, text: str | None = None) -> None:
    t0 = time.perf_counter()
    ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
    timings: dict = {}
    if audio is not None:
        if len(audio) < 800:
            await send({"type": "no_speech"})
            await send({"type": "turn_end", "timings": {"total_ms": ms()}})
            return
        await send({"type": "transcribing"})
        ext = _AUDIO_EXT.get(str(cfg.get("mime") or "").split(";")[0].strip(), "webm")
        try:
            result = await run_in_threadpool(asr.transcribe_detailed, audio, "turn." + ext, cfg["lang"])
        except asr.ASRNotConfigured as exc:
            await send({"type": "error", "error": "asr_not_configured", "message": str(exc)})
            await send({"type": "turn_end", "timings": {"total_ms": ms()}})
            return
        except asr.ASRError as exc:
            await send({"type": "error", "error": "asr_failed", "message": str(exc)})
            await send({"type": "turn_end", "timings": {"total_ms": ms()}})
            return
        timings["asr_ms"] = ms()
        pii = mask_pii(result["text"])
        text = pii.text
        await send({"type": "transcript", "text": text, "language": result.get("language"), "provider": result.get("provider"),
                    "model": result.get("model"), "pii": pii.as_dict()})
        if not text.strip():
            await send({"type": "no_speech"})
            await send({"type": "turn_end", "timings": {**timings, "total_ms": ms()}})
            return
    lang = cfg["lang"] if cfg["lang"] in ("ar", "en") else detect_lang(_REDACTED.sub(" ", text or ""))
    loop = asyncio.get_running_loop()
    events: asyncio.Queue = asyncio.Queue()
    sentences: asyncio.Queue = asyncio.Queue()

    def on_delta(d: str) -> None:
        loop.call_soon_threadsafe(events.put_nowait, ("delta", d))

    def work() -> dict:
        return run_chat(text, cfg["mode"], cfg["lang"], None, cfg.get("session_id"), voice=True, on_delta=on_delta)

    fut = loop.run_in_executor(None, work)
    fut.add_done_callback(lambda f: loop.call_soon_threadsafe(events.put_nowait, ("done", None)))

    async def speaker() -> None:
        seq = 0
        while True:
            item = await sentences.get()
            if item is None:
                return
            sentence, task = item
            try:
                out = await task
                payload = {"type": "audio", "seq": seq, "text": sentence, "lang": lang, "format": out["format"],
                           "engine": out["engine"], "model": out["model"], "data": base64.b64encode(out["audio"]).decode()}
            except tts.TTSUnavailable as exc:
                payload = {"type": "speak", "seq": seq, "text": tts.speakable(sentence), "lang": lang, "engine": "browser",
                           "reason": str(exc)}
            if "first_audio_ms" not in timings:
                timings["first_audio_ms"] = ms()
            await send(payload)
            seq += 1

    def queue_sentence(sentence: str) -> None:
        if tts.speakable(sentence):
            sentences.put_nowait((sentence, asyncio.ensure_future(run_in_threadpool(tts.synthesize, sentence, lang))))

    spk = asyncio.create_task(speaker())
    pending, streamed = "", False
    while True:
        kind, val = await events.get()
        if kind == "delta":
            if not streamed:
                timings["first_token_ms"] = ms()
                streamed = True
            await send({"type": "delta", "text": val})
            pending += val
            done, pending = tts.split_sentences(pending)
            for snt in done:
                queue_sentence(snt)
        else:
            break
    try:
        resp = fut.result()
    except Exception as exc:  # pragma: no cover - run_chat handles LLM failures itself
        sentences.put_nowait(None)
        await spk
        await send({"type": "error", "error": "chat_failed", "message": type(exc).__name__})
        await send({"type": "turn_end", "timings": {**timings, "total_ms": ms()}})
        return
    if streamed:
        for snt in tts.split_sentences(pending, final=True)[0]:
            queue_sentence(snt)
    else:  # template fallback / no streaming: speak the final answer
        for snt in tts.split_sentences(resp.get("answer") or "", final=True)[0][:12]:
            queue_sentence(snt)
    sentences.put_nowait(None)
    resp["channel"] = "voice"
    await send({"type": "answer", "response": resp})
    await spk
    cfg["session_id"] = resp.get("session_id") or cfg.get("session_id")
    await send({"type": "turn_end", "timings": {**timings, "total_ms": ms()}})


def _pkg_view(p: FacilitationPackage, today: date) -> dict:
    d = p.to_dict()
    d["is_expired"] = p.is_expired(today)
    d["days_left"] = p.days_left(today)
    return d


@app.get("/api/knowledge", dependencies=[Depends(auth.require_admin)])
def knowledge_list() -> dict:
    today = date.today()
    pkgs = store.list_packages()
    meta = {}
    try:
        import json
        meta = json.loads(SEED_PATH.read_text(encoding="utf-8")).get("meta", {})
    except (OSError, ValueError, AttributeError):
        pass
    return {"meta": meta, "count": len(pkgs), "entries": [_pkg_view(p, today) for p in pkgs]}


@app.post("/api/knowledge", status_code=201, dependencies=[Depends(auth.require_admin)])
def knowledge_add(body: KnowledgeIn) -> dict:
    if not (body.title_ar.strip() or body.title_en.strip()):
        raise HTTPException(status_code=422, detail="Provide title_ar or title_en")
    if not (body.summary_ar.strip() or body.summary_en.strip() or body.details_ar.strip() or body.details_en.strip()):
        raise HTTPException(status_code=422, detail="Provide a summary or details")

    def pick(a: str, b: str) -> tuple[str, str]:  # mirror a missing language from the other
        a, b = a.strip(), b.strip()
        return (a or b, b or a)

    title_ar, title_en = pick(body.title_ar, body.title_en)
    sum_ar, sum_en = pick(body.summary_ar or body.details_ar, body.summary_en or body.details_en)
    det_ar, det_en = pick(body.details_ar or body.summary_ar, body.details_en or body.summary_en)
    ref_ar, ref_en = pick(body.source_reference_ar, body.source_reference_en)
    pid = (body.id or "").strip()
    if pid:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,63}", pid):
            raise HTTPException(status_code=422, detail="id must be lowercase letters, digits and dashes (3-64)")
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", title_en.lower()).strip("-")[:40]
        pid = "custom-" + (slug or uuid.uuid4().hex[:8])
    if store.get_package(pid):
        raise HTTPException(status_code=409, detail="A facilitation with this id already exists")
    kw_ar, kw_en = _as_list(body.keywords_ar), _as_list(body.keywords_en)
    pkg = FacilitationPackage(
        id=pid, category=body.category or "custom", title_ar=title_ar, title_en=title_en,
        source_reference_ar=ref_ar or "مدخل إداري مضاف يدويًا", source_reference_en=ref_en or "Admin-added entry",
        source_url=body.source_url or "https://www.eta.gov.eg/", effective_date=body.effective_date,
        expiry_date=body.expiry_date, summary_ar=sum_ar, summary_en=sum_en, details_ar=det_ar, details_en=det_en,
        keywords_ar=kw_ar or [title_ar], keywords_en=kw_en or [title_en],
        follow_ups_ar=_as_list(body.follow_ups_ar), follow_ups_en=_as_list(body.follow_ups_en), source="custom")
    store.upsert_package(pkg)
    assistant.reload()
    return _pkg_view(pkg, date.today())


@app.delete("/api/knowledge/{package_id}", dependencies=[Depends(auth.require_admin)])
def knowledge_delete(package_id: str) -> dict:
    if not store.delete_package(package_id):
        raise HTTPException(status_code=404, detail="Only custom (admin-added) entries can be deleted")
    assistant.reload()
    return {"deleted": package_id}


@app.get("/api/deadlines")
def deadlines() -> dict:
    today = date.today()
    items = []
    for p in store.list_packages():
        if not p.expiry_date:
            continue
        left = p.days_left(today)
        status = "expired" if left is not None and left < 0 else ("expiring_soon" if left is not None and left <= 30 else "active")
        items.append({"id": p.id, "title_ar": p.title_ar, "title_en": p.title_en, "expiry_date": p.expiry_date,
                      "days_left": left, "status": status})
    items.sort(key=lambda i: i["expiry_date"])
    return {"today": today.isoformat(), "items": items}


@app.get("/api/analytics", dependencies=[Depends(auth.require_admin)])
def analytics_view() -> dict:
    return analytics.snapshot(store)


@app.get("/api/escalations", dependencies=[Depends(auth.require_admin)])
def escalations_list() -> dict:
    tickets = [t.to_dict() for t in store.list_tickets()]
    return {"count": len(tickets), "tickets": tickets}


def _ticket_or_404(ticket_id: str):
    t = store.get_ticket(ticket_id)
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


@app.get("/api/escalations/{ticket_id}")
def escalation_get(ticket_id: str) -> dict:
    return _ticket_or_404(ticket_id).to_dict()


@app.get("/api/escalations/{ticket_id}/download")
def escalation_download(ticket_id: str) -> PlainTextResponse:
    t = _ticket_or_404(ticket_id)
    return PlainTextResponse(t.summary, headers={"Content-Disposition": 'attachment; filename="%s.txt"' % t.id})


@app.post("/api/escalations/{ticket_id}/handoff", dependencies=[Depends(auth.require_admin)])
def escalation_handoff(ticket_id: str) -> dict:
    t = _ticket_or_404(ticket_id)
    result = crm_handoff_stub.push_ticket(t)
    store.update_ticket(t.id, status="handed_off", crm_reference=result["crm_reference"])
    return {"ticket": store.get_ticket(t.id).to_dict(), "crm": result}


# ---------------------------------------------------------------- admin: upload files / add links -> vector DB
URL_TRANSPORT = None  # tests inject an httpx.MockTransport here


def _opt_date(value: str | None, field: str) -> str | None:
    if value in (None, ""):
        return None
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="%s must be YYYY-MM-DD" % field) from exc
    return value


def _ingest(*, title: str, text: str, source_url: str, kind: str, method: str, filename: str | None,
            effective_date: str | None, expiry_date: str | None) -> dict:
    try:
        pkg, passages = ingest.build_package(title=title, text=text, source_url=source_url, kind=kind, method=method,
                                             effective_date=effective_date or "", expiry_date=expiry_date)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    store.upsert_package(pkg)
    assistant.reload()  # embeds the new passages into document_chunks (persisted in SQLite)
    stats = {"package_id": pkg.id, "kind": kind, "title": pkg.title_en, "source_url": source_url, "filename": filename,
             "method": method, "ocr_used": method == "ocr", "chars": len(text.strip()), "chunks": passages,
             "status": "indexed"}
    store.add_admin_source(**stats)
    stats["indexed_vectors"] = store.count_chunks(pkg.id)
    return stats


@app.post("/api/admin/upload", status_code=201, dependencies=[Depends(auth.require_admin)])
async def admin_upload(file: UploadFile = File(...), title: str = Form(""), effective_date: str = Form(""),
                       expiry_date: str = Form("")) -> dict:
    eff, exp = _opt_date(effective_date, "effective_date"), _opt_date(expiry_date, "expiry_date")
    data = await file.read(ingest.MAX_FILE_BYTES + 1)
    name = file.filename or "upload"
    try:
        text, method = await run_in_threadpool(ingest.extract_file, name, data)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    safe_name = re.sub(r"[^\w.\- ]+", "_", Path(name).name)[:120]
    return _ingest(title=title or Path(safe_name).stem, text=text, source_url="upload://" + safe_name, kind="upload",
                   method=method, filename=safe_name, effective_date=eff, expiry_date=exp)


@app.post("/api/admin/url", status_code=201, dependencies=[Depends(auth.require_admin)])
def admin_url(body: UrlIngestIn) -> dict:
    eff, exp = _opt_date(body.effective_date, "effective_date"), _opt_date(body.expiry_date, "expiry_date")
    try:
        title, text, method, final = ingest.extract_url(body.url, transport=URL_TRANSPORT)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return _ingest(title=body.title or title or final, text=text, source_url=final, kind="url", method=method,
                   filename=None, effective_date=eff, expiry_date=exp)


@app.get("/api/admin/sources", dependencies=[Depends(auth.require_admin)])
def admin_sources() -> dict:
    items = store.list_admin_sources()
    for it in items:
        it["indexed_vectors"] = store.count_chunks(it["package_id"])
    return {"count": len(items), "sources": items}


@app.delete("/api/admin/sources/{package_id}", dependencies=[Depends(auth.require_admin)])
def admin_source_delete(package_id: str) -> dict:
    if not package_id.startswith("admin-") or not store.delete_package(package_id):
        raise HTTPException(status_code=404, detail="Admin source not found")
    assistant.reload()
    return {"deleted": package_id}


# ---------------------------------------------------------------- super admin: statistics dashboard
@app.get("/api/stats", dependencies=[Depends(auth.require_superadmin)])
def stats(period: Literal["day", "week", "month", "year"] = "week") -> dict:
    return analytics.period_stats(store, period)
