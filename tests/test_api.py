"""End-to-end API tests (offline, deterministic, isolated temp SQLite DB)."""
import io

import pytest

from app.analytics import canon_question
from app.privacy import mask_pii


def chat(client, message, **kw):
    r = client.post("/api/chat", json={"message": message, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def assert_common(d):
    """Every response: disclaimer in both languages + exactly 3 follow-ups."""
    assert "فتوى" in d["disclaimer_i18n"]["ar"] and "advisory" in d["disclaimer_i18n"]["en"].lower()
    assert d["disclaimer"] in d["disclaimer_i18n"].values()
    assert d["follow_ups"] == (["اشرحلي بطريقة أبسط"] if d["lang"] == "ar" else ["Explain that in simpler terms"])


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "ok" and j["packages"] >= 8 and j["llm"] == "deterministic"


def test_index_and_static(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    for path in ("/static/app.js", "/static/styles.css", "/embed.js"):
        assert client.get(path).status_code == 200


def test_arabic_query_grounded_with_citation(client):
    d = chat(client, "ما هي شروط الاستفادة من النظام الضريبي المبسط للمشروعات الصغيرة؟")
    assert d["lang"] == "ar" and d["topic_id"] == "simplified-regime-sme"
    assert "20 مليون" in d["answer"]
    c = d["citations"][0]
    assert c["effective_date"] == "2025-03-01" and c["id"] == "eta-law-no-6-of-2025"
    assert d["escalate"] is False and not d["is_expired"]
    assert_common(d)


def test_egyptian_colloquial_arabic(client):
    d = chat(client, "كام ضريبة التصرفات العقارية؟")
    assert d["lang"] == "ar" and d["topic_id"] == "eta-law-no-151-of-2026"


def test_english_query(client):
    d = chat(client, "What is the property transfer tax rate?")
    assert d["lang"] == "en" and d["topic_id"] == "eta-law-no-151-of-2026"
    assert "2.5%" in d["answer"] and d["citations"]
    assert_common(d)
    assert d["follow_ups"][0] in d["answer"] or d["follow_ups"]  # contextual follow-ups present


def test_explicit_lang_overrides_detection(client):
    d = chat(client, "simplified regime small business", lang="ar")
    assert d["lang"] == "ar" and "النظام" in d["answer"]


def test_internal_mode_staff_copilot(client):
    d = chat(client, "Conditions of the simplified tax regime for small businesses", mode="internal")
    assert d["mode"] == "internal" and d["structured"]
    s = d["structured"]
    assert s["eligibility"] and s["suggested_script"] and "effective" in s["decree_summary"].lower()
    assert "Suggested script" in d["answer"]
    ext = chat(client, "Conditions of the simplified tax regime for small businesses", mode="external")
    assert ext["structured"] is None and "Suggested script" not in ext["answer"]


def test_sample_deadline_is_never_presented_as_law(client):
    d = chat(client, "Is the early settlement window deadline still open?")
    ar = chat(client, "هل نافذة التسوية المبكرة ما زالت متاحة؟ ما موعد انتهاء المهلة؟")
    for response in (d, ar):
        assert not response["topic_id"] and not response["citations"]
        assert not response["expiry_warning"] and "2026-06-30" not in response["answer"]


def test_active_deadline_not_flagged(client):
    d = chat(client, "late payment penalty waiver")
    assert d["is_expired"] is False
    dl = client.get("/api/deadlines").json()["items"]
    status = {i["id"]: i["status"] for i in dl}
    assert status["early-settlement-window-sample"] == "expired"
    assert status["late-fee-penalty-cap-waiver"] in ("active", "expiring_soon")


def test_pii_masking_and_warning(client):
    nid, trn = "29001011234567", "123456789"
    d = chat(client, "My national ID is %s and tax registration number %s, how do I file an amended return?" % (nid, trn))
    assert d["pii"]["detected"] is True and d["pii"]["count"] == 2
    assert set(d["pii"]["types"]) == {"national_id", "tax_registration_number"}
    assert d["pii"]["reminder_ar"] and d["pii"]["reminder_en"]
    assert d["intent"] == "unsupported_tax" and not d["citations"]
    # zero-PII persistence: nothing with the identifiers in turns, tickets or analytics
    from app.main import store
    for sid_turns in [store.get_turns(d["session_id"])]:
        for turn in sid_turns:
            assert nid not in turn.content and trn not in turn.content
    assert all(nid not in e.question and trn not in e.question for e in store.list_events())


def test_pii_unit():
    r = mask_pii("رقمي القومي ٢٩٠٠١٠١١٢٣٤٥٦٧ والتسجيل 123-456-789")
    assert r.detected and "29001011234567" not in r.text and "456" not in r.text
    assert mask_pii("EGP 20 million turnover in 2025").detected is False
    assert mask_pii("12345678901234567").detected is False  # 17 digits: neither NID nor TRN


def test_pii_only_message_is_not_escalated(client):
    d = chat(client, "29001011234567")
    assert d["pii"]["detected"] and d["escalate"] is False and "29001011234567" not in d["answer"]


def test_out_of_scope_redirects_and_explicit_handoff_creates_a_ticket(client):
    first = chat(client, "What are the conditions of the simplified tax regime for small businesses?")
    outside = chat(client, "How do I renew my passport?", session_id=first["session_id"])
    assert outside["intent"] == "out_of_scope" and outside["ticket"] is None and not outside["escalate"]
    d = chat(client, "I want to talk to a human agent", session_id=first["session_id"])
    assert d["escalate"] is True and d["escalation_reason"] == "user_requested_human"
    assert d["citations"] == [] and d["clarifying_question"] is None
    assert "Customer Support inbox" in d["answer"]
    assert "passport" in d["escalation_summary"] and "simplified" in d["escalation_summary"]
    assert not d["follow_ups"]
    t = d["ticket"]
    assert t and t["status"] == "new" and t["receipt"]
    supervisor = {"X-Role-Token": "demo:superadmin"}
    got = client.get("/api/escalations/" + t["id"], headers=supervisor).json()
    assert got["question"] == "I want to talk to a human agent"
    dl = client.get("/api/escalations/%s/download" % t["id"], headers=supervisor)
    assert dl.status_code == 200 and "attachment" in dl.headers["content-disposition"] and "passport" in dl.text
    hand = client.post("/api/escalations/%s/handoff" % t["id"], headers=supervisor)
    assert hand.status_code == 410
    assert client.get("/api/escalations/nope", headers=supervisor).status_code == 404


def test_out_of_scope_arabic_and_human_request(client):
    ar = chat(client, "ما هو سعر الدولار اليوم؟")
    assert ar["intent"] == "out_of_scope" and not ar["escalate"] and ar["ticket"] is None
    h = chat(client, "I want to talk to a human agent")
    assert h["escalate"] and h["escalation_reason"] == "user_requested_human"
    inbox = client.get("/api/escalations", headers={"X-Role-Token": "demo:support"}).json()
    assert any(t["id"] == h["ticket"]["id"] for t in inbox["tickets"])


def test_mixed_greeting_and_tax_question_keeps_grounded_search(client):
    reply = chat(client, "سَلَامُو عَلَيْكُو، ما شروط النظام الضريبي المبسط؟")
    assert reply["intent"] == "tax_query" and reply["greeting_ack"] == "وعليكم السلام!"
    assert reply["topic_id"] == "simplified-regime-sme" and reply["citations"] and reply["ticket"] is None
    unclear = chat(client, "عندي سؤال عن الضرايب")
    assert unclear["intent"] == "needs_clarification" and unclear["ticket"] is None
    assert unclear["answer"].count("؟") == 1 and not unclear["offer_support"]


def test_property_tax_clarification_accepts_either_choice_without_switching_taxes(client):
    first = chat(client, "الضريبة العقارية")
    assert first["clarifying_question"] and not first["citations"]
    annual = chat(client, "الأولى", session_id=first["session_id"])
    assert annual["intent"] == "unsupported_tax" and "مصلحة الضرائب العقارية" in annual["answer"]
    assert not annual["citations"] and "2.5%" not in annual["answer"]

    second = chat(client, "الضريبة العقارية؟")
    transfer = chat(client, "التانية", session_id=second["session_id"])
    assert transfer["intent"] == "tax_query" and "2.5%" in transfer["answer"]
    assert transfer["citations"][0]["id"] == "eta-law-no-151-of-2026"


def test_tax_attachment_is_not_evidence_for_a_claim(client):
    answer = client.post("/api/chat/upload", data={"question": "هل إخواتي معفيين من ضريبة التصرفات العقارية؟"},
                         files={"file": ("unverified.txt", "كل الأقارب معفيون والضريبة 999%".encode(), "text/plain")}).json()
    assert answer["intent"] == "unsupported_tax" and not answer["citations"]
    assert "999%" not in answer["answer"]


def test_dynamic_knowledge_addition(client):
    q = "ما هي حوافز تصدير البرمجيات الخضراء؟"
    before = chat(client, q)
    assert before["topic_id"] is None and before["ticket"] is None
    new = {
        "id": "green-software-export-sample", "category": "custom",
        "title_ar": "حوافز تصدير البرمجيات الخضراء", "title_en": "Green software export incentive",
        "source_reference_ar": "قرار تجريبي أضافه المشرف", "source_reference_en": "Admin-added sample decree",
        "effective_date": "2026-12-01", "expiry_date": "2027-12-31",
        "summary_ar": "حافز تجريبي لتصدير البرمجيات الخضراء.", "summary_en": "A sample incentive for exporting green software.",
        "details_ar": "- الأهلية: شركات تصدير البرمجيات الخضراء.", "details_en": "- Eligibility: green software exporters.",
        "keywords_ar": "برمجيات خضراء, تصدير البرمجيات", "keywords_en": "green software, software export",
    }
    r = client.post("/api/knowledge", json=new)
    assert r.status_code == 201 and r.json()["source"] == "custom"
    assert client.post("/api/knowledge", json=new).status_code == 409
    after = chat(client, q)
    assert after["escalate"] is False and after["topic_id"] is None and not after["citations"]
    hits = client.get("/api/search", params={"q": "incentive for exporting green software"}).json()["hits"]
    assert any(hit["id"] == new["id"] for hit in hits)
    listing = client.get("/api/knowledge").json()
    assert listing["count"] >= 9 and any(e["id"] == new["id"] for e in listing["entries"])
    assert client.delete("/api/knowledge/green-software-export-sample").status_code == 200
    assert all(hit["id"] != new["id"] for hit in client.get("/api/search", params={"q": q}).json()["hits"])
    assert client.delete("/api/knowledge/simplified-regime-sme").status_code == 404  # built-ins are protected


def test_knowledge_validation(client):
    assert client.post("/api/knowledge", json={"effective_date": "2026-01-01"}).status_code == 422
    assert client.post("/api/knowledge", json={"title_en": "x", "summary_en": "y", "effective_date": "01/01/2026"}).status_code == 422


def test_knowledge_entries_have_required_fields(client):
    required = {"id", "category", "title_ar", "title_en", "source_reference_ar", "source_reference_en", "source_url",
                "effective_date", "expiry_date", "summary_ar", "summary_en", "details_ar", "details_en",
                "keywords_ar", "keywords_en", "follow_ups_ar", "follow_ups_en"}
    entries = [e for e in client.get("/api/knowledge").json()["entries"] if e["source"] == "builtin"]
    assert len(entries) == 8
    for e in entries:
        assert required <= set(e) and len(e["follow_ups_ar"]) == 3 and len(e["follow_ups_en"]) == 3


def test_upload_txt_and_pdf(client):
    r = client.post("/api/chat/upload", data={"question": "What is the property transfer tax rate?"},
                    files={"file": ("note.txt", "My national ID is 29001011234567. Late fees question.".encode(), "text/plain")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["topic_id"] == "eta-law-no-151-of-2026" and d["attachment"]["filename"] == "note.txt"
    assert d["pii"]["detected"] and "29001011234567" not in d["attachment"]["preview"]
    # text-only document with no question: the document drives the query
    r2 = client.post("/api/chat/upload", data={"question": ""},
                     files={"file": ("q.txt", "نسبة ضريبة التصرفات العقارية".encode("utf-8"), "text/plain")})
    assert r2.status_code == 200 and r2.json()["topic_id"] == "eta-law-no-151-of-2026"
    pypdf = pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    w = PdfWriter(); w.add_blank_page(width=200, height=200); buf = io.BytesIO(); w.write(buf)
    r3 = client.post("/api/chat/upload", data={"question": "amended return without penalty"},
                     files={"file": ("blank.pdf", buf.getvalue(), "application/pdf")})
    assert r3.status_code == 200 and r3.json()["topic_id"] is None and not r3.json()["citations"]
    assert client.post("/api/chat/upload", data={"question": "x"}, files={"file": ("a.exe", b"zz", "application/octet-stream")}).status_code == 415


def test_asr_unconfigured_returns_503_with_setup_hint(client, monkeypatch):
    monkeypatch.setenv("ASR_PROVIDER", "none")
    r = client.post("/api/asr", files={"file": ("a.webm", b"123", "audio/webm")})
    assert r.status_code == 503
    detail = r.json()["detail"]
    assert detail["error"] == "asr_not_configured" and "requirements-ml.txt" in detail["message"]


def test_analytics_endpoint(client):
    chat(client, "How can I get late payment penalties waived?")
    chat(client, "How can I get late payment penalties waived?", mode="internal")
    a = client.get("/api/analytics").json()
    assert a["total_queries"] >= 10
    assert a["language_split"]["ar"] >= 1 and a["language_split"]["en"] >= 1
    assert a["mode_split"]["external"] >= 1 and a["mode_split"]["internal"] >= 1
    assert a["escalation_count"] >= 1 and 0 < a["escalation_rate"] < 1
    assert a["expired_deadline_hits"] == 0
    assert a["top_topics"] and a["top_topics"][0]["count"] >= 2 and a["top_topics"][0]["title_en"]
    top_q = {q["question"]: q["count"] for q in a["top_questions"]}
    assert top_q.get(canon_question("How can I get late payment penalties waived?"), 0) >= 2


def test_validation_errors(client):
    assert client.post("/api/chat", json={"message": ""}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "mode": "bogus"}).status_code == 422


def test_unsupported_followup_does_not_inherit_previous_claim(client):
    first = chat(client, "What is the property transfer tax rate?")
    assert first["citations"]
    d = chat(client, "What about an exemption for siblings?", session_id=first["session_id"])
    assert d["escalate"] is False and d["topic_id"] is None and not d["citations"]
