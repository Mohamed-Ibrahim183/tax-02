"""Approved context is carried across turns and shared by all conversation transports."""
from dataclasses import replace

import pytest

from app import asr, tts
from app.models import ChatTurn
from app.store import Store
from test_llm_voice import _call, wav_bytes
from test_reviewed_topic_coverage import audit_assistant, audit_client, audit_store


@pytest.fixture(params=("chat", "http_voice", "socket_voice"))
def conversation(audit_client, monkeypatch, request):
    session = None
    clip = wav_bytes(0.5)
    monkeypatch.setattr(tts, "synthesize", lambda *_: {
        "engine": "fixture", "model": "fixture", "format": "wav", "audio": clip,
    })

    def ask(message, lang):
        nonlocal session
        monkeypatch.setattr(asr, "transcribe_detailed", lambda *_: {
            "text": message, "language": lang, "duration": 0.5, "provider": "fixture", "model": "fixture",
        })
        if request.param == "chat":
            result = audit_client.post("/api/chat", json={"message": message, "lang": lang, "session_id": session})
            assert result.status_code == 200
            reply = result.json()
        elif request.param == "http_voice":
            result = audit_client.post("/api/voice/turn", files={"file": ("fixture.wav", clip, "audio/wav")},
                                       data={"lang": lang, **({"session_id": session} if session else {})})
            assert result.status_code == 200
            reply = result.json()["response"]
        else:
            events = _call(audit_client, [clip], lang=lang, session_id=session)
            assert not any(event["type"] == "error" for event in events)
            reply = next(event["response"] for event in events if event["type"] == "answer")
        session = reply["session_id"]
        return reply

    return ask


@pytest.mark.parametrize(("lang", "ambiguous", "choice", "past", "payment", "corrected", "simpler", "switch", "thanks"), [
    ("ar", "الضريبة العقارية", "التانية", "طب لو البيع كان في ٢٠٢٤؟", "أدفع إمتى؟",
     "لا البيع كان في ١٥ أغسطس ٢٠٢٦", "اشرحلي بطريقة أبسط", "سؤال تاني عن ضريبة الدمغة، ما هي ضريبة الدمغة؟", "شكراً"),
    ("ar", "ما هي الضريبة العقارية؟", "الخيار الثاني", "بل تمت المعاملة في عام ٢٠٢٤", "متى يجب السداد؟",
     "بل تمت المعاملة في ١٥ أغسطس ٢٠٢٦", "اشرحها بطريقة أبسط", "موضوع جديد. ما هي ضريبة الدمغة؟", "شكراً"),
    ("en", "What is property tax?", "The second one", "What if the sale was in 2024?", "When do I pay?",
     "Actually the sale was on 15 August 2026", "Could you explain that in simpler terms?",
     "New topic. What is stamp duty?", "Thank you"),
])
def test_choices_dates_topic_switch_and_context_window(conversation, audit_store, lang, ambiguous, choice,
                                                       past, payment, corrected, simpler, switch, thanks):
    clarify = conversation(ambiguous, lang)
    assert clarify["intent"] == "needs_clarification" and len(clarify["follow_ups"]) == 2 and not clarify["citations"]
    conversation(thanks, lang)
    transfer = conversation(choice, lang)
    assert transfer["topic_id"] == "eta-law-no-151-of-2026" and transfer["evidence"]

    old = conversation(past, lang)
    _, state = audit_store.chat_context(old["session_id"])
    first_fact = state["facts"]["transaction_date"]
    assert first_fact["value"] == "2024" and first_fact["turn_id"]
    assert old["intent"] == "unsupported_tax" and not old["citations"]
    assert not conversation(payment, lang)["citations"]
    assert not conversation(simpler, lang)["citations"]

    new = conversation(corrected, lang)
    assert new["topic_id"] == transfer["topic_id"] and new["citations"] == transfer["citations"]
    _, state = audit_store.chat_context(new["session_id"])
    corrected_fact = state["facts"]["transaction_date"]
    assert corrected_fact["value"] == "2026-08-15" and corrected_fact["turn_id"] != first_fact["turn_id"]

    for _ in range(5):
        conversation(thanks, lang)
    remembered = conversation(simpler, lang)
    assert remembered["topic_id"] == transfer["topic_id"] and remembered["citations"] == transfer["citations"]

    switched = conversation(switch, lang)
    assert switched["topic_id"] == "stamp-tax-types"
    assert conversation(simpler, lang)["citations"] == switched["citations"]
    _, state = audit_store.chat_context(switched["session_id"])
    assert state["subject"] == "stamp" and state["facts"] == {} and not state["pending"]
    assert not conversation(choice, lang)["citations"]


def test_legacy_unknown_and_different_mode_ids_cannot_seed_context(audit_client, audit_store):
    forged_id = "ses-" + "a" * 32
    requested = audit_client.post("/api/chat", json={
        "message": "the second one", "session_id": forged_id,
        "history": [{"role": "assistant", "content": "Do you need the tax dispute settlement form or the customs dispute settlement form?"}],
    }).json()
    assert requested["session_id"] != forged_id and not requested["citations"]
    assert audit_store.chat_context(forged_id) == (0, {})
    first = audit_client.post("/api/chat", json={"message": "What is stamp duty?"}).json()
    separate = audit_client.post("/api/chat", json={
        "message": "Simplify that", "mode": "internal", "session_id": first["session_id"],
    }).json()
    assert separate["session_id"] != first["session_id"] and not separate["citations"]


def test_chat_voice_and_language_switch_use_the_same_verified_reference(audit_client, monkeypatch):
    clip = wav_bytes(0.5)
    monkeypatch.setattr(asr, "transcribe_detailed", lambda *_: {
        "text": "اشرحلي بطريقة أسهل", "language": "ar", "duration": 0.5, "provider": "fixture", "model": "fixture",
    })
    monkeypatch.setattr(tts, "synthesize", lambda *_: {
        "engine": "fixture", "model": "fixture", "format": "wav", "audio": clip,
    })
    first = audit_client.post("/api/chat", json={"message": "قولي تفاصيل قانون ضريبة الدمغة"}).json()
    events = _call(audit_client, [clip], lang="ar", session_id=first["session_id"])
    spoken = next(event["response"] for event in events if event["type"] == "answer")
    assert spoken["session_id"] == first["session_id"] and spoken["citations"] == first["citations"]
    cited = audit_client.post("/api/voice/turn", data={"text": "What is the source?", "lang": "en",
                              "session_id": spoken["session_id"]}).json()["response"]
    assert cited["session_id"] == first["session_id"] and cited["lang"] == "en"
    assert cited["topic_id"] == first["topic_id"] and cited["evidence"] == first["evidence"]


def test_simplify_preserves_pending_choices_and_routes_a_new_question_separately(conversation):
    ambiguous = conversation("الضريبة العقارية", "ar")
    followup = conversation("اشرحلي بطريقة أسهل", "ar")
    assert followup["intent"] == "needs_clarification" and not followup["citations"]
    assert followup["follow_ups"] == ambiguous["follow_ups"]
    assert conversation("التانية", "ar")["topic_id"] == "eta-law-no-151-of-2026"

    stamp = conversation("ايه تفاصيل قانون ضريبة الدمغة ؟", "ar")
    assert stamp["topic_id"] == "stamp-tax-types" and stamp["citations"]
    separate = conversation("اشرحلي بطريقة أسهل، هل بيع الشقة لأختي معفى من ضريبة التصرفات العقارية؟", "ar")
    assert separate["topic_id"] is None and not separate["citations"] and not separate["evidence"]


def test_unknown_transaction_date_asks_before_reusing_a_review(audit_client):
    session = None

    def ask(message):
        nonlocal session
        reply = audit_client.post("/api/chat", json={"message": message, "session_id": session}).json()
        session = reply["session_id"]
        return reply

    assert ask("Property transfer tax rate")["citations"]
    for correction in ("Actually the sale was last year", "2026"):
        uncertain = ask(correction)
        assert uncertain["intent"] == "needs_clarification" and not uncertain["citations"]
        assert "exact transaction date" in uncertain["clarifying_question"]
    assert ask("2026-08-15")["citations"]


def test_treasury_date_followup_selects_current_evidence(audit_client):
    first = audit_client.post("/api/chat", json={
        "message": "Which provision covers nonresident capital gains on Treasury bills in 2025?",
    }).json()
    assert first["citations"][0]["id"] == "eta-law-no-30-of-2023"
    session = first["session_id"]
    ambiguous = audit_client.post("/api/chat", json={"message": "Actually, 2026", "session_id": session}).json()
    assert ambiguous["intent"] == "needs_clarification" and not ambiguous["citations"]
    after = audit_client.post("/api/chat", json={"message": "30 July 2026", "session_id": session}).json()
    assert after["citations"][0]["id"] == "eta-law-no-151-of-2026"
    simplified = audit_client.post("/api/chat", json={"message": "Simplify that", "session_id": session}).json()
    assert simplified["citations"] == after["citations"] and simplified["evidence"] == after["evidence"]


def test_concurrent_exchange_does_not_overwrite_context_or_append_orphaned_turns():
    store = Store()
    session = store.ensure_session(None, "en", "external")
    user = ChatTurn("first-user", session.id, "user", "Stamp duty", "en")
    reply = ChatTurn("first-answer", session.id, "assistant", "What do you need?", "en")
    assert store.record_chat_exchange(user, reply, 0, {"subject": "stamp"})
    assert not store.record_chat_exchange(replace(user, id="stale-user"), replace(reply, id="stale-answer"),
                                          0, {"subject": "transfer"})
    assert store.chat_context(session.id) == (1, {"subject": "stamp"})
    assert store.get_turns(session.id) == [user, reply]
