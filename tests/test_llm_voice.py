"""Shared chat and voice behavior, provider adapter tests, Whisper ASR and sentence TTS."""
import io
import json
import math
import struct
import wave

import httpx
import pytest

import app.main as main
from app import asr, tts
from app.llm_adapter import GroqAdapter, LLMAdapter, LLMReply


def _groq(handler, **kw):
    return GroqAdapter("test-key-not-real", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b",
                       transport=httpx.MockTransport(handler), **kw)


def wav_bytes(seconds=0.3, freq=440):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / 16000)))
                               for i in range(int(16000 * seconds))))
    return buf.getvalue()


class StreamLLM(LLMAdapter):
    name, provider, model = "groq", "groq", "openai/gpt-oss-120b"

    def __init__(self, reply="Hello! I can help with tax facilitations [1]. Ask me about the simplified regime."):
        self.reply, self.calls = reply, []

    def chat(self, *, history, message, lang, mode, contexts, smalltalk=False, voice=False, on_delta=None):
        self.calls.append({"message": message, "contexts": contexts, "smalltalk": smalltalk, "voice": voice,
                           "streamed": on_delta is not None})
        if on_delta is not None:
            for w in self.reply.split(" "):
                on_delta(w + " ")
        return LLMReply.of(self.reply, "groq", "openai/gpt-oss-120b")

    def status(self):
        return {"provider": "groq", "model": self.model, "configured": True}


@pytest.fixture()
def llm(monkeypatch):
    fake = StreamLLM()
    monkeypatch.setattr(main.assistant, "adapter", fake)
    return fake


# ------------------------------------------------------------------ the reported bug
@pytest.mark.parametrize("msg", ["HI", "hello", "How are you?", "مرحبا", "ازيك", "السلام عليكم", "سلامو عليكو", "ساماريكو"])
def test_greetings_skip_tax_search_and_the_llm(client, llm, monkeypatch, msg):
    import app.main as main

    def unexpected_search(*args, **kwargs):
        pytest.fail("A greeting entered tax search")

    monkeypatch.setattr(main.assistant, "retrieve", unexpected_search)
    before = len(main.store.list_tickets())
    d = client.post("/api/chat", json={"message": msg}).json()
    assert d["smalltalk"] is True and d["answered_by"] == "conversation" and d["answer"]
    assert not llm.calls and not d["citations"] and not d["escalate"] and d["ticket"] is None
    assert len(main.store.list_tickets()) == before


def test_greeting_works_when_the_llm_is_unavailable(client):
    d = client.post("/api/chat", json={"message": "hello"}).json()
    assert "clear question" not in d["answer"] and d["answer"]
    assert d["llm_used"] is False and d["answered_by"] == "conversation" and d["llm_fallback_reason"] is None


@pytest.mark.parametrize(("phrase", "language", "intent", "expected"), [
    ("HI", "en", "greeting", "Hey! How can I help?"),
    ("سلامو عليكو", "ar", "greeting", "وعليكم السلام! أهلًا بيك. أقدر أساعدك في إيه؟"),
    ("ساماريكو", "ar", "greeting", "وعليكم السلام! أهلًا بيك. أقدر أساعدك في إيه؟"),
    ("إزايك سمعني كويس", "ar", "smalltalk", "أيوه، سامعك كويس. اتفضل!"),
    ("إذيك سامعني كويز", "ar", "smalltalk", "أيوه، سامعك كويس. اتفضل!"),
])
def test_conversation_is_natural_and_ticket_free_in_chat_and_both_voice_transports(client, llm, monkeypatch,
                                                                                  phrase, language, intent, expected):
    import app.main as main

    before = len(main.store.list_tickets())
    clip = wav_bytes(0.8)
    # Deliberately report the wrong ASR language: clear text still picks its own language in Auto.
    detected = "ar" if language == "en" else "en"
    monkeypatch.setattr(asr, "transcribe_detailed", lambda data, name, hint: {
        "text": phrase, "language": detected, "provider": "test", "model": "fixture", "duration": .8,
    })
    monkeypatch.setattr(tts, "synthesize", lambda text, lang: {
        "engine": "test", "model": "fixture", "format": "wav", "audio": clip,
    })
    typed = client.post("/api/chat", json={"message": phrase}).json()
    http = client.post("/api/voice/turn", files={"file": ("greeting.wav", clip, "audio/wav")}).json()
    ws = _call(client, [clip], lang="auto")
    wire_answer = next(event["response"] for event in ws if event["type"] == "answer")
    for response in (typed, http["response"], wire_answer):
        assert response["answer"] == expected and response["lang"] == language
        assert response["intent"] == intent and response["ticket"] is None and not response["escalate"]
        assert not response["citations"]
    for audio in (http["items"], [event for event in ws if event["type"] == "audio"]):
        assert audio and all(event["lang"] == language for event in audio)
        assert " ".join(event["text"] for event in audio) == expected
    assert not llm.calls and len(main.store.list_tickets()) == before


def test_pii_only_message_still_gets_privacy_reminder(client, llm):
    d = client.post("/api/chat", json={"message": "29001011234567"}).json()
    assert d["answered_by"] == "privacy-guard" and d["escalate"] is False and not llm.calls


def test_tax_answer_uses_a_reviewed_provision_without_a_model(client, llm):
    d = client.post("/api/chat", json={"message": "What are the conditions of the simplified tax regime for small businesses?"}).json()
    assert not llm.calls and d["citations"] and d["topic_id"] == "simplified-regime-sme"
    assert d["answered_by"] == "verified-source"


def test_ai_chat_alias_uses_same_pipeline(client, llm):
    d = client.post("/api/ai-chat", json={"message": "What is the simplified tax regime for small businesses?"}).json()
    assert not llm.calls and not d["llm_used"] and d["channel"] == "ai_chat" and d["citations"]


def test_index_has_single_assistant_tab_with_voice_call(client):
    html = client.get("/").text
    assert 'data-tab="aichat"' not in html and "tab-aichat" not in html
    assert 'id="callBtn"' in html and 'id="endCallBtn"' in html and 'id="pttToggle"' in html


# ------------------------------------------------------------------ Groq adapter: model tag, 429 fallback, streaming
def test_reply_names_model_and_falls_back_to_second_model_on_429(monkeypatch):
    monkeypatch.setattr("app.llm_adapter.time.sleep", lambda s: None)
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body["model"])
        if body["model"] == "openai/gpt-oss-120b":
            return httpx.Response(429, headers={"retry-after": "1"}, json={"error": {"message": "rate limit"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok [1]"}}]})

    a = _groq(handler, fallback_model="openai/gpt-oss-20b")
    out = a.chat(history=[], message="q", lang="en", mode="external", contexts=["c"])
    assert out == "ok [1]" and out.model == "openai/gpt-oss-20b"
    assert seen == ["openai/gpt-oss-120b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]  # one retry, then fallback
    assert a.status()["last_model"] == "openai/gpt-oss-20b" and "test-key-not-real" not in json.dumps(a.status())


def test_streaming_sse_deltas():
    sse = "".join("data: %s\n\n" % json.dumps({"choices": [{"delta": {"content": t}}]}) for t in ["Hel", "lo ", "[1]."])
    sse += "data: [DONE]\n\n"
    got = []

    def handler(request):
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    out = _groq(handler).chat(history=[], message="hi", lang="en", mode="external", contexts=[], smalltalk=True, on_delta=got.append)
    assert got == ["Hel", "lo ", "[1]."] and out == "Hello [1]." and out.model == "openai/gpt-oss-120b"


# ------------------------------------------------------------------ ASR (Groq Whisper) and TTS
def test_explicit_groq_whisper_posts_language(monkeypatch):
    seen = {}

    def fake_post(url, data=None, files=None, headers=None, timeout=None):
        seen.update(url=url, data=data, fname=files["file"][0])
        return httpx.Response(200, json={"text": " مرحبا ", "language": "arabic", "duration": 1.2}, request=httpx.Request("POST", url))

    monkeypatch.setenv("ASR_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setattr(httpx, "post", fake_post)
    assert asr.provider() == "groq" and asr.status()["model"] == "whisper-large-v3-turbo"
    out = asr.transcribe_detailed(b"RIFF....", "turn.webm", "ar")
    assert out == {"text": "مرحبا", "language": "ar", "provider": "groq", "model": "whisper-large-v3-turbo", "duration": 1.2}
    assert seen["url"] == "https://api.groq.com/openai/v1/audio/transcriptions" and seen["data"]["language"] == "ar"


@pytest.mark.parametrize(("lang", "question"), [
    ("en", "What is the property transfer tax rate?"),
    ("ar", "نسبة ضريبة التصرفات العقارية كام؟"),
])
def test_browser_voice_uses_the_same_official_answer_without_groq_speech(client, monkeypatch, lang, question):
    monkeypatch.delenv("ASR_PROVIDER", raising=False)
    monkeypatch.delenv("TTS_PROVIDER", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    assert not asr.is_enabled() and tts.status()["engines"][lang] == ["browser"]

    def unexpected_asr(*args, **kwargs):
        pytest.fail("Browser transcripts must bypass server transcription")

    monkeypatch.setattr(asr, "transcribe_voice", unexpected_asr)
    typed = client.post("/api/chat", json={"message": question, "lang": lang}).json()
    response = client.post("/api/voice/turn", data={"text": question, "lang": lang})
    assert response.status_code == 200, response.text
    voice = response.json()
    assert voice["transcript"]["provider"] == "browser" and voice["transcript"]["language"] == lang
    assert voice["response"]["answer"] == typed["answer"]
    assert voice["response"]["citations"] == typed["citations"] and typed["citations"]
    assert voice["items"] and all(item["type"] == "speak" for item in voice["items"])


@pytest.mark.parametrize(("primary", "hint", "retry_lang", "retry", "expected"), [
    (("Salam mo, Pahibol.", "tagalog", -0.77, 0.1), "ar", "ar", ("سلامو عليكو", "arabic", -0.2, 0.05), "سلامو عليكو"),
    (("تيك", "arabic", -0.7, 0.1), "ar", "ar", ("سلموها نيكو", "arabic", -0.72, 0.1), ""),
    (("تيك", "arabic", -0.7, 0.1), "ar", "ar", ("اشتركوا في القناة", "arabic", -0.08, 0.56), ""),
    (("فاضل", "arabic", -0.2, 0.8), "ar", "ar", ("", "arabic", -0.9, 0.9), ""),
    (("Hi", "english", -0.1, 0.05), "ar", None, None, "Hi"),
    (("Hi.", "english", -0.633, 0), "ar", "auto", ("Hi.", "english", -0.50, 0.06), "Hi."),
    (("القيمة فيها VAT", "arabic", -0.13, 0.05), "en", None, None, "القيمة فيها VAT"),
    (("so", "english", -0.7, 0.1), "en", "auto", ("so", "english", -0.8, 0.1), ""),
    ((".", "english", -0.92, 0), "ar", None, None, ""),
])
def test_groq_voice_retries_doubtful_speech_without_forcing_english_into_arabic(monkeypatch, primary, hint,
                                                                            retry_lang, retry, expected):
    monkeypatch.setenv("ASR_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    requests = []

    def fake_post(url, data, files, headers, timeout):
        requests.append((data, timeout))
        text, language, logprob, no_speech = primary if len(requests) == 1 else retry
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "text": text, "language": language,
            "segments": [{"text": text, "avg_logprob": logprob, "no_speech_prob": no_speech}],
        })

    monkeypatch.setattr(httpx, "post", fake_post)
    result = asr.transcribe_voice(wav_bytes(), "turn.wav", "auto", language_hint=hint)
    assert result["text"] == expected
    assert "language" not in requests[0][0] and "prompt" not in requests[0][0]
    assert len(requests) == (2 if retry else 1)
    if retry:
        data, timeout = requests[1]
        assert data["model"] == "whisper-large-v3"
        assert data.get("language", "auto") == retry_lang and bool(data.get("prompt")) == (retry_lang == "ar")
        assert timeout < requests[0][1]


def test_tts_groq_then_terms_required_falls_back(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setenv("TTS_PROVIDER", "groq")
    monkeypatch.setattr(tts, "_groq_disabled", {})
    monkeypatch.setattr(tts, "TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(200, content=b"RIFFwav")))
    out = tts.synthesize("Hello there [1].", "en")
    assert out["engine"] == "groq" and out["model"] == "canopylabs/orpheus-v1-english" and out["audio"] == b"RIFFwav"
    monkeypatch.setattr(tts, "TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(
        400, json={"error": {"code": "model_terms_required", "message": "accept terms"}})))
    with pytest.raises(tts.TTSUnavailable):
        tts.synthesize("مرحبا بك", "ar")
    assert tts.status()["groq_disabled"] == {"ar": "model_terms_required"} and tts.engines("ar") == []


def test_sentence_splitter_and_speakable():
    done, rest = tts.split_sentences("First sentence here [1]. Second **bold** one! And a tail")
    assert done == ["First sentence here [1].", "Second **bold** one!"] and rest == "And a tail"
    assert tts.speakable("**Bold** [2] https://x.y/z ok") == "Bold ok"
    assert tts.speakable("- item 【1】 end") == "item end"
    from app.llm_adapter import clean_output
    assert clean_output("rate 20 million【1】 and【2†L4-L9】.") == "rate 20 million[1] and[2]."
    long = " ".join(["word"] * 120) + "."
    assert all(len(p) <= tts.MAX_CHARS for p in tts.split_sentences(long, final=True)[0])


def test_tts_endpoint_503_with_browser_fallback(client, monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "browser")
    r = client.post("/api/tts", json={"text": "hello", "lang": "en"})
    assert r.status_code == 503 and r.json()["detail"]["fallback"].startswith("browser")


# ------------------------------------------------------------------ real-time voice call over WebSocket
def _call(client, frames, lang="en", lang_hint=None, session_id=None):
    msgs = []
    with client.websocket_connect("/api/voice/ws") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "start", "lang": lang, "lang_hint": lang_hint, "mime": "audio/wav",
                      "session_id": session_id})
        for f in frames:
            ws.send_bytes(f)
        ws.send_json({"type": "end"})
        while True:
            m = ws.receive_json()
            msgs.append(m)
            if m["type"] == "turn_end":
                return msgs


@pytest.mark.parametrize(("question", "intent", "expected"), [
    ("الضريبة العقارية", "needs_clarification", "تقصد الضريبة السنوية على العقارات المبنية، ولا ضريبة التصرفات العقارية عند بيع عقار أو التصرف فيه؟"),
    ("الضريبة على العقارات المبنية", "unsupported_tax", "التفاصيل المعتمدة للإجابة مش متاحة عندي"),
    ("هل بيع الشقة لأختي معفى من ضريبة التصرفات العقارية؟", "unsupported_tax", "المصادر اللي معايا مش كفاية"),
    ("نسبة ضريبة التصرفات العقارية", "tax_query", "2.5%"),
])
def test_tax_evidence_policy_matches_across_chat_and_voice(client, llm, monkeypatch, question, intent, expected):
    llm.reply = "The tax is 999% and brothers and sisters are exempt [99]."
    clip = wav_bytes(0.8)
    monkeypatch.setattr(asr, "transcribe_detailed", lambda data, filename, lang: {
        "text": question, "language": "ar", "provider": "test", "model": "fixture", "duration": 0.8,
    })
    spoken = []

    def synthesize(text, lang):
        spoken.append(text)
        return {"engine": "test", "model": "fixture", "format": "wav", "audio": clip}

    monkeypatch.setattr(tts, "synthesize", synthesize)
    typed = client.post("/api/chat", json={"message": question}).json()
    http = client.post("/api/voice/turn", files={"file": ("reply.wav", clip, "audio/wav")}).json()
    wire = _call(client, [clip], lang="auto")
    live = next(event["response"] for event in wire if event["type"] == "answer")
    assert typed["intent"] == http["response"]["intent"] == live["intent"] == intent
    assert typed["answer"] == http["response"]["answer"] == live["answer"]
    assert expected in typed["answer"] and all(expected in " ".join(items) for items in (
        [item["text"] for item in http["items"]], [item["text"] for item in wire if item["type"] == "audio"],
    ))
    assert [event["text"] for event in wire if event["type"] == "delta"] == [typed["answer"]]
    assert not llm.calls and "999%" not in json.dumps([typed, http, wire, spoken]) and "[99]" not in typed["answer"]
    assert typed["citations"] == http["response"]["citations"] == live["citations"]
    if intent == "tax_query":
        assert "للمادة 42" in typed["answer"] and "للمادة 43" not in typed["answer"]
        assert [source["id"] for source in typed["citations"]] == [
            "eta-law-no-151-of-2026", "eta-gazette-correction-149-150-151-of-2026",
        ]
        assert typed["citations"][0]["source_url"].endswith("#page=2") and typed["evidence"]
    else:
        assert not typed["citations"] and not typed["evidence"] and not typed["ticket"]
        assert all("2.5%" not in text and "60" not in text for text in [typed["answer"], *spoken])
    if intent == "needs_clarification":
        assert typed["clarifying_question"] == typed["answer"] == expected


def test_voice_call_turn_sends_transcript_verified_answer_and_audio(client, llm, monkeypatch):
    got = {}

    def fake_asr(data, filename, lang):
        got.update(n=len(data), filename=filename, lang=lang)
        return {"text": "What are the conditions of the simplified tax regime for small businesses?", "language": "en",
                "provider": "groq", "model": "whisper-large-v3-turbo", "duration": 2.0}

    monkeypatch.setattr(asr, "transcribe_detailed", fake_asr)
    monkeypatch.setattr(tts, "synthesize", lambda text, lang: {"engine": "groq", "model": "m", "format": "wav", "audio": wav_bytes(0.05)})
    audio = wav_bytes(1.0)
    msgs = _call(client, [audio[:10000], audio[10000:]])
    kinds = [m["type"] for m in msgs]
    assert got["n"] == len(audio) and got["filename"] == "turn.wav" and got["lang"] == "en"
    assert kinds[0] == "transcribing" and kinds[1] == "transcript" and "delta" in kinds and kinds[-1] == "turn_end"
    audio_msgs = [m for m in msgs if m["type"] == "audio"]
    assert audio_msgs and [m["seq"] for m in audio_msgs] == list(range(len(audio_msgs)))
    assert "[1]" in audio_msgs[0]["text"] and audio_msgs[0]["data"]
    answer = next(m for m in msgs if m["type"] == "answer")["response"]
    assert answer["answered_by"] == "verified-source" and answer["citations"] and not llm.calls
    timings = msgs[-1]["timings"]
    assert {"asr_ms", "first_token_ms", "first_audio_ms", "total_ms"} <= set(timings)


def test_voice_call_uses_browser_speech_when_no_server_tts(client, llm, monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "browser")
    monkeypatch.setattr(asr, "transcribe_detailed", lambda d, f, l: {"text": "مرحبا", "language": "ar", "provider": "groq",
                                                                    "model": "whisper-large-v3-turbo", "duration": 1.0})
    msgs = _call(client, [wav_bytes(0.5)], lang="ar")
    speak = [m for m in msgs if m["type"] == "speak"]
    assert speak and speak[0]["lang"] == "ar" and speak[0]["engine"] == "browser" and "[1]" not in speak[0]["text"]


def test_voice_call_silence_and_asr_errors(client, llm, monkeypatch):
    import app.main as main

    ticket_count = len(main.store.list_tickets())
    silent = _call(client, [b"x" * 100], lang="ar")
    assert [m["type"] for m in silent] == ["no_speech", "turn_end"]
    assert silent[0]["prompt"] == {"lang": "ar", "text": "معلش، ما سمعتكش كويس. ممكن تقولها تاني؟"}
    http = client.post("/api/voice/turn", files={"file": ("silent.wav", b"x" * 100, "audio/wav")},
                       data={"lang": "ar"}).json()
    assert http["no_speech"] and http["prompt"] == silent[0]["prompt"]
    assert len(main.store.list_tickets()) == ticket_count

    def broken(d, f, l):
        raise asr.ASRError("Groq Whisper transcription failed: HTTP 400")
    monkeypatch.setattr(asr, "transcribe_detailed", broken)
    msgs = _call(client, [wav_bytes(0.5)])
    assert msgs[1]["type"] == "error" and msgs[1]["error"] == "asr_failed" and msgs[-1]["type"] == "turn_end"


def test_doubtful_transcript_is_not_displayed_or_sent_to_chat(client, llm, monkeypatch):
    monkeypatch.setattr(asr, "transcribe_detailed", lambda *args: {
        "text": "Salam mo, Pahibol.", "language": "tagalog", "provider": "groq", "unclear": True,
    })
    retries = []

    def retry_unavailable(*args, **kwargs):
        retries.append(args[2])
        raise asr.ASRError("Groq Whisper transcription failed: HTTP 429")

    monkeypatch.setattr(asr, "_transcribe_groq", retry_unavailable)
    before = len(main.store.list_tickets())
    clip = wav_bytes()
    wire = _call(client, [clip], lang="auto", lang_hint="ar")
    http = client.post("/api/voice/turn", files={"file": ("noisy.wav", clip, "audio/wav")},
                       data={"lang": "auto", "lang_hint": "ar"}).json()
    assert [event["type"] for event in wire] == ["transcribing", "no_speech", "turn_end"]
    assert http == {"no_speech": True, "prompt": wire[1]["prompt"]} and http["prompt"]["lang"] == "ar"
    assert retries == ["ar", "ar"]
    assert not llm.calls and len(main.store.list_tickets()) == before


@pytest.mark.parametrize("transcript", ["فيلم موحا نيب", "在了木花祕符"])
def test_unrecognized_short_voice_turn_asks_to_repeat_without_ticket(client, monkeypatch, transcript):
    import app.main as main

    before = len(main.store.list_tickets())
    clip = wav_bytes(.8)
    monkeypatch.setattr(asr, "transcribe_detailed", lambda *args: {
        "text": transcript, "language": "ar", "provider": "test", "model": "fixture", "duration": .8,
    })
    http = client.post("/api/voice/turn", files={"file": ("unclear.wav", clip, "audio/wav")},
                       data={"lang": "ar"}).json()["response"]
    events = _call(client, [clip], lang="ar")
    wire_answer = next(event["response"] for event in events if event["type"] == "answer")
    for reply in (http, wire_answer):
        assert reply["intent"] == "unclear_audio" and reply["ticket"] is None and not reply["offer_support"]
        assert reply["answer"] == "معلش، ما سمعتكش كويس. ممكن تقولها تاني؟"
    assert len(main.store.list_tickets()) == before


def test_branding_yousr_in_index_prompts_and_smalltalk_fallback(client):
    from app.llm_adapter import SYSTEM_PROMPT
    from app.rag import _SOCIAL_REPLIES
    html = client.get("/").text
    assert "<title>يُسْر · Yousr" in html and 'data-i18n="logo_text"' in html
    js = client.get("/static/app.js").text
    assert 'slogan: "الضرائب أصبحت أسهل"' in js and 'slogan: "Taxes have become easier"' in js and 'bot_name: "يُسْر"' in js
    assert "يُسْر" in SYSTEM_PROMPT["ar"] and "Yousr" in SYSTEM_PROMPT["en"] and "الضرائب أصبحت أسهل" in SYSTEM_PROMPT["ar"]
    assert "يُسْر" in _SOCIAL_REPLIES["identity"]["ar"] and "Yousr" in _SOCIAL_REPLIES["identity"]["en"]
