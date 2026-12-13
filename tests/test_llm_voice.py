"""LLM-first chat (greetings no longer rejected, model named in every answer, 429 fallback model, streaming),
Groq Whisper ASR, sentence TTS and the real-time voice-call WebSocket. All Groq HTTP calls are mocked."""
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
@pytest.mark.parametrize("msg", ["hi", "hello", "How are you?", "مرحبا", "ازيك", "السلام عليكم"])
def test_greetings_reach_the_llm_instead_of_unclear_question(client, llm, msg):
    d = client.post("/api/chat", json={"message": msg}).json()
    assert "clear question" not in d["answer"] and "سؤالًا واضحًا" not in d["answer"]
    assert d["llm_used"] is True and d["answered_by"] == "openai/gpt-oss-120b via Groq" and d["model"] == "openai/gpt-oss-120b"
    assert d["escalate"] is False and llm.calls[-1]["smalltalk"] is True


def test_greeting_without_llm_gets_labelled_fallback_not_rejection(client):
    d = client.post("/api/chat", json={"message": "hello"}).json()
    assert "clear question" not in d["answer"] and d["answer"]
    assert d["llm_used"] is False and d["answered_by"] == "template-fallback" and d["llm_fallback_reason"] == "llm_not_configured"


def test_pii_only_message_still_gets_privacy_reminder(client, llm):
    d = client.post("/api/chat", json={"message": "29001011234567"}).json()
    assert d["answered_by"] == "privacy-guard" and d["escalate"] is False and not llm.calls


def test_question_goes_retrieval_then_llm_with_citations_and_model(client, llm):
    d = client.post("/api/chat", json={"message": "What are the conditions of the simplified tax regime for small businesses?"}).json()
    call = llm.calls[-1]
    assert call["contexts"] and call["smalltalk"] is False and d["citations"] and d["topic_id"] == "simplified-regime-sme"
    assert d["answered_by"].endswith("via Groq")


def test_ai_chat_alias_uses_same_pipeline(client, llm):
    d = client.post("/api/ai-chat", json={"message": "hi"}).json()
    assert d["llm_used"] and d["channel"] == "ai_chat" and d["model"] == "openai/gpt-oss-120b"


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
def test_groq_whisper_is_auto_selected_and_posts_language(monkeypatch):
    seen = {}

    def fake_post(url, data=None, files=None, headers=None, timeout=None):
        seen.update(url=url, data=data, fname=files["file"][0])
        return httpx.Response(200, json={"text": " مرحبا ", "language": "arabic", "duration": 1.2}, request=httpx.Request("POST", url))

    monkeypatch.delenv("ASR_PROVIDER", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setattr(httpx, "post", fake_post)
    assert asr.provider() == "groq" and asr.status()["model"] == "whisper-large-v3-turbo"
    out = asr.transcribe_detailed(b"RIFF....", "turn.webm", "ar")
    assert out == {"text": "مرحبا", "language": "ar", "provider": "groq", "model": "whisper-large-v3-turbo", "duration": 1.2}
    assert seen["url"] == "https://api.groq.com/openai/v1/audio/transcriptions" and seen["data"]["language"] == "ar"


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
def _call(client, frames, lang="en"):
    msgs = []
    with client.websocket_connect("/api/voice/ws") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "start", "lang": lang, "mime": "audio/wav"})
        for f in frames:
            ws.send_bytes(f)
        ws.send_json({"type": "end"})
        while True:
            m = ws.receive_json()
            msgs.append(m)
            if m["type"] == "turn_end":
                return msgs


def test_voice_call_turn_streams_transcript_tokens_audio_and_answer(client, llm, monkeypatch):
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
    assert len(audio_msgs) >= 2 and [m["seq"] for m in audio_msgs] == list(range(len(audio_msgs)))
    assert "[1]" in audio_msgs[0]["text"] and audio_msgs[0]["data"]
    answer = next(m for m in msgs if m["type"] == "answer")["response"]
    assert answer["answered_by"] == "openai/gpt-oss-120b via Groq" and answer["citations"] and llm.calls[-1]["voice"] is True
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
    assert [m["type"] for m in _call(client, [b"x" * 100])] == ["no_speech", "turn_end"]

    def broken(d, f, l):
        raise asr.ASRError("Groq Whisper transcription failed: HTTP 400")
    monkeypatch.setattr(asr, "transcribe_detailed", broken)
    msgs = _call(client, [wav_bytes(0.5)])
    assert msgs[1]["type"] == "error" and msgs[1]["error"] == "asr_failed" and msgs[-1]["type"] == "turn_end"


def test_branding_yousr_in_index_prompts_and_smalltalk_fallback(client):
    from app.llm_adapter import SYSTEM_PROMPT
    from app.rag import SMALLTALK_FALLBACK
    html = client.get("/").text
    assert "<title>يوسر · Yousr" in html and 'data-i18n="logo_text"' in html
    js = client.get("/static/app.js").text
    assert 'slogan: "الضرائب أصبحت أسهل"' in js and 'slogan: "Taxes have become easier"' in js and 'bot_name: "يوسر"' in js
    assert "يوسر" in SYSTEM_PROMPT["ar"] and "Yousr" in SYSTEM_PROMPT["en"] and "الضرائب أصبحت أسهل" in SYSTEM_PROMPT["ar"]
    assert "يوسر" in SMALLTALK_FALLBACK["ar"] and "Yousr" in SMALLTALK_FALLBACK["en"]
