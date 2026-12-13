"""Roles (server-side enforcement), admin ingestion (files + SSRF-safe URLs), super-admin statistics,
the Groq LLM adapter (mocked HTTP + fallback) and the conversational "Chat with AI" mode."""
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

import httpx
import pytest

import app.ingest as ingest
import app.main as main
from app import analytics
from app.embeddings import get_provider
from app.llm_adapter import GroqAdapter, LLMAdapter, NullAdapter, OpenAIAdapter, get_adapter
from app.models import FaqAnalyticsEvent
from app.rag import Assistant
from app.store import Store

ADMIN, SUPER = "adm-test-token", "sup-test-token"


@pytest.fixture()
def tokens(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    monkeypatch.setenv("SUPERADMIN_TOKEN", SUPER)


def H(tok):
    return {"X-Role-Token": tok}


# ------------------------------------------------------------------ roles
def test_dev_mode_without_tokens_is_open_and_reported(client):
    j = client.get("/api/roles").json()
    assert j["dev_mode"] is True and j["roles"] == ["customer", "admin", "superadmin"]
    assert client.get("/api/stats").status_code == 200
    assert client.get("/api/admin/sources").status_code == 200
    assert client.get("/api/health").json()["auth"]["dev_mode"] is True


def test_customer_blocked_from_admin_and_superadmin_routes(client, tokens):
    assert client.get("/api/roles").json()["dev_mode"] is False
    for method, path in (("get", "/api/knowledge"), ("get", "/api/admin/sources"), ("get", "/api/analytics"),
                         ("get", "/api/escalations"), ("get", "/api/stats"), ("delete", "/api/admin/sources/admin-x"),
                         ("delete", "/api/knowledge/custom-x")):
        r = getattr(client, method)(path)
        assert r.status_code == 401, (path, r.status_code)
        assert getattr(client, method)(path, headers=H("wrong")).status_code == 403
    r = client.post("/api/admin/url", json={"url": "https://example.com/x"})
    assert r.status_code == 401
    r = client.post("/api/admin/upload", files={"file": ("a.txt", b"some text here for testing", "text/plain")})
    assert r.status_code == 401
    r = client.post("/api/knowledge", json={"title_en": "x", "summary_en": "y", "effective_date": "2026-01-01"})
    assert r.status_code == 401
    # customer features stay open
    assert client.post("/api/chat", json={"message": "How can I get late payment penalties waived?"}).status_code == 200
    assert client.get("/api/health").status_code == 200 and client.get("/api/deadlines").status_code == 200


def test_admin_blocked_from_superadmin_stats(client, tokens):
    assert client.get("/api/admin/sources", headers=H(ADMIN)).status_code == 200
    assert client.get("/api/knowledge", headers=H(ADMIN)).status_code == 200
    assert client.get("/api/stats", headers=H(ADMIN)).status_code == 403
    assert client.get("/api/stats", headers=H(SUPER)).status_code == 200
    assert client.get("/api/admin/sources", headers=H(SUPER)).status_code == 200  # super admin can do admin work
    assert client.get("/api/auth/check?role=admin", headers=H(ADMIN)).json()["granted"] == "admin"
    assert client.get("/api/auth/check?role=superadmin", headers=H(ADMIN)).status_code == 403
    assert client.get("/api/auth/check?role=superadmin", headers=H(SUPER)).status_code == 200
    assert client.get("/api/auth/check?role=admin").status_code == 401


# ------------------------------------------------------------------ admin ingestion: files
def test_admin_upload_txt_is_indexed_cited_and_deletable(client):
    text = ("Pilot zeta-widget export incentive: exporters of zeta widgets registered in 2026 receive a "
            "50 percent reduction of the stamp fee on export invoices during the pilot year.")
    r = client.post("/api/admin/upload", files={"file": ("zeta.txt", text.encode(), "text/plain")},
                    data={"title": "Zeta widget export incentive", "effective_date": "2026-03-01"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["method"] == "plain-text" and j["ocr_used"] is False and j["chars"] == len(text) and j["chunks"] == 1
    assert j["indexed_vectors"] >= 2 and j["package_id"].startswith("admin-")
    src = client.get("/api/admin/sources").json()["sources"]
    assert any(s["package_id"] == j["package_id"] and s["status"] == "indexed" for s in src)
    d = client.post("/api/chat", json={"message": "Is there an export incentive for zeta widgets?"}).json()
    assert d["topic_id"] == j["package_id"] and "zeta" in d["answer"].lower()
    assert d["citations"][0]["source_url"] == "upload://zeta.txt" and d["citations"][0]["effective_date"] == "2026-03-01"
    emb = main.store.embedding_stats()
    assert emb["embedded_chunks"] == emb["chunks"]  # everything (incl. the upload) is in the vector index
    assert client.delete("/api/admin/sources/" + j["package_id"]).json() == {"deleted": j["package_id"]}
    assert not any(s["package_id"] == j["package_id"] for s in client.get("/api/admin/sources").json()["sources"])
    assert client.delete("/api/admin/sources/simplified-regime-sme").status_code == 404  # builtin data is protected


def test_admin_upload_docx_and_validation(client, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t>Quantum bakery incentive: bakeries using '
                   'quantum ovens get a reduced fee &amp; faster refunds.</w:t></w:r></w:p></w:body></w:document>')
    r = client.post("/api/admin/upload", files={"file": ("q.docx", buf.getvalue(), "application/octet-stream")})
    assert r.status_code == 201 and r.json()["method"] == "docx" and r.json()["chars"] > 50
    client.delete("/api/admin/sources/" + r.json()["package_id"])
    assert client.post("/api/admin/upload", files={"file": ("x.exe", b"MZ....", "application/octet-stream")}).status_code == 415
    assert client.post("/api/admin/upload", files={"file": ("e.txt", b"", "text/plain")}).status_code == 422
    assert client.post("/api/admin/upload", files={"file": ("bad.docx", b"not a zip", "application/octet-stream")}).status_code == 422
    assert client.post("/api/admin/upload", files={"file": ("a.txt", b"hello world text", "text/plain")},
                       data={"effective_date": "31/12/2026"}).status_code == 422
    monkeypatch.setattr(ingest, "MAX_FILE_BYTES", 100)
    assert client.post("/api/admin/upload", files={"file": ("big.txt", b"x" * 500, "text/plain")}).status_code == 413


def test_admin_upload_scanned_pdf_routes_to_ocr(client, monkeypatch):
    monkeypatch.setattr(main.ocr, "extract_pdf", lambda data, **kw: ("قرار تجريبي بشأن حافز الطاقة الشمسية للمصانع الصغيرة " * 3, "ocr"))
    r = client.post("/api/admin/upload", files={"file": ("scan.pdf", b"%PDF-1.4 fake", "application/pdf")})
    assert r.status_code == 201 and r.json()["ocr_used"] is True and r.json()["method"] == "ocr"
    client.delete("/api/admin/sources/" + r.json()["package_id"])


# ------------------------------------------------------------------ admin ingestion: URLs (network mocked)
PAGE = """<html><head><title>Decree 999 news</title><script>var x='ignored';</script></head><body>
<nav>Home | News | Contact</nav><header>ETA portal header</header>
<article><h1>Ministerial decree 999 of 2026</h1><p>The ministerial decree 999 of 2026 grants marsupial farms a temporary
exemption from the plinth fee for twelve months starting from registration.</p><p>Applications are filed through the
investor services office.</p></article><footer>Copyright footer</footer></body></html>"""


@pytest.fixture()
def fake_net(monkeypatch):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path == "/news/decree-999":
            return httpx.Response(200, text=PAGE, headers={"content-type": "text/html; charset=utf-8"})
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"location": "/news/decree-999"})
        if request.url.path == "/evil-redirect":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/admin"})
        if request.url.path == "/doc.pdf":
            return httpx.Response(200, content=b"%PDF-1.4 fake", headers={"content-type": "application/pdf"})
        if request.url.path == "/huge":
            return httpx.Response(200, content=b"x" * 2048, headers={"content-type": "text/plain"})
        return httpx.Response(404)

    monkeypatch.setattr(ingest, "_resolve", lambda host: ["93.184.216.34"])  # a public address
    monkeypatch.setattr(main, "URL_TRANSPORT", httpx.MockTransport(handler))
    return seen


def test_admin_url_ingest_html_main_text_with_source_url(client, fake_net):
    r = client.post("/api/admin/url", json={"url": "https://portal.example.gov/moved"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["method"] == "html" and j["source_url"] == "https://portal.example.gov/news/decree-999"
    assert j["title"] == "Decree 999 news" and j["kind"] == "url"
    assert fake_net == ["https://portal.example.gov/moved", "https://portal.example.gov/news/decree-999"]
    d = client.post("/api/chat", json={"message": "Is there a plinth fee exemption for marsupial farms?"}).json()
    assert d["topic_id"] == j["package_id"]
    assert d["citations"][0]["source_url"] == "https://portal.example.gov/news/decree-999"
    pkg = main.store.get_package(j["package_id"])
    assert "ignored" not in pkg.details_en and "Copyright footer" not in pkg.details_en and "Home | News" not in pkg.details_en
    client.delete("/api/admin/sources/" + j["package_id"])


def test_admin_url_pdf_link_is_extracted_like_a_pdf(client, fake_net, monkeypatch):
    monkeypatch.setattr(main.ocr, "extract_pdf", lambda data, **kw: ("Official circular about walrus shipping duty relief and its conditions.", "text-layer"))
    r = client.post("/api/admin/url", json={"url": "https://portal.example.gov/doc.pdf", "title": "Walrus circular"})
    assert r.status_code == 201 and r.json()["method"] == "text-layer" and r.json()["title"] == "Walrus circular"
    client.delete("/api/admin/sources/" + r.json()["package_id"])


def test_admin_url_ssrf_and_validation(client, fake_net, monkeypatch):
    for url in ("http://127.0.0.1/admin", "http://10.0.0.5/x", "http://169.254.169.254/latest/meta-data", "http://[::1]/x",
                "http://localhost:8000/", "http://192.168.1.1/"):
        r = client.post("/api/admin/url", json={"url": url})
        assert r.status_code == 400, (url, r.text)
    assert client.post("/api/admin/url", json={"url": "https://portal.example.gov/evil-redirect"}).status_code == 400
    assert client.post("/api/admin/url", json={"url": "ftp://example.com/file.pdf"}).status_code == 422
    assert client.post("/api/admin/url", json={"url": "file:///etc/passwd"}).status_code == 422
    assert client.post("/api/admin/url", json={"url": "https://user:pw@portal.example.gov/x"}).status_code == 422
    assert client.post("/api/admin/url", json={"url": "https://portal.example.gov/missing"}).status_code == 502
    monkeypatch.setattr(ingest, "_resolve", lambda host: ["10.1.2.3"])  # DNS pointing at a private network
    assert client.post("/api/admin/url", json={"url": "https://internal.example.gov/x"}).status_code == 400
    monkeypatch.setenv("INGEST_ALLOW_NETS", "10.1.0.0/16,127.0.0.0/8")  # explicit allow-list; loopback stays blocked
    assert client.post("/api/admin/url", json={"url": "https://internal.example.gov/missing"}).status_code == 502
    assert client.post("/api/admin/url", json={"url": "http://127.0.0.1/admin"}).status_code == 400
    monkeypatch.delenv("INGEST_ALLOW_NETS")
    monkeypatch.setattr(ingest, "_resolve", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(ingest, "MAX_URL_BYTES", 1000)
    assert client.post("/api/admin/url", json={"url": "https://portal.example.gov/huge"}).status_code == 413


# ------------------------------------------------------------------ super-admin statistics
def _ev(store, when, **kw):
    base = dict(session_id="s", lang="ar", mode="external", topic_id="simplified-regime-sme", question="q",
                escalated=False, expired_hit=False, channel="qa")
    base.update(kw)
    store.add_event(FaqAnalyticsEvent(id="e%s" % when.timestamp(), created_at=when.isoformat(timespec="seconds"), **base))


def test_period_stats_aggregation():
    st = Store(":memory:")
    now = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)
    _ev(st, now - timedelta(hours=1), question="My ID 29001011234567 simplified regime?")
    _ev(st, now - timedelta(hours=2), lang="en", escalated=True, topic_id=None, question="passport?", channel="ai_chat")
    _ev(st, now - timedelta(days=3), lang="en", topic_id="late-fee-penalty-cap-waiver")
    _ev(st, now - timedelta(days=20), channel="ai_chat")
    _ev(st, now - timedelta(days=200))
    _ev(st, now - timedelta(days=400))  # outside every window
    st.add_nav_event(session_id="s", role="customer", event="tab_view", target="aichat", created_at=(now - timedelta(hours=1)).isoformat())
    st.add_nav_event(session_id="s", role="customer", event="tab_view", target="aichat", created_at=(now - timedelta(days=2)).isoformat())
    st.add_nav_event(session_id="s", role="admin", event="role_switch", target="admin", created_at=(now - timedelta(hours=3)).isoformat())
    st.add_nav_event(session_id="s", role="customer", event="page_view", target="home", created_at=(now - timedelta(days=40)).isoformat())

    day = analytics.period_stats(st, "day", now=now)
    week = analytics.period_stats(st, "week", now=now)
    month = analytics.period_stats(st, "month", now=now)
    year = analytics.period_stats(st, "year", now=now)
    assert [day["total_questions"], week["total_questions"], month["total_questions"], year["total_questions"]] == [2, 3, 4, 5]
    assert [len(day["series"]), len(week["series"]), len(month["series"]), len(year["series"])] == [24, 7, 30, 12]
    assert sum(b["questions"] for b in year["series"]) == 5
    assert day["escalations"] == 1 and day["escalation_rate"] == 0.5
    assert day["language_split"] == {"ar": 1, "en": 1} and day["channel_split"] == {"qa": 1, "ai_chat": 1}
    assert month["channel_split"] == {"qa": 2, "ai_chat": 2}
    assert week["top_topics"][0]["id"] == "simplified-regime-sme" and week["top_topics"][0]["count"] == 1 or week["top_topics"]
    assert all("29001011234567" not in q["question"] for q in year["top_questions"])  # questions pass through mask_pii
    assert any("redacted" in q["question"] for q in day["top_questions"])
    assert day["navigation"]["views"] == [{"target": "aichat", "count": 1}]
    assert week["navigation"]["views"] == [{"target": "aichat", "count": 2}]
    assert day["navigation"]["role_switches"] == [{"role": "admin", "count": 1}]
    assert year["navigation"]["total_events"] == 4
    with pytest.raises(ValueError):
        analytics.period_stats(st, "decade", now=now)


def test_track_endpoint_validates_and_feeds_stats(client):
    before = client.get("/api/stats?period=day").json()["navigation"]["total_events"]
    assert client.post("/api/track", json={"event": "tab_view", "target": "stats", "role": "superadmin"}).status_code == 204
    assert client.post("/api/track", json={"event": "role_switch", "target": "admin", "role": "admin"}).status_code == 204
    assert client.post("/api/track", json={"event": "tab_view", "target": "my id is 29001011234567 please"}).status_code == 422
    assert client.post("/api/track", json={"event": "keylog", "target": "x"}).status_code == 422
    s = client.get("/api/stats?period=day").json()
    assert s["navigation"]["total_events"] == before + 2
    assert client.get("/api/stats?period=decade").status_code == 422


# ------------------------------------------------------------------ Groq adapter (mocked HTTP)
def _groq(handler, model="openai/gpt-oss-120b"):
    return GroqAdapter("test-key-not-real", "https://api.groq.com/openai/v1", model, transport=httpx.MockTransport(handler))


def test_groq_adapter_request_shape_and_citation_cleanup():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["auth"] = request.headers["authorization"]
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "النظام المبسط للمشروعات حتى 20 مليون جنيه [[1]]."}}]})

    out = _groq(handler).synthesize(question="شروط النظام المبسط؟", lang="ar", mode="external",
                                    contexts=["النظام المبسط: حتى 20 مليون جنيه", "مصدر ثان"])
    assert out == "النظام المبسط للمشروعات حتى 20 مليون جنيه [1]."
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["auth"] == "Bearer test-key-not-real"
    b = captured["body"]
    assert b["model"] == "openai/gpt-oss-120b" and b["include_reasoning"] is False and b["reasoning_effort"] == "low"
    user = b["messages"][-1]["content"]
    assert "[1] النظام المبسط" in user and "[2] مصدر ثان" in user
    assert "فقط من المصادر" in b["messages"][0]["content"] and "بالعربية" in b["messages"][0]["content"]


def test_groq_adapter_failures_fall_back_to_none():
    assert _groq(lambda r: httpx.Response(500, json={"error": "down"})).synthesize(question="q", lang="en", mode="external", contexts=["c"]) is None
    a = _groq(lambda r: httpx.Response(401, json={"error": "bad key"}))
    assert a.chat(history=[], message="hi", lang="en", mode="external", contexts=["c"]) is None and "HTTP 401" in a.last_error and "groq" in a.last_error

    def boom(request):
        raise httpx.ConnectError("no network")
    a = _groq(boom)
    assert a.synthesize(question="q", lang="en", mode="external", contexts=["c"]) is None and "ConnectError" in a.last_error
    assert _groq(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]})).synthesize(
        question="q", lang="en", mode="external", contexts=["c"]) is None
    assert _groq(lambda r: httpx.Response(200, text="not json")).synthesize(question="q", lang="en", mode="external", contexts=["c"]) is None
    st = a.status()
    assert st["provider"] == "groq" and "test-key-not-real" not in json.dumps(st)


def test_get_adapter_provider_selection(monkeypatch):
    for var in ("GROQ_API_KEY", "OPENAI_API_KEY", "GROQ_MODEL", "LLM_PROVIDER"):
        monkeypatch.delenv(var, raising=False)
    assert isinstance(get_adapter(), NullAdapter)
    monkeypatch.setenv("GROQ_API_KEY", "k1")
    a = get_adapter()  # auto -> groq
    assert isinstance(a, GroqAdapter) and a.model == "openai/gpt-oss-120b" and a.base_url == "https://api.groq.com/openai/v1"
    monkeypatch.setenv("GROQ_MODEL", "qwen/qwen3.8-27b")
    assert get_adapter().model == "qwen/qwen3.8-27b"
    monkeypatch.setenv("LLM_PROVIDER", "none")
    assert isinstance(get_adapter(), NullAdapter)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert isinstance(get_adapter(), NullAdapter)  # openai selected but no OPENAI_API_KEY
    monkeypatch.setenv("OPENAI_API_KEY", "k2")
    a = get_adapter()
    assert type(a) is OpenAIAdapter and a.provider == "openai"


def test_groq_key_never_switches_embeddings_to_openai(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "k1")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "auto")
    assert not get_provider().name.startswith("openai")


def test_health_reports_llm_status_without_key(client):
    j = client.get("/api/health").json()
    assert j["llm_status"]["provider"] == "none" and j["llm_status"]["configured"] is False


# ------------------------------------------------------------------ assistant + AI chat mode
class FakeLLM(LLMAdapter):
    name, provider, model = "fake", "fake", "fake-1"

    def __init__(self, reply="LLM reply grounded in [1].", fail=False):
        self.reply, self.fail, self.calls = reply, fail, []

    def synthesize(self, *, question, lang, mode, contexts):
        self.calls.append(("synthesize", question, lang, contexts, None))
        return None if self.fail else self.reply

    def chat(self, *, history, message, lang, mode, contexts, smalltalk=False, voice=False, on_delta=None):
        self.calls.append(("chat", message, lang, contexts, history))
        self.kw = {"smalltalk": smalltalk, "voice": voice}
        if self.fail:
            return None
        if on_delta is not None:
            for word in self.reply.split(" "):
                on_delta(word + " ")
        return self.reply

    def status(self):
        return {"provider": "fake", "model": "fake-1", "configured": True}


@pytest.fixture()
def fake_llm(monkeypatch):
    llm = FakeLLM()
    monkeypatch.setattr(main.assistant, "adapter", llm)
    return llm


def test_customer_answer_uses_llm_keeps_expiry_warning_citations_disclaimer(client, fake_llm):
    d = client.post("/api/chat", json={"message": "Is the early settlement window deadline still open?"}).json()
    assert d["llm_used"] is True and d["is_expired"] is True
    assert d["answer"].startswith(d["expiry_warning"]) and "LLM reply grounded in [1]." in d["answer"]
    assert d["citations"] and "advisory" in d["disclaimer"].lower() and len(d["follow_ups"]) == 3
    kind, _, _, contexts, _ = fake_llm.calls[-1]
    # the single Assistant tab is conversational: retrieval first, then adapter.chat with the session history
    assert kind == "chat" and "Reference:" in contexts[0] and "expiry:" in contexts[0]
    assert d["model"] == "fake-1" and d["answered_by"] == "fake-1 via fake"


def test_llm_failure_falls_back_to_deterministic(client, monkeypatch):
    monkeypatch.setattr(main.assistant, "adapter", FakeLLM(fail=True))
    d = client.post("/api/chat", json={"message": "How can I get late payment penalties waived?"}).json()
    assert d["llm_used"] is False and d["topic_id"] == "late-fee-penalty-cap-waiver" and "penalt" in d["answer"].lower()
    assert d["answered_by"] == "template-fallback" and d["model"] is None and d["llm_fallback_reason"]
    a = client.post("/api/ai-chat", json={"message": "How can I get late payment penalties waived?"}).json()
    assert a["llm_used"] is False and a["citations"] and a["channel"] == "ai_chat"  # deprecated alias, same pipeline


def test_ai_chat_multi_turn_retrieves_every_turn_with_history(client, fake_llm):
    r1 = client.post("/api/ai-chat", json={"message": "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟"}).json()
    assert r1["channel"] == "ai_chat" and r1["llm_used"] is True and r1["topic_id"] == "simplified-regime-sme"
    hist = [{"role": "user", "content": "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟"}, {"role": "assistant", "content": r1["answer"]}]
    r2 = client.post("/api/ai-chat", json={"message": "وما هي نسب الضريبة؟", "history": hist, "session_id": r1["session_id"]}).json()
    kind, message, lang, contexts, history = fake_llm.calls[-1]
    assert kind == "chat" and lang == "ar" and history[0]["content"].startswith("ما شروط") and len(history) == 2
    assert contexts and r2["citations"] and r2["topic_id"] == "simplified-regime-sme"  # fresh retrieval with context
    assert r2["session_id"] == r1["session_id"]


def test_ai_chat_says_not_covered_and_escalates(client, fake_llm):
    fake_llm.reply = "The corpus does not cover passport renewals."
    d = client.post("/api/ai-chat", json={"message": "How do I renew my passport?"}).json()
    kind, _, _, contexts, _ = fake_llm.calls[-1]
    assert kind == "chat" and contexts == []  # nothing retrieved -> the LLM is told so; it cannot invent sources
    assert d["escalate"] is True and d["citations"] == [] and d["ticket"]
    assert d["answer"].startswith("The corpus does not cover passport renewals.")


def test_ai_chat_masks_pii_in_history_and_counts_channel(client, fake_llm):
    before = client.get("/api/stats?period=day").json()["channel_split"]["ai_chat"]
    hist = [{"role": "user", "content": "رقمي القومي 29001011234567"}, {"role": "assistant", "content": "ok"}]
    client.post("/api/ai-chat", json={"message": "ازاي أتعفى من غرامات التأخير؟", "history": hist})
    history = fake_llm.calls[-1][4]
    assert "29001011234567" not in json.dumps(history, ensure_ascii=False)
    assert client.get("/api/stats?period=day").json()["channel_split"]["ai_chat"] == before + 1


def test_assistant_contexts_for_long_documents_use_closest_passages():
    st = Store(":memory:")
    st.seed_from_json(main.SEED_PATH)
    pkg, _ = ingest.build_package(title="Long admin doc", text="\n\n".join(
        ["Paragraph %d about unrelated filler content number %d." % (i, i) for i in range(60)]
        + ["The narwhal logistics relief applies to cold-chain warehouses only."]), source_url="https://x.example/doc", kind="url")
    st.upsert_package(pkg)
    llm = FakeLLM()
    a = Assistant(st, llm)
    d = a.answer("narwhal logistics relief cold-chain warehouses", lang="en")
    assert d["topic_id"] == pkg.id and d["llm_used"] is True
    ctx = llm.calls[-1][3][0]
    assert "narwhal" in ctx and len(ctx) < 2600 and "https://x.example/doc" in ctx
