"""Approved context is carried across turns and shared by all conversation transports."""
from dataclasses import replace
from datetime import date

import pytest

from app import asr, conversation_state, main, tts
from app.models import ChatTurn
from app.store import Store
from test_llm_voice import _call, wav_bytes
from test_reviewed_topic_coverage import audit_assistant, audit_client, audit_store, semantic_adapter, semantic_selection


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
            payload = result.json()
            reply = payload["response"]
            audio = payload["items"]
        else:
            events = _call(audit_client, [clip], lang=lang, session_id=session)
            assert not any(event["type"] == "error" for event in events)
            reply = next(event["response"] for event in events if event["type"] == "answer")
            assert [event["text"] for event in events if event["type"] == "delta"] == [reply["answer"]]
            audio = [event for event in events if event["type"] == "audio"]
        if request.param != "chat":
            sentences, _ = tts.split_sentences(reply["answer"], final=True)
            assert [item["text"] for item in audio] == sentences[:12]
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


@pytest.mark.parametrize(("lang", "question", "selection"), [
    ("ar", "الضريبة العقارية", "الضريبة السنوية على العقارات المبنية"),
    ("ar", "الضريبة العقارية", "الأولى"),
    ("en", "What is property tax?", "Annual tax on buildings"),
    ("en", "What is property tax?", "The first one"),
])
def test_annual_property_choice_serves_reviewed_assessment(conversation, lang, question, selection):
    first = conversation(question, lang)
    assert first["intent"] == "needs_clarification" and not first["citations"]
    reply = conversation(selection, lang)
    assert reply["intent"] == "tax_query" and reply["topic_id"] == "real-estate-mof-guide"
    assert reply["evidence"] and reply["citations"][0]["id"] == f"real-estate-mof-guide-{lang}"
    assert "2.5%" not in reply["answer"]


@pytest.mark.parametrize(("lang", "question", "simplify", "figure", "field", "clarification"), [
    ("ar", "الضريبة السنوية على العقارات المبنية", "اشرحلي بطريقة أبسط", "130000 سنويا",
     "القيمة الإيجارية السنوية", "جنب أنهي خانة"),
    ("en", "What is the annual tax on buildings?", "Explain that in simpler terms", "EGP 130,000 per year",
     "assessed annual rental value", "Which label"),
])
def test_assessment_keeps_numeric_reply_after_simplifying(conversation, lang, question, simplify, figure, field,
                                                       clarification):
    assert clarification not in conversation(figure, lang)["answer"]
    assessment = conversation(question, lang)
    simpler = conversation(simplify, lang)
    assert simpler["citations"] == assessment["citations"] and simpler["evidence"] == assessment["evidence"]
    assert len(simpler["answer"].split()) < len(assessment["answer"].split())
    reply = conversation(figure, lang)
    assert reply["intent"] == "needs_clarification" and clarification in reply["answer"]
    assert not reply["citations"] and len(reply["follow_ups"]) == 3
    labelled = conversation(field, lang)
    assert labelled["intent"] == "needs_clarification" and clarification not in labelled["answer"]


@pytest.mark.parametrize(("lang", "opening", "annual", "simplify", "rent", "rent_label", "base_label", "base", "correction"), [
    ("ar", "الضريبة العقارية", "الضريبة السنوية على العقارات المبنية", "اشرحلي بطريقة أبسط",
     "130000 سنويا", "القيمة الإيجارية السنوية", "وعاء الضريبة", "٩٠٬٠٠٠ جنيه", "وعاء الضريبة 85000 جنيه"),
    ("en", "What is property tax?", "Annual tax on buildings", "Explain that in simpler terms",
     "130,000 annually", "annual rental value", "taxable amount", "90,000 EGP", "tax base 85,000 EGP"),
])
@pytest.mark.parametrize("percent", (0, 100))
def test_assessment_remembers_rent_and_distinct_taxable_amount(
    conversation, audit_store, monkeypatch, lang, opening, annual, simplify, rent, rent_label,
    base_label, base, correction, percent,
):
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", str(percent))
    for turn in (opening, annual, simplify, rent, rent_label, base_label):
        reply = conversation(turn, lang)
    assert reply["intent"] == "needs_clarification" and base_label in reply["answer"].lower()
    result = conversation(base, lang)
    assert result["intent"] == "tax_query" and result["evidence"] and result["citations"]
    assert all(value in result["answer"] for value in ("130,000", "90,000", "9,000"))
    _, state = audit_store.chat_context(result["session_id"])
    assert state["facts"]["assessed_rent"]["value"] == "130000"
    assert state["facts"]["taxable_base"]["value"] == "90000"
    assert "assessment_unlabeled" not in state["facts"] and "assessment_expected" not in state["facts"]
    if percent:
        frame = conversation_state.load_snapshot(state[conversation_state.STATE_KEY]).active
        assert frame.facts["assessed_rent"].observation.value == "130000"
        assert frame.facts["taxable_base"].observation.value == "90000"
    revised = conversation(correction, lang)
    assert all(value in revised["answer"] for value in ("130,000", "85,000", "8,500"))
    stamp = conversation("موضوع جديد. ما هي ضريبة الدمغة؟" if lang == "ar" else "New topic. What is stamp duty?", lang)
    assert stamp["topic_id"] == "stamp-tax-types" and "130,000" not in stamp["answer"]
    ask_again = ("نرجع للضريبة السنوية على العقارات المبنية. كام الضريبة؟" if lang == "ar"
                 else "Back to the annual tax on buildings. How much is the tax?")
    resumed = conversation(ask_again, lang)
    assert resumed["intent"] == "tax_query" and resumed["citations"] == revised["citations"]
    assert all(value in resumed["answer"] for value in ("130,000", "85,000", "8,500"))
    assert "90,000" not in resumed["answer"]
    _, state = audit_store.chat_context(resumed["session_id"])
    assert state["facts"]["assessed_rent"]["value"] == "130000"
    assert state["facts"]["taxable_base"]["value"] == "85000"
    new_notice = conversation("موضوع جديد. " + annual if lang == "ar" else "New topic. " + annual, lang)
    assert "130,000" not in new_notice["answer"] and "85,000" not in new_notice["answer"]


@pytest.mark.parametrize("percent", (0, 100))
def test_revert_restores_previous_facts_and_history(audit_client, audit_store, monkeypatch, percent):
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", str(percent))

    def ask(message, session=None):
        response = audit_client.post("/api/chat", json={"message": message, "session_id": session, "lang": "en"})
        assert response.status_code == 200
        return response.json()

    initial = ask("Which form should I use for annual built property tax?")
    session = initial["session_id"]
    selected = ask("A residential unit", session)
    correction = ask("Actually it is not residential", session)
    changed = ask("It is a standalone commercial property", session)
    assert changed["topic_id"] == "real-estate-commercial-form"
    headers = {"X-Chat-Session": session}
    route = f"/api/chat/turns/{correction['user_turn_id']}"
    other = ask("Hello")["session_id"]
    assert audit_client.delete(route, headers={"X-Chat-Session": other}).status_code == 409
    old_revision, _ = audit_store.chat_context(session)
    result = audit_client.delete(route, headers=headers)
    assert result.status_code == 200
    history = result.json()["messages"]
    assert [row["id"] for row in history if row["role"] == "user"] == [initial["user_turn_id"], selected["user_turn_id"]]
    assert all("context_before" not in row for row in history)
    assert audit_client.delete(route, headers=headers).status_code == 409
    revision, state = audit_store.chat_context(session)
    assert revision == old_revision + 1 and state["facts"]["property_type"]["value"] == "residential"
    assert (conversation_state.STATE_KEY in state) == bool(percent)
    assert ask("Which form then?", session)["topic_id"] == "real-estate-residential-form"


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


def test_history_is_scoped_to_the_chat_and_restores_masked_turns(audit_client, audit_store):
    private_id = "29001011234567"
    first = audit_client.post("/api/chat", json={"message": f"What is property tax? My national ID is {private_id}"}).json()
    second = audit_client.post("/api/chat", json={"message": "What is stamp duty?"}).json()
    internal = audit_client.post("/api/chat", json={"message": "Hi", "mode": "internal"}).json()

    path = "/api/chat/history"
    headers = {"X-Chat-Session": first["session_id"]}
    assert audit_client.get(path).status_code == 404
    assert audit_client.get(path, headers={"X-Chat-Session": internal["session_id"]}).status_code == 404
    assert audit_client.get(path + "?mode=internal", headers=headers).status_code == 401

    response = audit_client.get(path, headers=headers)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert private_id not in response.text and "What is stamp duty?" not in response.text
    messages = response.json()["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant"]
    assert messages[0]["text"] == first["masked_message"]
    assert messages[1]["display"]["follow_ups"] == first["follow_ups"]
    assert messages[1]["display"]["citations"] == first["citations"]
    assert "What is stamp duty?" in audit_client.get(path, headers={"X-Chat-Session": second["session_id"]}).text

    for index in range(50):
        audit_store.new_turn(first["session_id"], "user", f"Older schema message {index}", "en")
    page = audit_client.get(path, headers=headers).json()
    assert len(page["messages"]) == 50
    assert audit_client.get(path, params={"before": page["before"]}, headers=headers).json() == {
        "messages": messages, "before": None,
    }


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


@pytest.mark.parametrize(("lang", "question", "pick", "withdraw", "conflict", "followup", "replacement"), [
    ("en", "Which form should I use for annual built property tax?", "First",
     "Actually it is not residential", "It is both a residential unit and a standalone commercial property",
     "Which form then?", "It is a standalone commercial property"),
    ("ar", "أقدم أنهي نموذج للضريبة العقارية السنوية؟", "الأولى",
     "لا مش سكنية", "هي وحدة سكنية وعقار تجاري مستقل في نفس الوقت",
     "أقدم أنهي نموذج؟", "عقار تجاري مستقل"),
])
def test_property_type_correction_requires_confirmation(conversation, lang, question, pick, withdraw,
                                                        conflict, followup, replacement):
    assert conversation(question, lang)["intent"] == "needs_clarification"
    assert conversation(pick, lang)["topic_id"] == "real-estate-residential-form"
    for message in (withdraw, followup, conflict, followup):
        reply = conversation(message, lang)
        assert reply["intent"] == "needs_clarification"
        assert not reply["citations"] and not reply["evidence"]
    assert conversation(replacement, lang)["topic_id"] == "real-estate-commercial-form"


@pytest.mark.parametrize(("lang", "question", "old", "switch", "resume", "conflict", "payment", "corrected"), [
    ("en", "Property transfer tax rate", "Actually the sale was in 2024", "New topic. What is stamp duty?",
     "Back to the property transfer tax. When do I pay?", "Actually the sale was in 2024 or 15 August 2026",
     "When do I pay?", "Actually the sale was on 15 August 2026"),
    ("ar", "نسبة ضريبة التصرفات العقارية كام؟", "البيع كان في ٢٠٢٤", "موضوع جديد. ما هي ضريبة الدمغة؟",
     "نرجع لضريبة التصرفات العقارية، أدفع إمتى؟", "البيع كان في ٢٠٢٤ أو ١٥ أغسطس ٢٠٢٦",
     "أدفع إمتى؟", "البيع كان في ١٥ أغسطس ٢٠٢٦"),
])
def test_return_to_dated_transfer_and_conflicting_dates(conversation, lang, question, old, switch,
                                                       resume, conflict, payment, corrected):
    original = conversation(question, lang)
    assert original["citations"]
    assert conversation(old, lang)["intent"] == "unsupported_tax"
    assert conversation(switch, lang)["topic_id"] == "stamp-tax-types"
    back = conversation(resume, lang)
    assert back["intent"] == "unsupported_tax" and not back["citations"]
    for message in (conflict, payment):
        reply = conversation(message, lang)
        assert reply["intent"] == "needs_clarification" and not reply["citations"] and not reply["evidence"]
    assert conversation(corrected, lang)["citations"] == original["citations"]


@pytest.mark.parametrize(("lang", "first", "question"), [
    ("en", "Property transfer tax rate", "Does that apply to the flat I received?"),
    ("ar", "نسبة ضريبة التصرفات العقارية كام؟", "هل ده ينطبق على الشقة اللي جت لي؟"),
])
def test_wrong_reviewed_topic_stays_unpublished(conversation, semantic_adapter, monkeypatch, lang, first, question):
    semantic_selection(monkeypatch, semantic_adapter, "fixed and proportional stamp tax", followup="new_question")
    assert conversation(first, lang)["topic_id"] == "eta-law-no-151-of-2026"
    match = semantic_adapter.match_reviewed_questions
    selections = []

    def record_selection(message, options):
        result = match(message, options)
        selections.append(result)
        return result

    monkeypatch.setattr(semantic_adapter, "match_reviewed_questions", record_selection)
    reply = conversation(question, lang)
    assert len(selections) == 1 and selections[0]["intent"] == "answer"
    assert not reply["topic_id"] and not reply["citations"] and not reply["evidence"]


@pytest.mark.parametrize(("lang", "question", "unrecognized", "old_date", "corrected", "confirmation"), [
    ("ar", "الضريبة العقارية", "الخيار الدني", "البيع كان في سنة 2024", "لا البيع كان في 15 اغسطس 2026",
     "ضريبة التصرفات العقارية. البيع كان في 15 أغسطس 2026. أدفع إمتى؟"),
    ("en", "What is property tax?", "Option tow", "The sale was in 2024", "Actually the sale was on 15 August 2026",
     "When do I pay property transfer tax if the sale was on 15 August 2026?"),
])
@pytest.mark.parametrize("pilot_percent", (0, 100))
def test_unresolved_property_choice_blocks_date_only_routing(
    conversation, semantic_adapter, monkeypatch, lang, question, unrecognized, old_date, corrected, confirmation, pilot_percent,
):
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", str(pilot_percent))
    monkeypatch.setattr(semantic_adapter, "complete", lambda *_: pytest.fail("Unresolved property choice reached the model"))
    initial = conversation(question, lang)
    assert len(initial["follow_ups"]) == 2
    for message in (unrecognized, old_date, corrected):
        reply = conversation(message, lang)
        assert reply["intent"] == "needs_clarification" and reply["follow_ups"] == initial["follow_ups"]
        assert not reply["topic_id"] and not reply["citations"] and not reply["evidence"]
    assert conversation(confirmation, lang)["topic_id"] == "eta-law-no-151-of-2026"


@pytest.mark.parametrize(("lang", "question", "property_type", "topic"), [
    ("ar", "أقدم أنهي نموذج للضريبة العقارية السنوية؟", "وحدة سكنية", "real-estate-residential-form"),
    ("en", "Which form should I use for annual built property tax?", "A standalone commercial property",
     "real-estate-commercial-form"),
])
def test_property_form_requires_unit_type_before_model_selection(
    conversation, semantic_adapter, monkeypatch, lang, question, property_type, topic,
):
    monkeypatch.setattr(semantic_adapter, "complete", lambda *_: pytest.fail("Missing property type reached the model"))
    reply = conversation(question, lang)
    assert reply["intent"] == "needs_clarification" and len(reply["follow_ups"]) == 2
    assert not reply["topic_id"] and not reply["citations"] and not reply["evidence"]
    selected = conversation(property_type, lang)
    assert selected["topic_id"] == topic and selected["citations"]


@pytest.mark.parametrize(("lang", "first", "exception"), [
    ("en", "Property transfer tax rate", "Does it apply if my sister inherited the flat?"),
    ("ar", "نسبة ضريبة التصرفات العقارية كام؟", "هل ده ينطبق لو أختي ورثت الشقة؟"),
])
def test_transfer_exception_cannot_replay_general_answer(
    conversation, semantic_adapter, monkeypatch, lang, first, exception,
):
    semantic_selection(monkeypatch, semantic_adapter, "total transfer value", followup="source")
    assert conversation(first, lang)["topic_id"] == "eta-law-no-151-of-2026"
    reply = conversation(exception, lang)
    assert reply["intent"] == "unsupported_tax" and not reply["citations"] and not reply["evidence"]


@pytest.fixture
def shadow_observations(monkeypatch):
    monkeypatch.setenv("TAX_AI_CONVERSATION_SHADOW", "1")
    observed = []

    def capture(result, **metadata):
        observed.append((result, metadata))

    monkeypatch.setattr(conversation_state, "log_comparison", capture)
    return observed


@pytest.mark.parametrize(("lang", "question", "old", "conflict", "correction", "switch", "resume"), [
    ("en", "Property transfer tax rate", "Actually the sale was in 2024",
     "Actually the sale was in 2024 or 15 August 2026", "Actually the sale was on 15 August 2026",
     "New topic. What is stamp duty?", "Back to the property transfer tax. When do I pay?"),
    ("ar", "نسبة ضريبة التصرفات العقارية كام؟", "البيع كان في ٢٠٢٤",
     "البيع كان في ٢٠٢٤ أو ١٥ أغسطس ٢٠٢٦", "البيع كان في ١٥ أغسطس ٢٠٢٦",
     "موضوع جديد. ما هي ضريبة الدمغة؟", "نرجع لضريبة التصرفات العقارية، أدفع إمتى؟"),
])
@pytest.mark.parametrize("pilot", [False, True], ids=["shadow", "pilot"])
def test_shadow_date_correction_switch_and_resume(
    conversation, shadow_observations, request, monkeypatch, pilot, lang, question, old, conflict, correction, switch, resume,
):
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100" if pilot else "0")
    replies = [conversation(message, lang) for message in (question, old, conflict, correction, switch, resume)]
    first, past, ambiguous, corrected, switched, resumed = [result for result, _ in shadow_observations]
    assert first.transition == "start"
    past_date = past.state.active.facts["transaction_date"]
    assert past_date.observation.value == "2024"
    competing = ambiguous.state.active.facts["transaction_date"]
    assert competing.observation.status == "conflicting" and competing.supersedes == past_date.turn_id
    corrected_date = corrected.state.active.facts["transaction_date"]
    assert corrected_date.observation.value == "2026-08-15"
    assert corrected_date.supersedes == competing.turn_id
    assert switched.transition == "switch" and switched.state.active.subject == "stamp"
    assert switched.state.active.facts == {}
    assert resumed.transition == "resume" and resumed.state.active.anchor == first.state.active.anchor
    assert "deadline" in resumed.state.active.actions
    assert resumed.state.active.facts["transaction_date"] == corrected_date
    assert not any(result.differences for result, _ in shadow_observations)
    assert replies[2]["intent"] == "needs_clarification" and not replies[2]["citations"]
    assert replies[4]["topic_id"] == "stamp-tax-types"
    assert replies[5]["citations"] == replies[3]["citations"]
    transport = request.node.callspec.params["conversation"]
    expected = "websocket_voice" if transport == "socket_voice" else transport
    assert {(metadata["transport"], metadata["lang"]) for _, metadata in shadow_observations} == {(expected, lang)}


@pytest.mark.parametrize(("lang", "question", "pick", "withdrawal", "correction", "switch", "resume"), [
    ("en", "Which form should I use for annual built property tax?", "First", "Actually it is not residential",
     "It is a standalone commercial property", "New topic. What is stamp duty?",
     "Back to annual built property tax. Which form should I use?"),
    ("ar", "أقدم أنهي نموذج للضريبة العقارية السنوية؟", "الأولى", "لا مش سكنية",
     "عقار تجاري مستقل", "موضوع جديد. ما هي ضريبة الدمغة؟",
     "نرجع للضريبة العقارية السنوية، أقدم أنهي نموذج؟"),
])
@pytest.mark.parametrize("pilot", [False, True], ids=["shadow", "pilot"])
def test_shadow_resumes_non_date_facts(
    conversation, shadow_observations, audit_store, monkeypatch, pilot, lang, question, pick, withdrawal,
    correction, switch, resume,
):
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100" if pilot else "0")
    replies = [conversation(message, lang) for message in (question, pick, withdrawal, correction, switch, resume)]
    results = [result for result, _ in shadow_observations]
    picked = results[1].state.active.facts["property_type"]
    assert picked.observation.value == "residential"
    withdrawn = results[2].state.active.facts["property_type"]
    assert withdrawn.observation.status == "withdrawn" and withdrawn.supersedes == picked.turn_id
    corrected = results[3].state.active.facts["property_type"]
    assert corrected.observation.value == "standalone" and corrected.supersedes == withdrawn.turn_id
    assert results[4].state.active.subject == "stamp" and results[4].state.active.facts == {}
    resumed = results[-1]
    assert resumed.transition == "resume" and resumed.state.active.facts["property_type"] == corrected
    assert resumed.differences == ("facts",)
    assert replies[3]["topic_id"] == "real-estate-commercial-form"
    if pilot:
        assert replies[-1]["topic_id"] == "real-estate-commercial-form"
        assert replies[-1]["citations"] == replies[3]["citations"]
        _, saved = audit_store.chat_context(replies[-1]["session_id"])
        served = conversation_state.load_snapshot(saved[conversation_state.STATE_KEY])
        assert served.active.facts["property_type"] == corrected
        followup = conversation("Which form then?" if lang == "en" else "أقدم أنهي نموذج؟", lang)
        assert followup["topic_id"] == "real-estate-commercial-form" and followup["citations"]
    else:
        assert replies[-1]["intent"] == "needs_clarification" and not replies[-1]["citations"]


def test_pilot_admission_is_stable_for_new_conversation_ids():
    # A UUID suffix partitions the whole random range into stable cohorts.
    ids = [f"ses-{'0' * 24}{(2 * number + 1) * 2**32 // 200:08x}" for number in range(100)]
    assert [conversation_state.pilot_admits(session, 5) for session in ids] == [True] * 5 + [False] * 95


def test_pilot_rollback_switch_drops_enrollment_on_the_next_turn(audit_client, audit_store, monkeypatch, tmp_path):
    marker = tmp_path / "conversation-pilot-off"
    monkeypatch.setattr(main, "CONVERSATION_PILOT_STOP", marker)

    def ask(message, session=None):
        reply = audit_client.post("/api/chat", json={"message": message, "session_id": session})
        assert reply.status_code == 200
        return reply.json()

    def enrolled(reply):
        return conversation_state.STATE_KEY in audit_store.chat_context(reply["session_id"])[1]

    question = "Which form should I use for annual built property tax?"
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "0")
    existing = ask(question)
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100")
    assert not enrolled(ask("First", existing["session_id"]))
    pilot = ask(question)
    assert enrolled(pilot)
    session = pilot["session_id"]
    assert ask("Second", session)["topic_id"] == "real-estate-commercial-form"
    ask("New topic. What is stamp duty?", session)

    marker.touch()
    assert audit_client.get("/api/health").json()["conversation_pilot_percent"] == 0
    stopped = ask("Back to annual built property tax. Which form should I use?", session)
    assert stopped["intent"] == "needs_clarification" and not stopped["citations"]
    assert not enrolled(stopped) and not enrolled(ask(question))

    marker.unlink()
    assert audit_client.get("/api/health").json()["conversation_pilot_percent"] == 100
    assert not enrolled(ask("Which form then?", session))
    assert enrolled(ask(question))


@pytest.mark.parametrize(("lang", "first", "second", "switch", "resume", "followup"), [
    ("en", "Property transfer tax rate: the sale was in 2024",
     "New topic. Property transfer tax rate: the sale was on 15 August 2026", "New topic. What is stamp duty?",
     "Back to the property transfer tax. When do I pay?", "When do I pay?"),
    ("ar", "نسبة ضريبة التصرفات العقارية، البيع كان في ٢٠٢٤",
     "موضوع جديد. نسبة ضريبة التصرفات العقارية، البيع كان في ١٥ أغسطس ٢٠٢٦", "موضوع جديد. ما هي ضريبة الدمغة؟",
     "نرجع لضريبة التصرفات العقارية، أدفع إمتى؟", "أدفع إمتى؟"),
])
def test_pilot_keeps_ambiguous_resumption_citation_free(
    conversation, monkeypatch, lang, first, second, switch, resume, followup,
):
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100")
    for message in (first, second, switch):
        conversation(message, lang)
    for message in (resume, followup):
        reply = conversation(message, lang)
        assert reply["intent"] == "needs_clarification" and not reply["citations"] and not reply["evidence"]


def test_shadow_failure_keeps_serving_and_does_not_write(audit_client, audit_store, monkeypatch, caplog):
    message = "Property transfer tax rate"
    reads = []

    def fail(*args, **kwargs):
        reads.append(True)
        raise ValueError("private diagnostic")

    monkeypatch.setattr(audit_store, "replay_turns", fail)
    monkeypatch.delenv("TAX_AI_CONVERSATION_SHADOW", raising=False)
    normal = audit_client.post("/api/chat", json={"message": message}).json()
    assert not reads
    monkeypatch.setenv("TAX_AI_CONVERSATION_SHADOW", "1")
    shadow = audit_client.post("/api/chat", json={"message": message}).json()
    assert reads == [True] and "error=ValueError" in caplog.text
    assert "private diagnostic" not in caplog.text and shadow["session_id"] not in caplog.text
    ids = {"session_id", "user_turn_id"}
    assert {key: value for key, value in shadow.items() if key not in ids} == {
        key: value for key, value in normal.items() if key not in ids
    }
    assert audit_store.chat_context(shadow["session_id"])[0] == 1
    assert len(audit_store.get_turns(shadow["session_id"])) == 2


def test_shadow_read_stops_at_the_requested_committed_reply():
    store = Store()
    session = store.ensure_session(None, "en", "external")
    other = store.ensure_session(None, "en", "external")
    first = store.new_turn(session.id, "user", "Property transfer tax rate", "en")
    reply = store.new_turn(session.id, "assistant", "Reviewed answer", "en")
    store.new_turn(other.id, "user", "Different session", "en")
    store.new_turn(session.id, "user", "Later question", "en")
    assert [turn.id for turn, _ in store.replay_turns(session.id, reply.id, 64)] == [first.id, reply.id]
    assert not store.replay_turns(other.id, reply.id, 64)


@pytest.mark.parametrize(("lang", "first", "second", "switch", "resume"), [
    ("en", "Property transfer tax rate: the sale was in 2024",
     "New topic. Property transfer tax rate: the sale was in 2026", "New topic. What is stamp duty?",
     "Back to the property transfer tax. When do I pay?"),
    ("ar", "نسبة ضريبة التصرفات العقارية، البيع كان في ٢٠٢٤",
     "موضوع جديد. نسبة ضريبة التصرفات العقارية، البيع كان في ٢٠٢٦", "موضوع جديد. ما هي ضريبة الدمغة؟",
     "نرجع لضريبة التصرفات العقارية، أدفع إمتى؟"),
])
def test_shadow_does_not_guess_between_two_earlier_transactions(lang, first, second, switch, resume):
    state = conversation_state.ConversationState()
    for index, message in enumerate((first, second, switch, resume)):
        user = ChatTurn(f"user-{index}", "fixture", "user", message, lang)
        state, transition = conversation_state.apply_message(state, user, message, date(2026, 12, 15))
    assert transition == "clarify" and state.active is None
    assert {frame.facts["transaction_date"].observation.value
            for frame in state.frames if frame.subject == "transfer"} == {"2024", "2026"}
