"""Regression tests for the two fresh-install bugs:
1. chat showed a template answer because the configured Groq model was "not found" (the reason was hidden as "HTTP 404");
2. the voice call closed at once when the server had no WebSocket library / the socket dropped.
All provider HTTP traffic is mocked."""
import json
import re
from pathlib import Path

import httpx
import pytest

import app.main as main
from app import asr, tts
from app.llm_adapter import CloudflareAdapter, GroqAdapter, GroqWithCloudflareFallback, get_adapter
from app.rag import llm_meta

ROOT = Path(__file__).resolve().parent.parent
SECRET = "gsk_test-secret-key-0123456789"


def _adapter(handler, **kw):
    return GroqAdapter(SECRET, "https://api.groq.com/openai/v1", "openai/gpt-oss-120b",
                       transport=httpx.MockTransport(handler), **kw)


def _404(model):
    return httpx.Response(404, json={"error": {"message": "The model `%s` does not exist or you do not have access to it." % model,
                                                "type": "invalid_request_error", "code": "model_not_found"}})


def _router(unavailable, available, calls=None):
    def handler(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": m} for m in available]})
        body = json.loads(request.content)
        if calls is not None:
            calls.append(body["model"])
        if body["model"] in unavailable:
            return _404(body["model"])
        if body.get("stream"):
            sse = "data: %s\n\ndata: [DONE]\n\n" % json.dumps({"choices": [{"delta": {"content": "hello [1]"}}]})
            return httpx.Response(200, text=sse)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello [1]"}}]})
    return handler


# ------------------------------------------------------------------ bug 1: "model not found"
def test_model_not_found_error_names_provider_model_and_reason_without_key():
    a = _adapter(_router({"openai/gpt-oss-120b", "openai/gpt-oss-20b"}, []), fallback_model="openai/gpt-oss-20b")
    assert a.chat(history=[], message="hi", lang="en", mode="external", contexts=[]) is None
    err = a.last_error
    assert "groq" in err and "openai/gpt-oss-120b" in err and "HTTP 404" in err and "model_not_found" in err and "does not exist" in err
    assert SECRET not in err and SECRET not in json.dumps(a.status())
    meta = llm_meta(a, None)
    assert meta["answered_by"] == "template-fallback" and "gpt-oss-120b" in meta["llm_fallback_reason"]


def test_missing_model_is_replaced_by_one_the_key_can_use():
    calls = []
    a = _adapter(_router({"openai/gpt-oss-120b", "openai/gpt-oss-20b"}, ["whisper-large-v3", "llama-3.3-70b-versatile", "openai/gpt-oss-120b"], calls),
                 fallback_model="openai/gpt-oss-20b")
    out = a.chat(history=[], message="hi", lang="en", mode="external", contexts=[])
    assert out == "hello [1]" and out.model == "llama-3.3-70b-versatile"
    assert "openai/gpt-oss-120b" in a.notice and "llama-3.3-70b-versatile" in a.notice and "404" in a.notice
    assert a.status()["available_models"] and a.status()["active_model"] == "llama-3.3-70b-versatile"
    meta = llm_meta(a, out)
    assert meta["llm_used"] and meta["answered_by"] == "llama-3.3-70b-versatile via Groq" and "unavailable" in meta["llm_notice"]
    calls.clear()
    a.chat(history=[], message="again", lang="en", mode="external", contexts=[])
    assert calls == ["llama-3.3-70b-versatile"]  # remembered, no repeated 404s


def test_missing_model_discovery_also_works_while_streaming():
    got = []
    a = _adapter(_router({"openai/gpt-oss-120b"}, ["openai/gpt-oss-20b"]), fallback_model=None)
    out = a.chat(history=[], message="hi", lang="en", mode="external", contexts=[], smalltalk=True, on_delta=got.append)
    assert out.model == "openai/gpt-oss-20b" and got == ["hello [1]"]


def test_discovery_skips_speech_and_guard_models():
    a = _adapter(_router({"openai/gpt-oss-120b"}, ["whisper-large-v3", "canopylabs/orpheus-v1-english", "meta-llama/llama-prompt-guard-2-22m"]),
                 fallback_model=None)
    assert a.chat(history=[], message="hi", lang="en", mode="external", contexts=[]) is None
    assert "openai/gpt-oss-120b" in a.last_error


def test_rate_limit_note_says_why_the_fallback_model_answered(monkeypatch):
    monkeypatch.setattr("app.llm_adapter.time.sleep", lambda s: None)

    def handler(request):
        if json.loads(request.content)["model"] == "openai/gpt-oss-120b":
            return httpx.Response(429, json={"error": {"message": "Rate limit reached", "code": "rate_limit_exceeded"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    a = _adapter(handler, fallback_model="openai/gpt-oss-20b")
    out = a.chat(history=[], message="q", lang="en", mode="external", contexts=["c"])
    assert out.model == "openai/gpt-oss-20b" and "HTTP 429" in a.notice and "rate_limit_exceeded" in a.notice


def test_cloudflare_answers_after_both_groq_models_hit_limit(monkeypatch):
    monkeypatch.setattr("app.llm_adapter.time.sleep", lambda s: None)
    calls = []

    def groq(request):
        calls.append(("groq", json.loads(request.content)["model"]))
        return httpx.Response(429, json={"error": {"message": "Rate limit reached"}})

    def cloudflare(request):
        assert request.url.path.endswith("/ai/v1/chat/completions")
        assert request.headers["Authorization"] == "Bearer cf-secret"
        calls.append(("cloudflare", json.loads(request.content)["model"]))
        return httpx.Response(200, json={"choices": [{"message": {"content": "verified [1]"}}]})

    cf = CloudflareAdapter("cf-secret", "https://api.cloudflare.com/client/v4/accounts/account/ai/v1",
                           "@cf/openai/gpt-oss-20b", transport=httpx.MockTransport(cloudflare))
    a = GroqWithCloudflareFallback(SECRET, "https://api.groq.com/openai/v1", "openai/gpt-oss-120b",
                                  fallback_model="openai/gpt-oss-20b", transport=httpx.MockTransport(groq), cloudflare=cf)
    reply = a.chat(history=[], message="question", lang="en", mode="external", contexts=["source"])
    assert reply == "verified [1]" and reply.provider == "cloudflare"
    assert [provider for provider, _ in calls] == ["groq", "groq", "groq", "groq", "cloudflare"]
    assert llm_meta(a, reply)["llm_provider"] == "cloudflare"
    assert "Groq reached its limit" in a.notice
    assert "cf-secret" not in json.dumps(a.status())


def test_cloudflare_stream_starts_only_after_groq_limit(monkeypatch):
    monkeypatch.setattr("app.llm_adapter.time.sleep", lambda s: None)
    cf = CloudflareAdapter("cf-secret", "https://api.cloudflare.com/client/v4/accounts/account/ai/v1",
                           "@cf/openai/gpt-oss-20b", transport=httpx.MockTransport(
                               lambda request: httpx.Response(200, text='data: {"choices":[{"delta":{"content":"answer [1]"}}]}\n\ndata: [DONE]\n\n')))
    a = GroqWithCloudflareFallback(SECRET, "https://api.groq.com/openai/v1", "openai/gpt-oss-120b",
                                  fallback_model=None, transport=httpx.MockTransport(
                                      lambda request: httpx.Response(429, json={"error": {"message": "limited"}})), cloudflare=cf)
    deltas = []
    reply = a.chat(history=[], message="question", lang="en", mode="external", contexts=["source"], on_delta=deltas.append)
    assert reply.provider == "cloudflare" and deltas == ["answer [1]"]


def test_cloudflare_fallback_requires_both_credentials(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", SECRET)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-secret")
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    assert type(get_adapter()) is GroqAdapter
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    adapter = get_adapter()
    assert isinstance(adapter, GroqWithCloudflareFallback)
    assert adapter.status()["cloudflare_fallback"]["model"] == "@cf/openai/gpt-oss-20b"
    assert "cf-secret" not in json.dumps(adapter.status())


def test_dotenv_with_crlf_and_bom_loads_clean_values(tmp_path):
    from dotenv import dotenv_values
    f = tmp_path / ".env"
    f.write_bytes(("\ufeffGROQ_API_KEY=k\r\nLLM_PROVIDER=groq\r\nGROQ_MODEL=openai/gpt-oss-120b\r\n").encode("utf-8"))
    v = dotenv_values(f)
    assert v["GROQ_MODEL"] == "openai/gpt-oss-120b" and v["LLM_PROVIDER"] == "groq" and v["GROQ_API_KEY"] == "k"


def test_committed_env_model_names_are_clean():
    env = (ROOT / ".env").read_text(encoding="utf-8")
    model = re.search(r"^GROQ_MODEL=(\S+)\s*$", env, re.M).group(1)
    assert model == "openai/gpt-oss-120b" and not re.search(r"[ \t]+$", env, re.M)


# ------------------------------------------------------------------ bug 2: voice call closed at once
def test_requirements_pin_a_websocket_library():
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"^(websockets|wsproto)\b", reqs, re.M), "voice calls need an explicit WebSocket library"
    assert main.ws_supported() is True


def test_health_reports_voice_transport(client):
    vc = client.get("/api/health").json()["voice_call"]
    assert vc["websocket_supported"] is True and vc["http_fallback"] == "/api/voice/turn"


def test_voice_ws_reports_internal_errors_instead_of_dropping_silently(client, monkeypatch):
    def boom():
        raise RuntimeError("tts init exploded")
    monkeypatch.setattr(tts, "status", boom)
    with client.websocket_connect("/api/voice/ws") as ws:
        m = ws.receive_json()
    assert m["type"] == "error" and m["error"] == "voice_server_error" and "tts init exploded" in m["message"]


def _post_turn(client, data=b"x" * 5000, lang="en"):
    return client.post("/api/voice/turn", data={"lang": lang}, files={"file": ("turn.webm", data, "audio/webm")})


def test_http_voice_turn_fallback_returns_transcript_answer_and_audio(client, monkeypatch):
    from tests.test_llm_voice import StreamLLM, wav_bytes
    monkeypatch.setattr(main.assistant, "adapter", StreamLLM())
    monkeypatch.setattr(asr, "transcribe_detailed", lambda d, f, l: {"text": "What are the conditions of the simplified tax regime?",
                                                                    "language": "en", "provider": "groq", "model": "whisper-large-v3-turbo", "duration": 1})
    monkeypatch.setattr(tts, "synthesize", lambda t, l: {"engine": "groq", "model": "m", "format": "wav", "audio": wav_bytes(0.05)})
    j = _post_turn(client).json()
    assert j["transcript"]["text"].startswith("What are") and j["response"]["answered_by"] == "verified-source"
    assert j["response"]["citations"] and j["items"] and j["items"][0]["type"] == "audio" and j["items"][0]["data"]
    assert [i["seq"] for i in j["items"]] == list(range(len(j["items"])))


def test_http_voice_turn_browser_speech_silence_and_errors(client, monkeypatch):
    from tests.test_llm_voice import StreamLLM
    monkeypatch.setattr(main.assistant, "adapter", StreamLLM())
    quiet = _post_turn(client, b"x" * 10).json()
    assert quiet == {"no_speech": True, "prompt": {"lang": "en", "text": "I didn't catch that. Could you say it again?"}}
    monkeypatch.setattr(asr, "transcribe_detailed", lambda d, f, l: {"text": "hello", "language": "en", "provider": "groq", "model": "m", "duration": 1})
    monkeypatch.setenv("TTS_PROVIDER", "browser")
    items = _post_turn(client).json()["items"]
    assert items and all(i["type"] == "speak" and i["engine"] == "browser" for i in items)

    def broken(d, f, l):
        raise asr.ASRError("Groq Whisper transcription failed: HTTP 400")
    monkeypatch.setattr(asr, "transcribe_detailed", broken)
    r = _post_turn(client)
    assert r.status_code == 422 and "Whisper" in r.json()["detail"]
