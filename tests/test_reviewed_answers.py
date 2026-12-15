"""Publication and evidence must hold across the public chat and voice paths."""
import io
import wave
from dataclasses import replace
from datetime import date

import pytest

from app import asr, main, tts
from app.embeddings import HashingEmbedder
from app.llm_adapter import OpenAIAdapter
from app.official import document_to_package
from app.rag import Assistant, tokenize
from app.store import Store
from app.tax_answers import question_key
from test_llm_voice import _call


BASE = "/api/reviewed-answers"
EDITOR = {"X-Role-Token": "review-editor-token"}
REVIEWER = {"X-Role-Token": "review-supervisor-token"}
EXCERPT = "يتاح تقديم الإقرار الحالي حتى نهاية شهر ديسمبر 2026"


@pytest.fixture
def workspace(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", EDITOR["X-Role-Token"])
    monkeypatch.setenv("SUPERADMIN_TOKEN", REVIEWER["X-Role-Token"])
    store = Store()
    package = document_to_package({
        "id": "review-test-guide", "title_ar": "دليل رسمي للضرائب العقارية",
        "text": EXCERPT, "url": "https://mof.gov.eg/ar/media/learn-more/news-2",
    })
    store.upsert_package(package)
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "assistant", assistant)
    _, passages = store.source_passages(package.id)
    passage = next(row for row in passages if EXCERPT in row["text"])
    content = {
        "questions_ar": ["فين ألاقي ميعاد آخر إقرار مباني في آخر ديسمبر؟"],
        "questions_en": ["Where is the official December cutoff for my building tax declaration?"],
        "answer_ar": "راجع دليل وزارة المالية لموعد تقديم الإقرار حتى نهاية ديسمبر ٢٠٢٦ [1].",
        "answer_en": "The Ministry of Finance guide gives the December 2026 property declaration deadline [1].",
        "effective_date": "2026-01-01", "expiry_date": "2999-12-31",
        "evidence": [{"source_id": package.id, "passage_id": passage["id"], "excerpt": EXCERPT}],
    }
    yield store, package, content
    store._db.close()


def change(client, record, action, token=EDITOR, note=""):
    response = client.post(f"{BASE}/{record['id']}/transition",
                           json={"revision": record["revision"], "action": action, "note": note}, headers=token)
    assert response.status_code == 200, response.text
    return response.json()


def ask(client, text, lang):
    response = client.post("/api/chat", json={"message": text, "lang": lang})
    assert response.status_code == 200
    return response.json()


def clip():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x00\x00" * 8000)
    return buffer.getvalue()


def test_editor_approval_chat_and_both_voice_paths(client, workspace, monkeypatch):
    _, package, content = workspace
    assert client.get(BASE).status_code == 401
    assert client.get(BASE, headers={"X-Role-Token": "bad-token"}).status_code == 403
    draft = client.post(BASE, headers=EDITOR, json=content).json()
    assert draft["status"] == "draft"
    assert not ask(client, content["questions_en"][0], "en")["citations"]
    review = change(client, draft, "submit")
    assert not ask(client, content["questions_ar"][0], "ar")["citations"]
    returned = change(client, review, "return", REVIEWER, "Check both versions")
    updated = client.put(f"{BASE}/{draft['id']}", headers=EDITOR, json={**content, "revision": returned["revision"]}).json()
    review = change(client, updated, "submit")
    stale = client.post(f"{BASE}/{review['id']}/transition", headers=REVIEWER, json={"revision": 2, "action": "approve"})
    assert stale.status_code == 409
    published = change(client, review, "approve", REVIEWER, "Verified official excerpt")
    assert published["content"]["evidence"][0]["approved_url"] == package.source_url
    history = client.get(f"{BASE}/{draft['id']}", headers=EDITOR).json()["history"]
    assert [event["action"] for event in history] == ["approve", "submit", "edited", "return", "submit", "created"]
    assert history[0]["actor_id"] == "bootstrap-superadmin" and history[0]["note"] == "Verified official excerpt"

    audio = clip()
    monkeypatch.setattr(tts, "synthesize", lambda text, lang: {
        "engine": "fixture", "model": "fixture", "format": "wav", "audio": audio,
    })
    for lang in ("ar", "en"):
        text = content[f"questions_{lang}"][0]
        monkeypatch.setattr(asr, "transcribe_detailed", lambda *a: {
            "text": text, "language": lang, "duration": 0.5, "provider": "fixture", "model": "fixture",
        })
        chat = ask(client, text, lang)
        assert chat["answer"] == content[f"answer_{lang}"] and chat["answered_by"] == "verified-source"
        assert chat["evidence"] == [EXCERPT] and chat["citations"][0]["source_url"] == package.source_url
        http = client.post("/api/voice/turn", files={"file": ("test.wav", audio, "audio/wav")}, data={"lang": lang}).json()
        assert http["items"] and http["items"][0]["data"]
        with client.websocket_connect("/api/voice/ws") as ws:
            assert ws.receive_json()["type"] == "ready"
            ws.send_json({"type": "start", "lang": lang, "mime": "audio/wav"})
            ws.send_bytes(audio)
            ws.send_json({"type": "end"})
            streamed = None
            while True:
                events = ws.receive_json()
                if events["type"] == "answer":
                    streamed = events["response"]
                if events["type"] == "turn_end":
                    break
        assert streamed is not None
        for other in (http["response"], streamed):
            assert (other["answer"], other["citations"]) == (chat["answer"], chat["citations"])

    change(client, published, "withdraw", REVIEWER)
    assert not ask(client, content["questions_ar"][0], "ar")["citations"]


def test_excerpts_dates_duplicates_and_source_drift(client, workspace):
    store, package, content = workspace
    altered = {**content, "evidence": [{**content["evidence"][0], "excerpt": "This fabricated excerpt is not from the official passage."}]}
    bad = client.post(BASE, headers=EDITOR, json=altered).json()
    response = client.post(f"{BASE}/{bad['id']}/transition", headers=EDITOR, json={"revision": 1, "action": "submit"})
    assert response.status_code == 422
    row = client.post(BASE, headers=EDITOR, json=content).json()
    change(client, change(client, row, "submit"), "approve", REVIEWER)
    duplicate = client.post(BASE, headers=EDITOR, json=content).json()
    pending = change(client, duplicate, "submit")
    response = client.post(f"{BASE}/{pending['id']}/transition", headers=REVIEWER,
                           json={"revision": pending["revision"], "action": "approve"})
    assert response.status_code == 409
    key = question_key(content["questions_en"][0])
    assert store.published_reviewed_answer(key, date(2025, 12, 31)) is None
    assert store.published_reviewed_answer(key, date(2026, 12, 14))
    assert store.published_reviewed_answer(key, date(3000, 1, 1)) is None
    refreshed = replace(package, summary_en="Updated catalog description")
    store.publish_official_corpus([(refreshed, store.package_chunks(refreshed))])
    assert store.published_reviewed_answer(key, date(2026, 12, 14))
    store.upsert_package(replace(package, details_ar="This revision of the official source removed the approved passage."))
    assert store.published_reviewed_answer(key, date(2026, 12, 14)) is None
    assert not ask(client, content["questions_en"][0], "en")["citations"]


def test_newly_approved_answer_is_semantically_available_until_withdrawn(client, workspace, monkeypatch):
    _, package, content = workspace
    adapter = OpenAIAdapter("fixture", "https://example.invalid", "fixture")
    monkeypatch.setattr(main.assistant, "adapter", adapter)
    monkeypatch.setattr(adapter, "complete", lambda *args, **kwargs: '{"intent":"answer","options":[1]}')
    paraphrase = "Has the December window for declaring my premises closed?"
    draft = client.post(BASE, headers=EDITOR, json=content).json()
    assert not ask(client, paraphrase, "en")["citations"]
    approved = change(client, change(client, draft, "submit"), "approve", REVIEWER)
    answer = ask(client, paraphrase, "en")
    assert answer["answer"] == content["answer_en"] and answer["citations"][0]["id"] == package.id
    change(client, approved, "withdraw", REVIEWER)
    assert not ask(client, paraphrase, "en")["citations"]


def test_withdrawn_answer_cannot_be_replayed_from_session_memory(client, workspace, monkeypatch):
    store, _, content = workspace
    draft = client.post(BASE, headers=EDITOR, json=content).json()
    published = change(client, change(client, draft, "submit"), "approve", REVIEWER)
    first = ask(client, content["questions_en"][0], "en")
    session = first["session_id"]
    before = client.post("/api/chat", json={"message": "Simplify that", "lang": "en", "session_id": session}).json()
    assert before["citations"] == first["citations"] and before["citations"]
    _, saved = store.chat_context(session)
    assert saved["last_answer"]["reference"] == f"{published['id']}:{published['revision']}"

    change(client, published, "withdraw", REVIEWER)
    chat = client.post("/api/chat", json={"message": "Simplify that", "lang": "en", "session_id": session}).json()
    voice = client.post("/api/voice/turn", data={"text": "Simplify that", "lang": "en", "session_id": session}).json()
    monkeypatch.setattr(asr, "transcribe_detailed", lambda *_: {
        "text": "Simplify that", "language": "en", "provider": "fixture", "duration": 0.5,
    })
    events = _call(client, [clip()], lang="en", session_id=session)
    socket = next(event["response"] for event in events if event["type"] == "answer")
    for reply in (chat, voice["response"], socket):
        assert reply["intent"] == "unsupported_tax" and not reply["citations"] and not reply["evidence"]


def test_multiple_excerpts_can_reference_one_official_document(client, workspace):
    _, package, content = workspace
    content["evidence"].append({**content["evidence"][0], "excerpt": "تقديم الإقرار الحالي حتى نهاية شهر ديسمبر 2026"})
    for lang in ("ar", "en"):
        content[f"answer_{lang}"] += " [2]"
    result = client.post(BASE, headers=EDITOR, json=content)
    assert result.status_code == 201, result.text
    change(client, change(client, result.json(), "submit"), "approve", REVIEWER)
    chat = ask(client, content["questions_en"][0], "en")
    assert [citation["source_url"] for citation in chat["citations"]] == [package.source_url, package.source_url]
    assert chat["evidence"] == [item["excerpt"] for item in content["evidence"]]
