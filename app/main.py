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
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

log = logging.getLogger("tax02")
ROOT = Path(__file__).resolve().parent.parent
CONVERSATION_PILOT_STOP = ROOT / ".conversation-pilot-off"
if os.environ.get("TAX_AI_DOTENV", "1") == "1":  # .env settings (GROQ_*, LLM_PROVIDER, tokens); real env vars win
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env.local", override=False)
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:  # python-dotenv is in requirements.txt; tolerate a bare install
        pass

from . import analytics, asr, auth, ingest, ocr, tts  # noqa: E402
from . import conversation_state  # noqa: E402
from .llm_adapter import get_adapter  # noqa: E402
from .models import ChatTurn, DocumentType, FacilitationPackage, parse_date  # noqa: E402
from .official import load_corpus  # noqa: E402
from .privacy import mask_pii, redact_ticket_text  # noqa: E402
from .rag import (DEFAULT_FOLLOW_UPS, DISCLAIMER, VOICE_REPEAT, Assistant, SearchVerificationError,  # noqa: E402
                  detect_lang, resolve_voice_language, tokenize)
from .reviewed_answers import AnswerContent, AnswerEdit, AnswerTransition, ReviewError  # noqa: E402
from .session_context import (ASSESSMENT_FIELDS, CONTEXT_MESSAGES, AnswerHandle, Fact, SessionMemory, context_start,
                              related_payment, strip_topic_request, subject_for_answer, turn_context)  # noqa: E402
from .tax_dialogue import tax_dialogue  # noqa: E402
from .tax_answers import question_key  # noqa: E402
from .source_identity import SourceIdentity, file_identity, text_identity, url_identity  # noqa: E402
from .source_library import index_totals, source_details  # noqa: E402
from .source_metadata import suggest_metadata  # noqa: E402
from .store import DuplicateSource, ReplacementConflict, Store, TicketConflict  # noqa: E402

DB_PATH = os.environ.get("TAX_AI_DB", str(ROOT / "data" / "tax02.db"))
SEED_PATH = ROOT / "data" / "tax_packages.json"
OFFICIAL_CORPUS = Path(os.environ.get("TAX_AI_OFFICIAL_CORPUS", str(ROOT / "data" / "official_corpus.json")))
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_AUDIO_BYTES = 25 * 1024 * 1024
_REDACTED = re.compile(r"\[[A-Z_]+_REDACTED\]")

store = Store(DB_PATH, database_url=os.environ.get("TAX_AI_DATABASE_URL"))
auth.account_lookup = store.staff_for_token
if store.backend == "sqlite" or not store.list_packages():
    store.seed_from_json(SEED_PATH)
    if os.environ.get("TAX_AI_LOAD_OFFICIAL", "1") == "1":
        load_corpus(store, OFFICIAL_CORPUS)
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
    request_id: uuid.UUID | None = None


class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    lang: Literal["auto", "ar", "en"] = "auto"
    mode: Literal["external", "internal"] = "external"
    history: list[HistoryItem] | None = Field(default=None, max_length=40)
    session_id: str | None = None
    request_id: uuid.UUID | None = None


class AnswerFeedbackIn(BaseModel):
    vote: Literal["helpful", "not_helpful"] | None
    reason: Literal["wrong_answer", "lost_context", "source_issue", "no_answer", "misheard", "unclear"] | None = None


class AnswerFeedbackReview(BaseModel):
    revision: int = Field(ge=1)
    status: Literal["open", "fixed", "dismissed"]


class UrlIngestIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    title: str = Field(default="", max_length=200)
    effective_date: str | None = None
    expiry_date: str | None = None
    draft: bool = False
    replaces: str | None = Field(default=None, max_length=64)
    acknowledged_duplicates: list[str] = Field(default_factory=list)


_SLUG = re.compile(r"^[a-z0-9][a-z0-9_:-]{0,47}$")


class TrackIn(BaseModel):
    event: Literal["page_view", "tab_view", "role_switch", "mode_switch", "lang_switch", "chat_mode"]
    target: str = Field(min_length=1, max_length=48)
    role: Literal["customer", "admin", "superadmin", "support"] = "customer"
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
    draft: bool = False
    replaces: str | None = Field(default=None, max_length=64)
    document_type: DocumentType = ""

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


class KnowledgeDraftEdit(BaseModel):
    title_ar: str = Field(default="", max_length=500)
    title_en: str = Field(default="", max_length=500)
    source_reference_ar: str = Field(default="", max_length=1000)
    source_reference_en: str = Field(default="", max_length=1000)
    source_url: str = Field(default="", max_length=2000)
    document_type: DocumentType = ""
    effective_date: str = ""
    expiry_date: str | None = None
    summary_ar: str = ""
    summary_en: str = ""
    details_ar: str = ""
    details_en: str = ""
    keywords_ar: list[str] | str = Field(default_factory=list)
    keywords_en: list[str] | str = Field(default_factory=list)
    follow_ups_ar: list[str] | str = Field(default_factory=list)
    follow_ups_en: list[str] | str = Field(default_factory=list)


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
_CHAT_DISPLAY_FIELDS = (
    "citations", "guidance", "greeting_ack", "sample_data_note", "expiry_warning", "is_expired", "structured",
    "offer_support", "follow_ups", "clarifying_question", "llm_used", "answered_by", "model", "pii",
)


def _local_demo(connection: Request | WebSocket) -> bool:
    loopback = {"localhost", "127.0.0.1", "::1"}
    return bool(auth.dev_mode() and connection.client and connection.client.host in loopback
                and connection.url.hostname in loopback)


def _answer_editor(request: Request, x_role_token: str | None = Header(default=None)) -> auth.StaffIdentity:
    staff = auth.staff_identity(x_role_token, local_demo=_local_demo(request))
    if not staff or staff.role not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403 if x_role_token else 401, detail="Data Editor access is required.")
    return staff


@app.exception_handler(ReviewError)
async def reviewed_answer_error(request: Request, error: ReviewError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status)


@app.get("/api/reviewed-answers", dependencies=[Depends(_answer_editor)])
def reviewed_answers_list() -> dict:
    return {"answers": store.reviewed_answer_list(), "today": date.today().isoformat()}


@app.get("/api/reviewed-answers/{answer_id}", dependencies=[Depends(_answer_editor)])
def reviewed_answer_detail(answer_id: str) -> dict:
    return store.reviewed_answer_detail(answer_id)


@app.post("/api/reviewed-answers", status_code=201)
def reviewed_answer_create(content: AnswerContent, actor: auth.StaffIdentity = Depends(_answer_editor)) -> dict:
    return store.save_reviewed_answer(content, actor.id, actor.name)


@app.put("/api/reviewed-answers/{answer_id}")
def reviewed_answer_edit(answer_id: str, content: AnswerEdit, actor: auth.StaffIdentity = Depends(_answer_editor)) -> dict:
    return store.save_reviewed_answer(content, actor.id, actor.name, answer_id=answer_id, revision=content.revision)


@app.post("/api/reviewed-answers/{answer_id}/transition")
def reviewed_answer_transition(answer_id: str, change: AnswerTransition,
                               actor: auth.StaffIdentity = Depends(_answer_editor)) -> dict:
    return store.transition_reviewed_answer(answer_id, change, actor.id, actor.name)


def _request_key(value: str | uuid.UUID | None, channel: str) -> str | None:
    try:
        key = uuid.UUID(str(value))
    except ValueError:
        return None
    return f"{channel}:{key}" if key.version == 4 else None


def run_chat(message: str, mode: str, lang: str, history: list[dict] | None, session_id: str | None,
             query_override: str | None = None, extra_pii=None, channel: str = "qa", voice: bool = False,
             *, request_id: str | uuid.UUID | None = None, demo_support: bool = False, allow_context: bool = True,
             attachment: dict | None = None, voice_transport: str = "voice") -> dict:
    """Mask personal data before routing conversational replies or source-backed answers."""
    pii = mask_pii(message)
    if extra_pii is not None and extra_pii.detected:
        pii.detected = True
        pii.count += extra_pii.count
        pii.types = sorted(set(pii.types) | set(extra_pii.types))
        pii.reminder_ar, pii.reminder_en = extra_pii.reminder_ar, extra_pii.reminder_en
    masked = pii.text
    resolved_lang = lang if lang in ("ar", "en") else detect_lang(_REDACTED.sub(" ", masked))
    existing = store.public_session(session_id, mode)
    session = existing or store.ensure_session(None, resolved_lang, mode)
    revision, saved = store.chat_context(session.id)
    memory = SessionMemory.load(saved)
    user_turn = ChatTurn("trn-" + uuid.uuid4().hex, session.id, "user", masked, resolved_lang)
    query = _REDACTED.sub(" ", query_override if query_override is not None else masked).strip()
    original_query = query
    today = date.today()
    typed, transition = _conversation_pilot(saved, user_turn, query, today,
                                            admit=not existing and revision == 0 and allow_context and mode == "external",
                                            allow_context=allow_context)
    choice = memory.choice(question_key(query)) if allow_context else None
    if choice and choice.question:
        query = choice.question
    if allow_context:
        memory, reset, date_followup = context_start(memory, query, user_turn.id, today)
        resolved = conversation_state.serving_memory(typed, memory, resumed=transition == "resume") if typed else memory
        if transition == "resume" and resolved.subject == "built":
            facts = {name: fact for name, fact in memory.facts.items() if name not in ASSESSMENT_FIELDS}
            facts.update({name: fact for name, fact in resolved.facts.items() if name in ASSESSMENT_FIELDS})
            memory = replace(memory, facts=facts)
        if saved.get("reset_after_revert"):
            memory = replace(memory, anchor=user_turn.id)
        hist, remembered = _session_window(session.id, resolved, reset or transition == "resume" or saved.get("reset_after_revert", False))
        if reset:
            query = strip_topic_request(query)
        query = _contextual_query(query, session.id, resolved, date_followup)
    else:
        resolved = None
        hist, remembered = [], None
    if not _HAS_WORD.search(query) and pii.detected:
        text = ("لم أستلم سؤالًا واضحًا. يرجى كتابة سؤالك عن التيسيرات الضريبية دون إرسال أرقام قومية أو أرقام تسجيل ضريبي."
                if resolved_lang == "ar" else
                "I did not receive a clear question. Please ask about tax facilitations without sharing national IDs or tax registration numbers.")
        resp = _blank_response(resolved_lang, mode, text)
    elif transition == "clarify":
        resp = assistant.clarify_topic_resume(resolved_lang, mode)
    else:
        resp = assistant.answer(query, mode=mode, lang=resolved_lang, history=hist, session_id=session.id,
                                voice=voice, allow_context=allow_context, memory=resolved,
                                remembered=remembered,
                                choice_reference=choice.reference if choice and transition != "resume" else "")

    pending = resp.pop("_pending_choices", ())
    reference = resp.pop("_review_reference", "")
    awaiting_date = resp.pop("_awaiting_date", False)
    restating = resp.pop("_references_previous_answer", False)
    assessment_updates = resp.pop("_assessment_updates", {})
    resp["ticket"] = None
    record_turn = True
    if resp["escalate"]:
        resp["offer_support"] = True
        if demo_support or store.list_staff("support", active_only=True):
            source = "voice" if voice else "chat"
            created = store.create_ticket(session_id=session.id, reason=resp["escalation_reason"],
                lang=resolved_lang, mode=mode, channel=source, question=redact_ticket_text(masked),
                summary=redact_ticket_text(resp["escalation_summary"]), request_key=_request_key(request_id, source))
            if created is None:
                raise HTTPException(status_code=409, detail="The conversation was deleted while answering.")
            ticket, receipt, record_turn = created
            resp["ticket"] = {**ticket.to_dict(), "receipt": receipt}
            text = ("اتسجّل طلبك في صندوق دعم الممولين. تقدر تتابع حالته من رابط التذكرة في المحادثة." if resolved_lang == "ar"
                    else "Your request was added to the Customer Support inbox. Use the ticket link in this conversation to check its status.")
            resp["answer"] = resp["escalation_message"] = text
            if not record_turn:
                session = store.public_session(ticket.session_id, mode) or session
        else:
            resp.update(escalate=False, escalation_summary=None, escalation_message=None)
    resp["pii"] = pii.as_dict()
    if record_turn:
        answer_turn = ChatTurn("trn-" + uuid.uuid4().hex, session.id, "assistant", resp["answer"], resolved_lang,
                               [m["id"] for m in resp["matched"]], resp["escalate"])
        interpreted = memory
        if allow_context:
            memory = _remember_exchange(memory, user_turn, answer_turn, resp, pending, reference,
                                        date_followup=date_followup, awaiting_date=awaiting_date, restating=restating,
                                        assessment_updates=assessment_updates)
        display = {key: resp[key] for key in _CHAT_DISPLAY_FIELDS if key in resp}
        if typed is not None and mode == "external" and allow_context and _feedback_enabled() and resp.get("intent") in {
            "tax_query", "unsupported_tax", "needs_clarification", "unclear_audio", "out_of_scope",
        }:
            display["_feedback"] = {"voice": voice, "channel": voice_transport if voice else channel,
                                    "intent": resp["intent"], "topic": resp.get("topic_id"),
                                    "reference": reference or None,
                                    "source_ids": [item["id"] for item in resp["citations"]]}
        if resp["ticket"]:
            display["ticket"] = {"id": resp["ticket"]["id"]}
        if attachment:
            display["attachment"] = attachment
        state = memory.dump()
        if typed is not None:
            if allow_context and transition != "clarify":
                typed = conversation_state.observe_reply(typed, user_turn, answer_turn, display,
                                                         assessment_updates=assessment_updates)
            state[conversation_state.STATE_KEY] = conversation_state.dump_snapshot(typed)
        before = saved
        if typed is not None and conversation_state.STATE_KEY not in before:
            before = {**before, conversation_state.STATE_KEY: conversation_state.dump_snapshot(conversation_state.ConversationState())}
        if not store.record_chat_exchange(user_turn, answer_turn, revision, state, display=display, before=before):
            raise HTTPException(status_code=409, detail="The conversation changed while answering. Please resend the question.")
        resp["user_turn_id"] = user_turn.id
        if "_feedback" in display:
            resp["feedback"] = {"turn_id": answer_turn.id, "voice": voice, "vote": None, "reason": None}
        if allow_context and os.environ.get("TAX_AI_CONVERSATION_SHADOW") == "1":
            transport = voice_transport if voice else "upload" if attachment else "ai_chat" if channel == "ai_chat" else "chat"
            _observe_conversation(answer_turn, original_query, today, interpreted, transport)
    if record_turn and resp.get("intent") in ("tax_query", "unsupported_tax", "human_request"):
        store.new_event(session_id=session.id, lang=resolved_lang, mode=mode, topic_id=resp["topic_id"],
                        question=masked, escalated=resp["escalate"], expired_hit=resp["is_expired"], channel=channel)
    resp["masked_message"] = masked  # lets the UI replace the user's bubble with the PII-masked text
    resp["session_id"] = session.id
    resp["channel"] = channel
    return resp


def _conversation_pilot(
    saved: dict, user: ChatTurn, question: str, today: date, *, admit: bool, allow_context: bool,
) -> tuple[conversation_state.ConversationState | None, conversation_state.Transition]:
    try:
        percent = _conversation_pilot_percent()
        if not percent:
            return None, "continue"
        if conversation_state.STATE_KEY in saved:
            snapshot = saved[conversation_state.STATE_KEY]
            state = conversation_state.load_snapshot(snapshot) if snapshot is not None else conversation_state.ConversationState()
        elif admit and conversation_state.pilot_admits(user.session_id, percent):
            state = conversation_state.ConversationState()
        else:
            return None, "continue"
        return conversation_state.apply_message(state, user, question, today) if allow_context else (state, "continue")
    except (ValueError, OSError) as exc:
        conversation_state.log.warning("conversation_pilot fallback error=%s", type(exc).__name__)
        return None, "continue"


def _conversation_pilot_percent() -> int:
    try:
        percent = int(os.environ.get("TAX_AI_CONVERSATION_PILOT_PERCENT", "0"))
        return percent if 0 < percent <= 100 and not CONVERSATION_PILOT_STOP.exists() else 0
    except (ValueError, OSError):
        return 0


def _feedback_enabled() -> bool:
    return os.environ.get("TAX_AI_FEEDBACK_ENABLED") == "1" and _conversation_pilot_percent() > 0


def _observe_conversation(
    answer: ChatTurn, question: str, today: date, legacy: SessionMemory, transport: str,
) -> None:
    started = time.perf_counter()
    try:
        limit = conversation_state.SHADOW_TURNS
        turns = store.replay_turns(answer.session_id, answer.id, limit + 1)
        comparison = conversation_state.compare_turn(turns[-limit:], question, today, legacy)
        conversation_state.log_comparison(comparison, transport=transport, lang=answer.lang,
                                          elapsed_ms=(time.perf_counter() - started) * 1000,
                                          bounded=len(turns) > limit)
    except Exception as exc:
        # Shadow failures must not change the result of an already committed turn.
        conversation_state.log.warning("conversation_shadow failed transport=%s error=%s", transport, type(exc).__name__)


def _session_window(session_id: str, memory: SessionMemory, reset: bool) -> tuple[list[dict], dict | None]:
    if reset:
        return [], None
    turns = store.get_turns(session_id, CONTEXT_MESSAGES)
    for index, turn in enumerate(turns):
        if turn.id == memory.anchor:
            turns = turns[index:]
            break
    else:
        if memory.anchor and (anchor := store.chat_turn(session_id, memory.anchor)):
            if not turns or anchor.created_at <= turns[0].created_at:
                turns.insert(0, anchor)
    hist = [{**turn_context(turn), "content": turn.content[:1200]} for turn in turns]
    remembered = None
    if memory.last_answer and (prior := store.chat_turn(session_id, memory.last_answer.turn_id)):
        if prior.role == "assistant" and prior.matched_ids == [memory.last_answer.topic_id]:
            remembered = {**turn_context(prior), "reference": memory.last_answer.reference}
            if memory.subject == "treasury":
                remembered["origin"] = _anchor_question(session_id, memory)
    # Only normalized facts are projected. Raw attachments and older transcript
    # lines never become authoritative instructions or verified answer text.
    facts = {
        ("property_type", "residential"): "residential unit in a residential building",
        ("property_type", "standalone"): "standalone commercial or administrative property",
        ("rental_type", "furnished"): "furnished rental income",
        ("rental_type", "fixed_term"): "fixed term rental income",
    }
    projections = [facts[(name, fact.value)] for name, fact in memory.facts.items() if (name, fact.value) in facts]
    if projections:
        index = len(hist) - 1 if hist and hist[-1]["role"] == "assistant" else len(hist)
        hist.insert(index, {"role": "user", "content": " ".join(projections)})
    return hist, remembered


def _anchor_question(session_id: str, memory: SessionMemory) -> str:
    if memory.anchor and (anchor := store.chat_turn(session_id, memory.anchor)) and anchor.role == "user":
        return _REDACTED.sub(" ", anchor.content.split(" [attached:", 1)[0])[:1200]
    return ""


def _contextual_query(query: str, session_id: str, memory: SessionMemory, date_followup: bool) -> str:
    if memory.subject == "transfer":
        answered_rate = memory.last_answer and memory.last_answer.topic_id == "eta-law-no-151-of-2026"
        if related_payment(query) or (date_followup and (
            memory.awaiting_date or answered_rate
            or tax_dialogue(question_key(_anchor_question(session_id, memory)), []).answer == "transfer_rate"
        )):
            return "property transfer tax rate"
    if memory.subject == "treasury" and date_followup:
        return _anchor_question(session_id, memory) or query
    return query


def _remember_exchange(
    memory: SessionMemory, user: ChatTurn, answer: ChatTurn, response: dict, pending: tuple, reference: str,
    *, date_followup: bool, awaiting_date: bool, restating: bool, assessment_updates: dict[str, str],
) -> SessionMemory:
    if response.get("smalltalk") or response.get("intent") in (None, "unclear_audio"):
        return memory
    memory = replace(memory, pending=pending, awaiting_date=awaiting_date)
    if assessment_updates:
        facts = {name: fact for name, fact in memory.facts.items() if name not in assessment_updates}
        facts.update({name: Fact(value, user.id) for name, value in assessment_updates.items() if value})
        return replace(memory, facts=facts)
    if response["answered_by"] == "verified-source" and response["topic_id"] and response["evidence"] and response["citations"]:
        topic = response["topic_id"]
        subject = subject_for_answer(topic) or memory.subject
        if memory.subject and subject != memory.subject:
            memory = replace(memory.without_topic(), subject=subject, anchor=user.id)
        if subject == "treasury" and not (date_followup or restating):
            memory = replace(memory, anchor=user.id)
        return replace(memory, subject=subject, anchor=memory.anchor or user.id, last_answer=AnswerHandle(
            answer.id, topic, tuple(citation["source_url"] for citation in response["citations"]), reference,
        ))
    if response["intent"] in {"out_of_scope", "human_request"}:
        return memory.without_topic()
    if not (date_followup or restating or related_payment(user.content)):
        return replace(memory, last_answer=None)
    return memory


# ---------------------------------------------------------------- routes
@app.get("/", include_in_schema=False)
@app.get("/staff", include_in_schema=False)
@app.get("/data-editor", include_in_schema=False)
@app.get("/superadmin", include_in_schema=False)
@app.get("/support", include_in_schema=False)
@app.get("/ticket-status", include_in_schema=False)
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
    return {"status": "ok", "conversation_pilot_percent": _conversation_pilot_percent(), "feedback_enabled": _feedback_enabled(),
            "packages": len(pkgs), "official_documents": sum(1 for p in pkgs if p.source == "official"),
            "llm": assistant.adapter.name, "llm_status": assistant.adapter.status(), "auth": auth.status(), "database": store.backend, "today": date.today().isoformat(),
            "retrieval_backend": info["retrieval_backend"], "embedding_provider": info["embedding_provider"],
            "retrieval": info, "asr_enabled": asr.is_enabled(), "asr": asr.status(), "ocr": ocr.status(),
            "tts": tts.status(), "voice_call": {"websocket": "/api/voice/ws", "websocket_supported": ws_supported(),
                                                "http_fallback": "/api/voice/turn", "asr_enabled": asr.is_enabled()}}


@app.get("/api/search")
def search(q: str = Query(max_length=4000), k: int = 5) -> dict:
    """Retrieval debug view for judges: hybrid scores (dense cosine + BM25) per entry. Query is PII-masked."""
    masked = _REDACTED.sub(" ", mask_pii(q).text)
    try:
        hits, best_cov = assistant.retrieve(masked)
    except SearchVerificationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"query": masked, "retrieval": assistant.retrieval_info(), "best_coverage": round(best_cov, 3),
            "hits": [{"id": h.pkg.id, "title_ar": h.pkg.title_ar, "title_en": h.pkg.title_en, "source": h.pkg.source,
                      "source_url": h.pkg.source_url,
                      "score": round(h.score, 3), "bm25": round(h.lexical, 3), "dense": round(h.dense, 3),
                      "coverage": round(h.coverage, 3)} for h in hits[:max(1, min(k, 20))]]}


@app.post("/api/chat")
def chat(req: ChatRequest, request: Request) -> dict:
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty")
    history = [h.model_dump() for h in req.history] if req.history is not None else None
    return run_chat(req.message, req.mode, req.lang, history, req.session_id,
                    request_id=req.request_id, demo_support=_local_demo(request))


@app.get("/api/chat/history")
def chat_history(request: Request, response: Response, mode: Literal["external", "internal"] = "external",
                 before: int | None = Query(default=None, ge=1, le=2**63 - 1),
                 x_chat_session: str = Header(default="", max_length=64),
                 x_role_token: str | None = Header(default=None)) -> dict:
    if mode == "internal":
        _answer_editor(request, x_role_token)
    session = store.public_session(x_chat_session, mode)
    if not session:
        raise HTTPException(status_code=404, detail="Conversation not found")
    response.headers["Cache-Control"] = "no-store"
    return _feedback_chat_history(session.id, before)


def _feedback_chat_history(session_id: str, before: int | None) -> dict:
    history = store.chat_history(session_id, before)
    enabled = _feedback_enabled()
    for message in history["messages"]:
        if enabled and "feedback" in message:
            message["feedback"]["turn_id"] = message["id"]
        else:
            message.pop("feedback", None)
    return history


@app.delete("/api/chat/history", status_code=204)
def delete_chat(request: Request, mode: Literal["external", "internal"] = "external",
                x_chat_session: str = Header(default="", max_length=64),
                x_role_token: str | None = Header(default=None)) -> Response:
    if mode == "internal":
        _answer_editor(request, x_role_token)
    if not store.delete_chat(x_chat_session, mode):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@app.delete("/api/chat/turns/{turn_id}")
def revert_chat_turn(turn_id: str, request: Request, response: Response,
                     mode: Literal["external", "internal"] = "external",
                     x_chat_session: str = Header(default="", max_length=64),
                     x_role_token: str | None = Header(default=None)) -> dict:
    if mode == "internal":
        _answer_editor(request, x_role_token)
    session = store.public_session(x_chat_session, mode)
    if not session:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not store.revert_chat_exchange(session.id, turn_id):
        raise HTTPException(status_code=409, detail="The conversation changed. Reload it before trying again.")
    response.headers["Cache-Control"] = "no-store"
    return _feedback_chat_history(session.id, None)


@app.put("/api/chat/turns/{turn_id}/feedback")
def answer_feedback(turn_id: str, body: AnswerFeedbackIn,
                    x_chat_session: str = Header(default="", max_length=64)) -> dict:
    if not _feedback_enabled() or not store.public_session(x_chat_session, "external"):
        raise HTTPException(status_code=404, detail="Feedback is unavailable for this reply.")
    if body.reason and body.vote != "not_helpful":
        raise HTTPException(status_code=422, detail="Reasons apply to not-helpful votes.")
    if not store.set_answer_feedback(x_chat_session, turn_id, body.vote, body.reason):
        raise HTTPException(status_code=404, detail="Feedback is unavailable for this reply.")
    return body.model_dump()


@app.get("/api/admin/answer-feedback")
def answer_feedback_queue(response: Response, status: Literal["open", "fixed", "dismissed"] = "open",
                          offset: int = Query(default=0, ge=0), _: auth.StaffIdentity = Depends(_answer_editor)) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return store.answer_feedback_queue(status, offset)


@app.patch("/api/admin/answer-feedback/{turn_id}")
def review_answer_feedback(turn_id: str, body: AnswerFeedbackReview,
                           actor: auth.StaffIdentity = Depends(_answer_editor)) -> dict:
    if not store.review_answer_feedback(turn_id, body.revision, body.status, actor.id):
        raise HTTPException(status_code=409, detail="Feedback changed. Reload before reviewing it.")
    return {"status": body.status, "revision": body.revision + 1}


@app.post("/api/ai-chat")
def ai_chat(req: AIChatRequest, request: Request) -> dict:
    """Deprecated alias of /api/chat (the separate "Chat with AI" tab was merged into the Assistant tab).
    Uses the same reviewed answer policy and is counted as channel ai_chat."""
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty")
    history = [h.model_dump() for h in req.history] if req.history is not None else None
    return run_chat(req.message, req.mode, req.lang, history, req.session_id, channel="ai_chat",
                    request_id=req.request_id, demo_support=_local_demo(request))


@app.get("/api/roles")
def roles_info(request: Request) -> dict:
    return {**auth.status(), "dev_mode": _local_demo(request)}


@app.get("/api/auth/check")
def auth_check(request: Request, role: Literal["admin", "superadmin", "support"] = "admin",
               x_role_token: str | None = Header(default=None)) -> dict:
    identity = auth.staff_identity(x_role_token, local_demo=_local_demo(request))
    granted = identity.role if identity else "customer"
    ok = granted == role or (role == "admin" and granted == "superadmin")
    if not ok:
        raise HTTPException(status_code=401 if not x_role_token else 403, detail="Invalid token for role %s" % role)
    return {"ok": True, "role": role, "granted": granted, "dev_mode": _local_demo(request),
            "staff": {"id": identity.id, "name": identity.name}}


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
async def chat_upload(request: Request, file: UploadFile = File(...), question: str = Form(""), mode: str = Form("external"),
                      lang: str = Form("auto"), session_id: str | None = Form(None), request_id: uuid.UUID | None = Form(None)) -> dict:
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
    has_question = len(tokenize(_REDACTED.sub(" ", q_masked))) >= 2
    query = q_masked if has_question else (q_masked + " " + doc_text[:800]).strip()
    shown = (q_masked or "(document)") + " [attached: %s]" % (file.filename or "file")
    resp = run_chat(shown, mode, lang, None, session_id, query_override=query, extra_pii=doc_pii,
                    request_id=request_id, demo_support=_local_demo(request), allow_context=has_question,
                    attachment={"filename": mask_pii(file.filename or "file").text, "extraction": method})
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

    client -> {"type":"start","lang":"auto|ar|en","lang_hint":"ar|en","mode":"external|internal","session_id":..,"mime":"audio/webm"}
              binary audio frames (MediaRecorder chunks of the current utterance, streamed while the user speaks)
              {"type":"end"}  (end of utterance: VAD silence or push-to-talk release)   |  {"type":"text","text":..}
    server -> ready, transcribing, transcript, delta (LLM tokens), audio (base64 WAV per sentence, in order) or
              speak (browser speechSynthesis fallback), answer (the full /api/chat response), turn_end (+timings), error
    After transcription, uses the same answer policy as /api/chat before sending text or audio."""
    await ws.accept()
    cfg = {"lang": "auto", "mode": "external", "session_id": None, "mime": "audio/webm", "demo_support": _local_demo(ws)}
    identifiers: dict[str, str] = {}
    buf = bytearray()
    send_lock = asyncio.Lock()

    async def send(obj: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps({**obj, **identifiers}, ensure_ascii=False, default=str))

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
                if "lang_hint" in data:
                    cfg["lang_hint"] = data["lang_hint"] if data["lang_hint"] in ("ar", "en") else None
                cfg["lang"] = cfg["lang"] if cfg["lang"] in ("auto", "ar", "en") else "auto"
                cfg["mode"] = cfg["mode"] if cfg["mode"] in ("external", "internal") else "external"
                if kind == "start":
                    identifiers = {key: data[key] for key in ("call_id", "turn_id")
                                   if isinstance(data.get(key), str) and re.fullmatch(r"[0-9a-f-]{36}", data[key])}
                    buf.clear()
            elif kind == "end":
                if data.get("turn_id") and data["turn_id"] != identifiers.get("turn_id"):
                    continue
                audio = bytes(buf)
                buf.clear()
                await _voice_turn(send, cfg, audio=audio, request_id=identifiers.get("turn_id"))
                identifiers = {}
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


def _voice_language(
    text: str, preference: str, session_id: str | None, detected: str | None = None, *, mode: str = "external",
) -> str:
    session = store.public_session(session_id, mode) if preference == "auto" else None
    previous = store.get_turns(session.id, 1) if session else []
    return resolve_voice_language(_REDACTED.sub(" ", text), preference, detected, previous[-1].lang if previous else None)


def _voice_repeat(lang: str) -> dict:
    return {"lang": lang, "text": VOICE_REPEAT[lang]}


@app.post("/api/voice/turn")
async def voice_turn_http(request: Request, file: UploadFile | None = File(None), text: str | None = Form(None, max_length=4000),
                          lang: str = Form("auto"), mode: str = Form("external"),
                          session_id: str | None = Form(None), call_id: str | None = Form(None, max_length=36),
                          turn_id: str | None = Form(None, max_length=36), lang_hint: str | None = Form(None)) -> dict:
    """Turn-by-turn voice (no WebSocket needed): audio in -> transcript + cited LLM answer + sentence audio out.
    The UI switches to this automatically when the WebSocket cannot be opened."""
    if lang not in ("auto", "ar", "en") or mode not in ("external", "internal"):
        raise HTTPException(status_code=422, detail="invalid mode or lang")
    started = time.perf_counter()
    if (file is None) == (text is None):
        raise HTTPException(status_code=422, detail="Provide either audio or a transcript")
    hint = _voice_language("", lang, session_id, lang_hint, mode=mode)
    if file is None:
        result = {"text": text.strip(), "provider": "browser"}
    else:
        data = await file.read(MAX_AUDIO_BYTES + 1)
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Audio larger than 25 MB")
        if len(data) < 800:
            return {"no_speech": True, "prompt": _voice_repeat(hint)}
        try:
            result = await run_in_threadpool(asr.transcribe_voice, data, file.filename or "turn.webm", lang, language_hint=hint)
        except asr.ASRNotConfigured as exc:
            raise HTTPException(status_code=503, detail={"error": "asr_not_configured", "message": str(exc)}) from exc
        except asr.ASRError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    asr_ms = round((time.perf_counter() - started) * 1000)
    pii = mask_pii(result["text"])
    if not pii.detected and not _HAS_WORD.search(pii.text):
        return {"no_speech": True, "prompt": _voice_repeat(hint)}
    out_lang = _voice_language(pii.text, lang, session_id, result.get("language"), mode=mode)
    resp = await run_in_threadpool(run_chat, pii.text, mode, out_lang, None, session_id, voice=True,
                                   request_id=turn_id, demo_support=_local_demo(request), voice_transport="http_voice")
    items = [await _voice_audio_item(snt, out_lang, seq)
             for seq, snt in enumerate(tts.split_sentences(resp.get("answer") or "", final=True)[0][:12])]
    return {"transcript": {"text": pii.text, "language": result.get("language") or out_lang, "provider": result.get("provider"),
                           "model": result.get("model"), "pii": pii.as_dict()},
            "response": resp, "items": items,
            "timings": {"asr_ms": asr_ms, "total_ms": round((time.perf_counter() - started) * 1000)},
            **{key: value for key, value in (("call_id", call_id), ("turn_id", turn_id)) if value}}


async def _voice_audio_item(sentence: str, lang: str, seq: int) -> dict:
    try:
        audio = await run_in_threadpool(tts.synthesize, sentence, lang)
    except tts.TTSUnavailable as exc:
        return {"type": "speak", "seq": seq, "text": tts.speakable(sentence), "lang": lang,
                "engine": "browser", "reason": str(exc)}
    return {"type": "audio", "seq": seq, "text": sentence, "lang": lang, "format": audio["format"],
            "engine": audio["engine"], "model": audio["model"], "data": base64.b64encode(audio["audio"]).decode()}


async def _voice_turn(send, cfg: dict, *, audio: bytes | None = None, text: str | None = None,
                      request_id: str | None = None) -> None:
    t0 = time.perf_counter()
    ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
    timings: dict = {}
    detected = None
    if audio is not None:
        session_id = cfg.get("session_id")
        hint = _voice_language("", cfg["lang"], session_id, cfg.get("lang_hint"), mode=cfg["mode"])
        if len(audio) < 800:
            await send({"type": "no_speech", "prompt": _voice_repeat(hint)})
            await send({"type": "turn_end", "timings": {"total_ms": ms()}})
            return
        await send({"type": "transcribing"})
        ext = _AUDIO_EXT.get(str(cfg.get("mime") or "").split(";")[0].strip(), "webm")
        try:
            result = await run_in_threadpool(asr.transcribe_voice, audio, "turn." + ext, cfg["lang"], language_hint=hint)
        except asr.ASRNotConfigured as exc:
            await send({"type": "error", "error": "asr_not_configured", "message": str(exc)})
            await send({"type": "turn_end", "timings": {"total_ms": ms()}})
            return
        except asr.ASRError as exc:
            await send({"type": "error", "error": "asr_failed", "message": str(exc)})
            await send({"type": "turn_end", "timings": {"total_ms": ms()}})
            return
        timings["asr_ms"] = ms()
        detected = result.get("language")
        pii = mask_pii(result["text"])
        text = pii.text
        if not pii.detected and not _HAS_WORD.search(text):
            await send({"type": "no_speech", "prompt": _voice_repeat(hint)})
            await send({"type": "turn_end", "timings": {**timings, "total_ms": ms()}})
            return
        await send({"type": "transcript", "text": text, "language": detected, "provider": result.get("provider"),
                    "model": result.get("model"), "pii": pii.as_dict()})
    lang = _voice_language(text or "", cfg["lang"], cfg.get("session_id"), detected, mode=cfg["mode"])
    try:
        resp = await run_in_threadpool(run_chat, text, cfg["mode"], lang, None, cfg.get("session_id"),
                                       voice=True, request_id=request_id, demo_support=cfg.get("demo_support", False),
                                       voice_transport="websocket_voice")
    except Exception as exc:  # pragma: no cover - an unexpected failure in the shared answer path
        await send({"type": "error", "error": "chat_failed", "message": type(exc).__name__})
        await send({"type": "turn_end", "timings": {**timings, "total_ms": ms()}})
        return

    # The shared answer path has completed. Send only its final text to playback.
    resp["channel"] = "voice"
    answer = resp.get("answer") or ""
    if answer:
        timings["first_token_ms"] = ms()
        await send({"type": "delta", "text": answer})
    await send({"type": "answer", "response": resp})
    for seq, sentence in enumerate(tts.split_sentences(answer, final=True)[0][:12]):
        item = await _voice_audio_item(sentence, lang, seq)
        timings.setdefault("first_audio_ms", ms())
        await send(item)
    cfg["session_id"] = resp.get("session_id") or cfg.get("session_id")
    await send({"type": "turn_end", "timings": {**timings, "total_ms": ms()}})


def _pkg_view(p: FacilitationPackage, today: date) -> dict:
    d = p.to_dict()
    d["is_expired"] = p.is_expired(today)
    d["days_left"] = p.days_left(today)
    return d


@app.get("/api/knowledge", dependencies=[Depends(auth.require_admin)])
def knowledge_list(workflow: bool = False) -> dict:
    today = date.today()
    meta = {}
    try:
        import json
        meta = json.loads(SEED_PATH.read_text(encoding="utf-8")).get("meta", {})
    except (OSError, ValueError, AttributeError):
        pass
    if workflow:
        version, packages, source_imports, replacements = store.knowledge_library()
        imports = {source["package_id"]: source for source in source_imports}
        verified = None
        try:
            index_version, readiness = assistant.search_readiness()
            if index_version == version:
                verified = readiness
        except SearchVerificationError as exc:
            log.warning("Could not verify the active source index: %s", exc)
        entries = [{**_pkg_view(pkg, today), "status": status, "import": imports.get(pkg.id),
                    "resource": source_details(pkg, imports.get(pkg.id)),
                    "search": (verified or {}).get(pkg.id, {"status": "unverified"}) if status == "published" else {"status": "inactive"}}
                   for pkg, status in packages]
        inventory = index_totals(entries, provider=assistant.embedder.name, backend=store.backend) if verified is not None else None
        return {"meta": meta, "count": len(entries), "entries": entries, "replacements": replacements, "inventory": inventory}
    entries = [_pkg_view(pkg, today) for pkg in store.list_packages()]
    return {"meta": meta, "count": len(entries), "entries": entries}


@app.get("/api/knowledge/{package_id}/passages", dependencies=[Depends(auth.require_admin)])
def knowledge_passages(package_id: str, page: int = Query(1, ge=1),
                      language: Literal["ar", "en"] | None = None) -> dict:
    try:
        passages = assistant.indexed_source_passages(package_id)
    except SearchVerificationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if passages is None:
        raise HTTPException(status_code=404, detail="No active indexed source")
    counts = {lang: sum(row["lang"] == lang for row in passages) for lang in ("ar", "en")}
    matching = [row for row in passages if not language or row["lang"] == language]
    size = 10
    start = (page - 1) * size
    return {"page": page, "page_size": size, "count": len(matching), "languages": counts,
            "passages": matching[start:start + size]}


@app.post("/api/knowledge", status_code=201, dependencies=[Depends(auth.require_admin)])
def knowledge_add(body: KnowledgeIn) -> dict:
    if not (body.title_ar.strip() or body.title_en.strip()):
        raise HTTPException(status_code=422, detail="Provide title_ar or title_en")
    if not (body.summary_ar.strip() or body.summary_en.strip() or body.details_ar.strip() or body.details_en.strip()):
        raise HTTPException(status_code=422, detail="Provide a summary or details")
    if body.draft:
        _check_knowledge_dates(body.effective_date, body.expiry_date)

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
    elif body.replaces:
        pid = "custom-" + uuid.uuid4().hex[:12]
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", title_en.lower()).strip("-")[:40]
        pid = "custom-" + (slug or uuid.uuid4().hex[:8])
    kw_ar, kw_en = _as_list(body.keywords_ar), _as_list(body.keywords_en)
    pkg = FacilitationPackage(
        id=pid, category=body.category or "custom", title_ar=title_ar, title_en=title_en,
        source_reference_ar=ref_ar or "مدخل إداري مضاف يدويًا", source_reference_en=ref_en or "Admin-added entry",
        source_url=body.source_url or "https://www.eta.gov.eg/", effective_date=body.effective_date,
        expiry_date=body.expiry_date, summary_ar=sum_ar, summary_en=sum_en, details_ar=det_ar, details_en=det_en,
        keywords_ar=kw_ar or [title_ar], keywords_en=kw_en or [title_en],
        follow_ups_ar=_as_list(body.follow_ups_ar), follow_ups_en=_as_list(body.follow_ups_en), source="custom",
        document_type=body.document_type)
    _save_knowledge(pkg, draft=body.draft, replaces=body.replaces)
    if body.draft:
        return {**_pkg_view(pkg, date.today()), "status": "draft"}
    assistant.reload()
    return _pkg_view(pkg, date.today())


@app.patch("/api/knowledge/{package_id}", dependencies=[Depends(auth.require_admin)])
def knowledge_edit(package_id: str, body: KnowledgeDraftEdit) -> dict:
    fields = body.model_dump(exclude_unset=True)
    for key, value in fields.items():
        if key.startswith(("keywords_", "follow_ups_")):
            fields[key] = _as_list(value)
        elif isinstance(value, str):
            fields[key] = value.strip()
    if "effective_date" in fields:
        fields["effective_date"] = _opt_date(fields["effective_date"], "effective_date") or ""
    if "expiry_date" in fields:
        fields["expiry_date"] = _opt_date(fields["expiry_date"], "expiry_date")
    if fields.get("source_url"):
        try:
            url = urlsplit(fields["source_url"])
            valid_url = url.scheme in {"http", "https"} and bool(url.hostname)
        except ValueError:
            valid_url = False
        if not valid_url:
            raise HTTPException(status_code=422, detail="Provide a valid HTTP or HTTPS source URL")

    try:
        status, pkg = store.edit_knowledge_draft(package_id, fields)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if status == "missing":
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    if pkg is None:
        raise HTTPException(status_code=409, detail="This draft changed or is no longer available to edit")
    return {**_pkg_view(pkg, date.today()), "status": status}


class KnowledgeStatusIn(BaseModel):
    status: Literal["draft", "review", "published", "superseded"]


class DraftRetrievalIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    language: Literal["ar", "en"]


@app.post("/api/knowledge/{package_id}/metadata-suggestions", dependencies=[Depends(auth.require_admin)])
def knowledge_metadata_suggestions(package_id: str) -> dict:
    status, pkg, _ = store.draft_source(package_id)
    if status == "missing":
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    if status != "draft" or pkg is None:
        raise HTTPException(status_code=409, detail="Return the source to draft to edit its metadata")
    return suggest_metadata(pkg, assistant.adapter)


@app.post("/api/knowledge/{package_id}/retrieval-preview", dependencies=[Depends(auth.require_admin)])
def knowledge_retrieval_preview(package_id: str, body: DraftRetrievalIn) -> dict:
    status, pkg, replaces = store.draft_source(package_id)
    if status == "missing":
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    if pkg is None:
        raise HTTPException(status_code=409, detail="Retrieval preview is available for drafts and sources in review")
    query = _REDACTED.sub(" ", mask_pii(body.query).text).strip()
    if not query or not re.search(r"\w", query):
        raise HTTPException(status_code=422, detail="Enter a test question")
    try:
        return assistant.preview_draft(pkg, replaces, query, body.language)
    except SearchVerificationError as exc:
        raise HTTPException(status_code=503, detail="Could not build the draft search preview. Try again.") from exc


@app.patch("/api/knowledge/{package_id}/status", dependencies=[Depends(auth.require_admin)])
def knowledge_status(package_id: str, body: KnowledgeStatusIn) -> dict:
    search = None
    superseded_id = None
    try:
        if body.status == "published":
            status, search, superseded_id = assistant.publish(package_id)
        else:
            status = store.transition_knowledge(package_id, body.status)
    except ReplacementConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SearchVerificationError as exc:
        log.warning("Publication verification failed for %s: %s", package_id, exc)
        raise HTTPException(status_code=503, detail={"error": "search_verification_failed",
                                                     "message": "Search verification failed. Check the source status and retry."}) from exc
    if status == "missing":
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    if status != body.status:
        raise HTTPException(status_code=409, detail="This status change is unavailable")
    result = {"id": package_id, "status": status}
    if search:
        result["search"] = search
    if superseded_id:
        result["replacement"] = next(link for link in store.knowledge_replacements() if link["replacement_id"] == package_id)
    return result


@app.delete("/api/knowledge/{package_id}/replacement", dependencies=[Depends(auth.require_admin)])
def knowledge_unlink_replacement(package_id: str) -> dict:
    if not store.unlink_replacement(package_id):
        raise HTTPException(status_code=409, detail="This replacement can no longer be unlinked")
    return {"id": package_id, "unlinked": True}


@app.delete("/api/knowledge/{package_id}", dependencies=[Depends(auth.require_admin)])
def knowledge_delete(package_id: str) -> dict:
    if not _delete_unlinked_source(package_id):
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


def _ticket_staff(request: Request, response: Response, x_role_token: str | None = Header(default=None)) -> auth.StaffIdentity:
    identity = auth.staff_identity(x_role_token, local_demo=_local_demo(request))
    if not identity or identity.role not in {"support", "superadmin"}:
        raise HTTPException(status_code=403 if x_role_token else 401, detail={"error": "forbidden"})
    response.headers["Cache-Control"] = "no-store"
    return identity


def _ticket_supervisor(staff: auth.StaffIdentity = Depends(_ticket_staff)) -> auth.StaffIdentity:
    if staff.role != "superadmin":
        raise HTTPException(status_code=403, detail={"error": "forbidden"})
    return staff


def _followup_available() -> bool:
    return os.environ.get("SUPPORT_APPROVED_FOLLOWUP") == "1"


def _queue_metrics(tickets: list) -> dict:
    active = [t for t in tickets if t.status in {"new", "in_progress", "waiting"}]
    now = datetime.now(timezone.utc)
    ages = [(now - datetime.fromisoformat(t.created_at)).total_seconds() for t in active]
    first_actions = [(datetime.fromisoformat(t.first_action_at) - datetime.fromisoformat(t.created_at)).total_seconds()
                     for t in tickets if t.first_action_at]
    return {"open": len(active), "unassigned": sum(t.owner_id is None for t in active),
            "oldest_minutes": int(max(0, max(ages)) // 60) if ages else None,
            "median_first_action_minutes": int(median(first_actions) // 60) if first_actions else None}


def _staff_ticket(ticket, staff: auth.StaffIdentity) -> dict:
    data = ticket.to_dict(staff=True)
    data.pop("session_id")
    data.pop("crm_reference")
    data["summary"] = _ticket_summary(ticket.summary)
    if not ticket.owner_id and staff.role != "superadmin":
        data["owner"] = ""
    return data


def _ticket_summary(summary: str) -> str:
    lines = [line for line in summary.splitlines() if not line.startswith(("Session: ", "الجلسة: "))]
    return redact_ticket_text("\n".join(lines))


@app.get("/api/escalations")
def escalations_list(request: Request, staff: auth.StaffIdentity = Depends(_ticket_staff)) -> dict:
    supervisor = staff.role == "superadmin"
    items = store.list_tickets(None if supervisor else staff.id)
    result = {"count": len(items), "tickets": [_staff_ticket(t, staff) for t in items],
              "followup_available": _followup_available()}
    if supervisor:
        agents = store.list_staff("support", active_only=True)
        if _local_demo(request):
            agents.append({"id": auth.DEMO_SUPPORT.id, "name": auth.DEMO_SUPPORT.name})
        result.update(agents=agents, metrics=_queue_metrics(items))
    return result


def _ticket_or_404(ticket_id: str, staff: auth.StaffIdentity):
    t = store.get_ticket(ticket_id)
    if not t or (staff.role == "support" and not store.can_read_ticket(t, staff.id)):
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


@app.get("/api/escalations/{ticket_id}")
def escalation_get(ticket_id: str, staff: auth.StaffIdentity = Depends(_ticket_staff)) -> dict:
    return _staff_ticket(_ticket_or_404(ticket_id, staff), staff)


@app.get("/api/escalations/{ticket_id}/receipt")
def escalation_receipt(ticket_id: str, response: Response, x_ticket_receipt: str = Header(default="", max_length=128)) -> dict:
    response.headers["Cache-Control"] = "no-store"
    ticket = store.ticket_by_receipt(ticket_id, x_ticket_receipt)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found", headers={"Cache-Control": "no-store"})
    return {**ticket.to_dict(), "lang": ticket.lang}


class TicketEditIn(BaseModel):
    action: Literal["claim", "assign", "note", "wait", "resume", "resolve", "reopen", "flag"]
    version: int = Field(ge=0)
    assignee: str | None = Field(default=None, max_length=80)
    note: str = Field(default="", max_length=2000)
    category: Literal["missing_guidance", "outdated_guidance", "unclear_guidance"] | None = None


@app.get("/api/escalations/{ticket_id}/workspace")
def escalation_workspace(ticket_id: str, staff: auth.StaffIdentity = Depends(_ticket_staff)) -> dict:
    ticket = _ticket_or_404(ticket_id, staff)
    return {"ticket": _staff_ticket(ticket, staff), "activity": store.ticket_activity(ticket)}


@app.patch("/api/escalations/{ticket_id}/workspace")
def escalation_edit(ticket_id: str, body: TicketEditIn, request: Request,
                    staff: auth.StaffIdentity = Depends(_ticket_staff)) -> dict:
    supervisor = staff.role == "superadmin"
    if not supervisor and body.action in {"assign", "reopen"}:
        raise HTTPException(status_code=403, detail={"error": "forbidden"})
    note = redact_ticket_text(body.note.strip())
    if body.action in {"note", "resolve"} and not _HAS_WORD.search(_REDACTED.sub(" ", note)):
        raise HTTPException(status_code=422, detail={"error": "ticket_note_required"})
    try:
        ticket = store.act_on_ticket(ticket_id, actor_id=staff.id, actor=staff.name, supervisor=supervisor,
            action=body.action, version=body.version, assignee=body.assignee, note=note,
            category=body.category, allow_demo=_local_demo(request), allow_waiting=_followup_available())
    except TicketConflict as exc:
        raise HTTPException(status_code=409, detail={"error": str(exc)}) from exc
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return {"ticket": _staff_ticket(ticket, staff), "activity": store.ticket_activity(ticket)}


@app.get("/api/escalations/{ticket_id}/download")
def escalation_download(ticket_id: str, staff: auth.StaffIdentity = Depends(_ticket_staff)) -> PlainTextResponse:
    t = _ticket_or_404(ticket_id, staff)
    return PlainTextResponse(_ticket_summary(t.summary), headers={"Content-Disposition": 'attachment; filename="%s.txt"' % t.id,
                                                "Cache-Control": "no-store"})


@app.post("/api/escalations/{ticket_id}/handoff", dependencies=[Depends(_ticket_supervisor)])
def escalation_handoff(ticket_id: str) -> None:
    raise HTTPException(status_code=410, detail="Use the Customer Support inbox to assign tickets")


class StaffAccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    role: Literal["support", "admin", "superadmin"] = "support"


@app.get("/api/support/accounts", dependencies=[Depends(_ticket_supervisor)])
def support_accounts() -> dict:
    return {"accounts": store.list_staff()}


@app.post("/api/support/accounts", status_code=201)
def create_support_account(body: StaffAccountIn, response: Response,
                           staff: auth.StaffIdentity = Depends(_ticket_supervisor)) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Staff name is required")
    account, access_token = store.create_staff(name, body.role, staff.id)
    response.headers["Cache-Control"] = "no-store"
    return {"account": account, "access_token": access_token}


@app.post("/api/support/accounts/{staff_id}/disable", status_code=204)
def disable_support_account(staff_id: str, staff: auth.StaffIdentity = Depends(_ticket_supervisor)) -> None:
    if staff_id == staff.id:
        raise HTTPException(status_code=409, detail="You cannot disable the account you are using")
    if not store.disable_staff(staff_id, actor_id=staff.id, actor=staff.name):
        raise HTTPException(status_code=404, detail="Staff account not found")


@app.get("/api/support/knowledge-gaps", dependencies=[Depends(auth.require_admin)])
def support_knowledge_gaps() -> dict:
    return {"categories": store.knowledge_gap_counts()}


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


def _check_knowledge_dates(effective_date: str | None, expiry_date: str | None) -> None:
    if effective_date and expiry_date and date.fromisoformat(expiry_date) < date.fromisoformat(effective_date):
        raise HTTPException(status_code=422, detail="Expiry date must be on or after the effective date")


def _duplicate_error(exc: DuplicateSource) -> HTTPException:
    return HTTPException(status_code=409, detail={"error": "duplicate_source", "message": str(exc), "matches": exc.matches})


def _check_source_duplicates(identities: list[SourceIdentity], acknowledged: list[str]) -> None:
    try:
        store.check_source_duplicates(identities, acknowledged)
    except DuplicateSource as exc:
        raise _duplicate_error(exc) from exc


def _save_knowledge(pkg: FacilitationPackage, *, draft: bool, replaces: str | None, source: dict | None = None,
                    identities: list[SourceIdentity] | None = None, acknowledged: list[str] | None = None) -> None:
    try:
        created = store.create_knowledge(pkg, draft=draft, source=source, replaces=replaces,
                                         identities=identities, acknowledged=acknowledged)
    except DuplicateSource as exc:
        raise _duplicate_error(exc) from exc
    except ReplacementConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not created:
        raise HTTPException(status_code=409, detail="A knowledge entry with this ID already exists")


def _delete_unlinked_source(package_id: str) -> bool:
    try:
        return store.delete_package(package_id)
    except ReplacementConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _ingest(*, title: str, text: str, source_url: str, kind: str, method: str, filename: str | None,
            effective_date: str | None, expiry_date: str | None, draft: bool, replaces: str | None,
            identities: list[SourceIdentity], acknowledged: list[str], source_pages: int | None = None) -> dict:
    if draft:
        _check_knowledge_dates(effective_date, expiry_date)
    try:
        pkg, passages = ingest.build_package(title=title, text=text, source_url=source_url, kind=kind, method=method,
                                             effective_date=effective_date or "", expiry_date=expiry_date)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    pkg.source_pages = source_pages
    stats = {"package_id": pkg.id, "kind": kind, "title": pkg.title_en, "source_url": source_url, "filename": filename,
             "method": method, "ocr_used": method == "ocr", "chars": len(text.strip()), "chunks": passages,
             "status": "draft" if draft else "indexed"}
    keys = identities + [key for key in (url_identity(source_url), text_identity(pkg.details_en)) if key]
    _save_knowledge(pkg, draft=draft, replaces=replaces, source=stats, identities=keys, acknowledged=acknowledged)
    if draft:
        return {**stats, "indexed_vectors": 0}
    assistant.reload()  # embeds and persists the new passages
    stats["indexed_vectors"] = store.count_chunks(pkg.id)
    return stats


@app.post("/api/admin/upload", status_code=201, dependencies=[Depends(auth.require_admin)])
async def admin_upload(file: UploadFile = File(...), title: str = Form(""), effective_date: str = Form(""),
                       expiry_date: str = Form(""), draft: bool = Form(False),
                       replaces: str | None = Form(None, max_length=64),
                       acknowledged_duplicates: list[str] | None = Form(None)) -> dict:
    eff, exp = _opt_date(effective_date, "effective_date"), _opt_date(expiry_date, "expiry_date")
    data = await file.read(ingest.MAX_FILE_BYTES + 1)
    name = file.filename or "upload"
    acknowledged = acknowledged_duplicates or []
    identities = []
    if 0 < len(data) <= ingest.MAX_FILE_BYTES and Path(name).suffix.lower() in ingest.FILE_TYPES:
        identities.append(file_identity(data))
        _check_source_duplicates(identities, acknowledged)
    try:
        text, method, pages = await run_in_threadpool(ingest.extract_file_source, name, data)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    safe_name = re.sub(r"[^\w.\- ]+", "_", Path(name).name)[:120]
    return _ingest(title=title or Path(safe_name).stem, text=text, source_url="upload://" + safe_name, kind="upload",
                   method=method, filename=safe_name, effective_date=eff, expiry_date=exp, draft=draft, replaces=replaces,
                   identities=identities, acknowledged=acknowledged, source_pages=pages)


@app.post("/api/admin/url", status_code=201, dependencies=[Depends(auth.require_admin)])
def admin_url(body: UrlIngestIn) -> dict:
    eff, exp = _opt_date(body.effective_date, "effective_date"), _opt_date(body.expiry_date, "expiry_date")
    identities = [key] if (key := url_identity(body.url)) else []
    _check_source_duplicates(identities, body.acknowledged_duplicates)
    try:
        title, text, method, final, pages = ingest.extract_url_source(body.url, transport=URL_TRANSPORT)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return _ingest(title=body.title or title or final, text=text, source_url=final, kind="url", method=method,
                   filename=None, effective_date=eff, expiry_date=exp, draft=body.draft, replaces=body.replaces,
                   identities=identities, acknowledged=body.acknowledged_duplicates, source_pages=pages)


@app.get("/api/admin/sources", dependencies=[Depends(auth.require_admin)])
def admin_sources() -> dict:
    items = store.list_admin_sources()
    for it in items:
        it["indexed_vectors"] = store.count_chunks(it["package_id"])
    return {"count": len(items), "sources": items}


@app.delete("/api/admin/sources/{package_id}", dependencies=[Depends(auth.require_admin)])
def admin_source_delete(package_id: str) -> dict:
    if not package_id.startswith("admin-") or not _delete_unlinked_source(package_id):
        raise HTTPException(status_code=404, detail="Admin source not found")
    assistant.reload()
    return {"deleted": package_id}


# ---------------------------------------------------------------- super admin: statistics dashboard
@app.get("/api/stats", dependencies=[Depends(auth.require_superadmin)])
def stats(period: Literal["day", "week", "month", "year"] = "week") -> dict:
    return analytics.period_stats(store, period)
