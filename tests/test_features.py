"""Tests for the v1.1 gap-closing features: hybrid vector retrieval, OCR, Whisper ASR,
official ETA corpus ingestion. Offline by default; real OCR / Whisper run when available."""
import io
import json
import shutil
from dataclasses import replace
from datetime import date
from pathlib import Path

import httpx
import pytest

from app import asr, ocr
from app.embeddings import (QWEN3_ENGLISH_QUERY_INSTRUCTION, QWEN3_MODEL, QWEN3_QUERY_INSTRUCTION, HashingEmbedder,
                            Qwen3Embedder, cosine, get_provider)
from app.official import document_to_package, load_corpus, split_passages
from app.rag import Assistant, Hit, SearchVerificationError, tokenize
from app.store import Store
from app.tax_answers import question_key, reviewed_form_request

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SEED = ROOT / "data" / "tax_packages.json"
HAVE_OCR = ocr.is_available()
FONT_CANDIDATES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                   "/Library/Fonts/Arial.ttf", "C:/Windows/Fonts/arial.ttf"]


def _font(size=34):
    from PIL import ImageFont
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _text_image(lines):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1400, 120 + 70 * len(lines)), "white")
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((50, 50 + 70 * i), line, fill="black", font=_font())
    return img


OCR_LINES = ["Question about the simplified tax regime", "for small businesses with turnover", "under EGP 20 million"]


# ------------------------------------------------------------------ embeddings / hybrid retrieval
def test_hashing_embeddings_are_dense_normalized_and_semantic():
    e = HashingEmbedder(tokenizer=tokenize)
    a, b, c = e.embed(["late payment penalty waiver", "waiving penalties for late payments", "passport renewal appointment"])
    assert len(a) == 512 and abs(sum(x * x for x in a) - 1.0) < 1e-6
    assert sum(1 for x in a if x) > 10  # dense, not one-hot
    assert cosine(a, b) > cosine(a, c) + 0.2
    assert e.embed(["same text"]) == e.embed(["same text"])  # deterministic across runs
    ar1, ar2, ar3 = e.embed(["غرامات التأخير", "الإعفاء من غرامة التأخير في السداد", "تجديد جواز السفر"])
    assert cosine(ar1, ar2) > cosine(ar1, ar3)


def test_provider_selection_falls_back_to_hashing_offline(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hashing")
    assert get_provider().name == "hashing"
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("EMBEDDING_BASE_URL", "http://127.0.0.1:9/v1")  # nothing listens -> graceful fallback
    assert get_provider().name == "hashing"


def test_qwen3_uses_retrieval_instruction_for_queries_only(monkeypatch):
    requests = []

    def ollama(request):
        assert request.url.path == "/api/embed"
        body = json.loads(request.content)
        requests.append(body)
        assert body["model"] == QWEN3_MODEL and body["truncate"] is False
        return httpx.Response(200, json={"model": QWEN3_MODEL, "embeddings": [
            [2.0] + [0.0] * 1023 for _ in body["input"]
        ]})

    monkeypatch.setenv("EMBEDDING_PROVIDER", "qwen3")
    provider = get_provider()
    assert isinstance(provider, Qwen3Embedder)
    provider._client.close()
    with httpx.Client(transport=httpx.MockTransport(ollama)) as mocked:
        provider._client = mocked
        assert len(provider.embed(["نص القانون"] * 17)) == 17
        query = "إيه شروط التيسير؟"
        assert provider.embed_one(query) == [1.0] + [0.0] * 1023
        english_query = "What are the conditions for the simplified scheme?"
        assert provider.embed_one(english_query) == [1.0] + [0.0] * 1023
    assert [len(r["input"]) for r in requests] == [16, 1, 1, 1]
    assert requests[0]["input"][0] == "نص القانون"
    assert requests[2]["input"][0] == f"Instruct: {QWEN3_QUERY_INSTRUCTION}\nQuery:{query}"
    assert requests[3]["input"][0] == f"Instruct: {QWEN3_ENGLISH_QUERY_INSTRUCTION}\nQuery:{english_query}"


def test_failed_qwen3_reindex_preserves_stored_vectors():
    store = Store(":memory:")
    store.seed_from_json(SEED)
    Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    old_vectors = [(c.id, c.embedding_model, c.embedding) for c in store.list_chunks()]
    provider = Qwen3Embedder()
    provider._client.close()
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(503))) as mocked:
        provider._client = mocked
        with pytest.raises(SearchVerificationError):
            Assistant(store, embedder=provider)
    assert [(c.id, c.embedding_model, c.embedding) for c in store.list_chunks()] == old_vectors


def test_qwen3_hybrid_balances_rank_and_applies_confidence_filter():
    store = Store(":memory:")
    store.seed_from_json(SEED)
    lexical, semantic, weak = store.list_packages()[:3]
    hits = [Hit(lexical, 0, .45, lexical=50, dense=.40),
            Hit(semantic, 0, .08, lexical=0, dense=.64),
            Hit(weak, 0, .90, lexical=49, dense=.35)]
    ranked, _ = Assistant._rank_hits(hits, Qwen3Embedder.dense_threshold,
                                     Qwen3Embedder.dense_floor, Qwen3Embedder.hybrid_semantic_weight)
    assert [hit.pkg.id for hit in ranked] == [semantic.id, lexical.id]


@pytest.mark.parametrize(("scores", "matches"), [
    ((.54, .50, .40, .39, .37), 2),
    ((.54, .50, .47, .46, .44), 0),
    ((.51, .49, .39, .37, .36), 0),
])
def test_english_arabic_passage_admission_requires_a_strong_query_peak(scores, matches):
    store = Store(":memory:")
    store.seed_from_json(SEED)
    packages = store.list_packages()[:5]
    hits = [Hit(pkg, 0, 0, dense=score) for pkg, score in zip(packages, scores)]
    ranked, _ = Assistant._rank_hits(hits, .57, .38, .90, cross_language=frozenset(pkg.id for pkg in packages))
    assert [hit.pkg.id for hit in ranked] == [pkg.id for pkg in packages[:matches]]


def test_english_search_matches_exact_instrument_number_year_and_type(monkeypatch):
    store = Store(":memory:")
    for source_id in ("eta-law-no-7-of-2025", "eta-law-no-7-of-2026", "eta-qarar-no-7-of-2025"):
        store.upsert_package(document_to_package({"id": source_id, "title_ar": "مستند رسمي",
            "text": "نص المستند الرسمي والمادة الأولى", "url": f"https://example.test/{source_id}.pdf"}))
    provider = Qwen3Embedder()
    monkeypatch.setattr(provider, "embed", lambda texts: [[1.0] + [0.0] * 1023 for _ in texts])
    assistant = Assistant(store, embedder=provider)
    packages = store.list_packages()
    assert len(assistant._current_index().arabic_only) == 3
    monkeypatch.setattr(assistant, "_score_hits", lambda index, query: [Hit(pkg, 0, .1, dense=.47) for pkg in packages])

    assert [hit.pkg.id for hit in assistant.retrieve("Find LAW No. 7/2025")[0]] == ["eta-law-no-7-of-2025"]
    assert [hit.pkg.id for hit in assistant.retrieve("Decision 7 of 2025")[0]] == ["eta-qarar-no-7-of-2025"]
    assert assistant.retrieve("Find Law 7 of 2024")[0] == []


def test_numbered_official_forms_rank_above_documents_that_mention_them(monkeypatch):
    store = Store(":memory:")
    for form in ("1-10", "1-11", "20"):
        source_id = f"eta-law6-2025-form-{form}"
        title = f"نموذج رقم {form.replace('-', '/')}"
        store.upsert_package(document_to_package({
            "id": source_id, "title_ar": title, "text": f"{title} للمشروعات الخاضعة للنظام المبسط",
            "category": "eta_public_resource", "document_type": "form",
            "url": f"https://example.test/forms.pdf#page={form}",
            "keywords_ar": ["قرار وزير المالية رقم 420 لسنة 2025"],
        }))
    store.upsert_package(document_to_package({
        "id": "eta-law-no-6-of-2025", "title_ar": "قانون النظام المبسط",
        "text": "القانون يشير إلى نموذج رقم 20", "url": "https://example.test/law.pdf",
    }))
    provider = Qwen3Embedder()
    monkeypatch.setattr(provider, "embed", lambda texts: [[1.0] + [0.0] * 1023 for _ in texts])
    assistant = Assistant(store, embedder=provider)
    packages = store.list_packages()
    monkeypatch.setattr(assistant, "_score_hits", lambda index, query: [
        Hit(pkg, 0, .1, dense=.72 if pkg.document_type != "form" else .47) for pkg in packages
    ])

    for query, form in (
        ("Find Form No. 20 for Law 6 of 2025", "20"),
        ("Find Form 1-11 under Decree 420 of 2025", "1-11"),
        ("Show me Form #20", "20"),
        ("فين النموذج رقم (١ / ١٠) حسب قرار ٤٢٠ لسنة ٢٠٢٥؟", "1-10"),
    ):
        first = assistant.retrieve(query)[0][0]
        assert first.pkg.id == f"eta-law6-2025-form-{form}"
        assert first.pkg.source_url == f"https://example.test/forms.pdf#page={form}"
    for query in ("Find Form 20 under Law 6 of 2026", "Form 20 under Decree 777 of 2025",
                  "عايز نموذج ٢٠ الخاص بالقانون رقم ٩١ لسنة ٢٠٠٥",
                  "Find Form 201", "Find Form 20/2025", "Find Law 6 of 2025"):
        assert all(hit.pkg.document_type != "form" for hit in assistant.retrieve(query)[0])


def test_natural_form_lookup_ranks_and_cites_only_the_reviewed_eta_page(monkeypatch):
    cases = (
        ("Where do I apply for the simplified tax scheme for my shop?", "1/10", 253),
        ("فين ألاقي طلب الانضمام للنظام الضريبي المبسط؟", "1/10", 253),
        ("Can you send me the application for withdrawing from the simplified tax regime?", "1/11", 255),
        ("عايز أطلع من نظام الضرايب المبسط. أقدم أنهي طلب؟", "1/11", 255),
        ("Where can I get the yearly tax return for a business in the simplified tax regime?", "20", 254),
        ("أنهي إقرار ضريبة دخل أستخدمه لو بتحاسب بالنظام المبسط؟", "20", 254),
    )
    store = Store(":memory:")
    for query, number, page in cases[::2]:
        form = reviewed_form_request(question_key(query))
        assert form and form.number == number and form.page == page
        store.upsert_package(document_to_package({
            "id": form.source_id, "title_ar": form.title_ar, "text": form.excerpt,
            "category": "eta_public_resource", "document_type": "form", "url": form.url,
        }))
    provider = Qwen3Embedder()
    monkeypatch.setattr(provider, "embed", lambda texts: [[1.0] + [0.0] * 1023 for _ in texts])
    assistant = Assistant(store, embedder=provider)
    packages = store.list_packages()
    monkeypatch.setattr(assistant, "_score_hits", lambda index, query: [Hit(pkg, 0, .1, dense=.47) for pkg in packages])

    for query, number, page in cases:
        first = assistant.retrieve(query)[0][0].pkg
        reply = assistant.answer(query)
        assert first.id == reply["topic_id"] and number in reply["answer"]
        assert reply["answered_by"] == "verified-source" and reply["evidence"]
        assert reply["citations"][0]["source_url"] == first.source_url
        assert first.source_url.endswith(f".pdf#page={page}")

    for query in ("Can I leave the simplified tax regime early?", "فين إقرار القيمة المضافة للنظام المبسط؟",
                  "فين ألاقي الإقرار السنوي للنظام المبسط الخاص بالقانون رقم ٩١ لسنة ٢٠٠٥؟",
                  "Where can I find the annual tax return for the simplified regime in France?"):
        assert not assistant.answer(query)["citations"]
        assert assistant.retrieve(query)[0] == []

    form = reviewed_form_request(question_key(cases[0][0]))
    pkg = store.get_package(form.source_id)
    store.upsert_package(replace(pkg, source_url="https://example.test/forms.pdf"))
    assert not assistant.answer(cases[0][0])["citations"]


def test_public_media_remains_searchable_without_displacing_the_law(monkeypatch):
    store = Store(":memory:")
    provider = Qwen3Embedder()
    monkeypatch.setattr(provider, "embed", lambda texts: [[1.0] + [0.0] * 1023 for _ in texts])
    assistant = Assistant(store, embedder=provider)
    law = document_to_package({"id": "eta-law-no-6-of-2025", "title_ar": "قانون تيسيرات المشروعات الصغيرة",
        "text": "هذا هو النص الرسمي للتيسيرات الضريبية للمشروعات الصغيرة", "url": "https://example.test/law.pdf"})
    media = replace(law, id="eta-media-video", category="eta_media", source_url="https://example.test/video")
    monkeypatch.setattr(assistant, "_score_hits", lambda index, query: [
        Hit(law, 0, .5, lexical=2, dense=.65),
        Hit(media, 0, .5, lexical=2, dense=.71),
    ])
    assert [h.pkg.id for h in assistant.retrieve("ما هي تيسيرات المشروعات الصغيرة؟")[0]] == [law.id, media.id]
    monkeypatch.setattr(assistant, "_score_hits", lambda index, query: [
        Hit(law, 0, .1, lexical=0, dense=.40),
        Hit(media, 0, .6, lexical=4, dense=.57, title_matches=3),
    ])
    assert [h.pkg.id for h in assistant.retrieve("ندوة تيسيرات المشروعات الصغيرة")[0]] == [media.id]


def test_search_returns_unavailable_if_query_embedding_fails(client, monkeypatch):
    from app.main import assistant

    def unavailable(_query):
        raise httpx.ConnectError("embedding server offline")

    monkeypatch.setattr(assistant.embedder, "embed_one", unavailable)
    response = client.get("/api/search", params={"q": "تسوية النزاع الضريبي"})
    assert response.status_code == 503
    assert "embedding provider" in response.json()["detail"]


def test_health_exposes_vector_retrieval(client):
    j = client.get("/api/health").json()
    assert j["embedding_provider"] == "hashing" and "dense-vector" in j["retrieval_backend"]
    r = j["retrieval"]
    assert r["indexed_vectors"] > 0 and r["embedded_chunks"] == r["total_chunks"] > 0
    assert "asr" in j and "ocr" in j and "official_documents" in j


@pytest.fixture
def starter_search(monkeypatch):
    from app import main

    store = Store()
    store.seed_from_json(SEED)
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "assistant", Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize)))
    try:
        yield
    finally:
        store._db.close()


def test_search_score_cannot_authorize_an_answer(client, starter_search):
    question = "How can I get late payment penalties waived?"
    top = client.get("/api/search", params={"q": question}).json()["hits"][0]
    assert top["dense"] > 0.2 and top["bm25"] > 0 and top["score"] >= top["bm25"]
    response = client.post("/api/chat", json={"message": question}).json()
    assert response["intent"] == "unsupported_tax" and not response["citations"]


def test_search_endpoint_ranks_by_hybrid_score(client, starter_search):
    j = client.get("/api/search", params={"q": "غرامات التأخير 29001011234567"}).json()
    assert "29001011234567" not in j["query"]
    assert j["hits"][0]["id"] == "late-fee-penalty-cap-waiver"
    assert all(h["dense"] >= 0 for h in j["hits"])
    scores = [h["score"] for h in j["hits"]]
    assert scores == sorted(scores, reverse=True)


def test_official_tax_material_excludes_demo_sources_from_bilingual_search():
    store = Store(":memory:")
    store.seed_from_json(SEED)
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    demo = store.get_package("simplified-regime-sme")
    demo_only = store.get_package("early-settlement-window-sample")
    contest = document_to_package({"id": "track-brief", "publisher": "itida", "category": "itida_track",
                                  "url": "https://impacthackathon.itida.gov.eg/tracks/TAX-02",
                                  "title_ar": "قواعد المسابقة", "text": "هذه المادة تصف قواعد المسابقة ولا تفسر التشريعات."})
    store.upsert_package(contest)
    queries = [demo.title_en, demo.title_ar]
    for query in queries:
        assert assistant.retrieve(query)[0][0].pkg.id == demo.id
    assert assistant.retrieve(demo_only.title_en)[0][0].pkg.id == demo_only.id

    official = document_to_package({"id": "eta-law-6", "url": "https://www.eta.gov.eg/law-6.pdf",
                                   "title_ar": demo.title_ar, "title_en": demo.title_en,
                                   "text": "يحدد المستند الرسمي شروط النظام الضريبي المبسط للمشروعات الصغيرة."})
    store.upsert_package(official)
    for query in queries:
        hits, _ = assistant.retrieve(query)
        assert all(hit.pkg.source != "builtin" for hit in hits)
    assert assistant.retrieve(demo.title_ar)[0][0].pkg.id == official.id
    assert all(hit.pkg.source != "builtin" for hit in assistant.retrieve(demo_only.title_en)[0])
    _, readiness = assistant.search_readiness()
    assert readiness[demo.id] == {"status": "inactive"}
    assert readiness[official.id]["status"] == "ready"
    assert store.get_package(demo.id) is not None

    custom = replace(official, id="staff-checklist", source="custom", category="admin_link",
                     title_en="Contractor record checklist", details_en="Contractor record checklist and invoices.")
    store.upsert_package(custom)
    assert any(hit.pkg.id == custom.id for hit in assistant.retrieve(custom.title_en)[0])


def test_dense_retrieval_rescues_query_with_no_lexical_overlap():
    """A misspelled query has zero BM25 overlap but the char-n-gram vectors still find the entry."""
    store = Store(":memory:")
    store.seed_from_json(SEED)
    a = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    hits, _ = a.retrieve("simplifid regme smallbusiness")
    assert hits, "dense similarity should retrieve something"
    assert hits[0].pkg.id == "simplified-regime-sme"
    assert hits[0].lexical == 0 and hits[0].dense >= a.embedder.dense_threshold


def test_hot_added_entry_is_embedded_immediately(client):
    body = {"id": "custom-vector-check", "title_en": "Green investment carbon credit incentive",
            "summary_en": "Incentive for verified carbon credit projects.", "effective_date": "2026-01-01",
            "keywords_en": "carbon credit, green investment"}
    assert client.post("/api/knowledge", json=body).status_code == 201
    from app.main import store
    chunks = [c for c in store.list_chunks() if c.package_id == "custom-vector-check"]
    assert chunks and all(c.embedding and c.embedding_model == "hashing" for c in chunks)
    j = client.get("/api/search", params={"q": "carbon credit incentive"}).json()
    assert j["hits"][0]["id"] == "custom-vector-check" and j["hits"][0]["dense"] > 0.3
    client.delete("/api/knowledge/custom-vector-check")


def test_embeddings_persist_and_are_reused(tmp_path):
    db = tmp_path / "kb.db"
    s1 = Store(db)
    s1.seed_from_json(SEED)
    Assistant(s1, embedder=HashingEmbedder(tokenizer=tokenize))
    first = {c.id: c.embedding for c in s1.list_chunks()}
    s2 = Store(db)
    s2.seed_from_json(SEED)  # restart: re-seeding keeps vectors of unchanged passages
    assert all(c.embedding is not None for c in s2.list_chunks())
    assert len(first) == len(s2.list_chunks())


@pytest.mark.parametrize(("text", "lang"), [
    ("Keep the original expense ledger and receipts for the project.", "en"),
    ("احتفظ بدفتر المصروفات الأصلي وإيصالات المشروع عند المراجعة.", "ar"),
])
def test_uploaded_source_creates_one_native_passage(text, lang):
    from app.ingest import build_package, extract_file

    original, method = extract_file("audit.txt", text.encode("utf-8"))
    package, count = build_package(title="Audit source", text=original, source_url="", kind="upload", method=method)
    assert count == 1
    assert [(chunk.lang, chunk.text) for chunk in Store.package_chunks(package)] == [(lang, text)]


@pytest.mark.skipif(not __import__("app.embeddings", fromlist=["x"]).sentence_transformers_installed(),
                    reason="sentence-transformers not installed (optional requirements-ml.txt)")
def test_sentence_transformers_provider_if_model_cached():
    from app.embeddings import DEFAULT_ST_MODEL, SentenceTransformerEmbedder, st_model_cached
    if not st_model_cached(DEFAULT_ST_MODEL):
        pytest.skip("multilingual model not cached locally")
    e = SentenceTransformerEmbedder()
    a, b, c = e.embed(["How do I get late payment penalties waived?", "إعفاء من غرامات التأخير في سداد الضريبة",
                       "best pizza restaurant in Cairo"])
    assert cosine(a, b) > cosine(a, c)  # cross-lingual semantic match
    store = Store(":memory:")
    store.seed_from_json(SEED)
    hits, _ = Assistant(store, embedder=e).retrieve("ازاي اتعفى من غرامات التأخير")
    assert hits and hits[0].pkg.id == "late-fee-penalty-cap-waiver"


# ------------------------------------------------------------------ OCR
@pytest.mark.skipif(not HAVE_OCR, reason="tesseract (ara+eng) not installed")
def test_ocr_image_upload_real_tesseract(client):
    buf = io.BytesIO()
    _text_image(OCR_LINES).save(buf, format="PNG")
    r = client.post("/api/chat/upload", data={"question": ""}, files={"file": ("scan.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["attachment"]["extraction"] == "ocr"
    assert "simplified" in d["attachment"]["preview"].lower()
    assert d["topic_id"] == "simplified-regime-sme"


@pytest.mark.skipif(not (HAVE_OCR and shutil.which("pdftoppm")), reason="tesseract/pdftoppm not installed")
def test_ocr_scanned_pdf_upload_real_tesseract(client):
    buf = io.BytesIO()
    _text_image(OCR_LINES + ["National ID 29001011234567"]).save(buf, format="PDF", resolution=150)
    pdf = buf.getvalue()
    text, _ = ocr.pdf_text_layer(pdf)
    assert text == ""  # image-only PDF: no text layer
    r = client.post("/api/chat/upload", data={"question": ""}, files={"file": ("scanned.pdf", pdf, "application/pdf")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["attachment"]["extraction"] == "ocr" and d["topic_id"] == "simplified-regime-sme"
    assert "29001011234567" not in d["attachment"]["preview"] and d["pii"]["detected"]


@pytest.mark.skipif(not HAVE_OCR, reason="tesseract (ara+eng) not installed")
def test_ocr_arabic_image_real_tesseract():
    from PIL import features
    if not features.check("raqm"):
        pytest.skip("Pillow without libraqm cannot shape Arabic text for the synthetic image")
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for f in ["/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        if Path(f).exists():
            font = ImageFont.truetype(f, 44)
            break
    img = Image.new("RGB", (1200, 200), "white")
    ImageDraw.Draw(img).text((1150, 60), "غرامات التأخير", fill="black", font=font, anchor="ra", direction="rtl")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    assert "غرامات" in ocr.ocr_image_bytes(buf.getvalue())


def test_ocr_upload_falls_back_cleanly_when_tesseract_missing(client, monkeypatch):
    """Without the OCR binary, images get a clear 501 and scanned PDFs degrade gracefully (mocked)."""
    def boom(*a, **k):
        raise ocr.OCRUnavailable("apt-get install tesseract-ocr tesseract-ocr-ara")
    monkeypatch.setattr(ocr, "ocr_pil_image", boom)
    monkeypatch.setattr(ocr, "ocr_pdf_bytes", boom)
    buf = io.BytesIO()
    _text_image(["x"]).save(buf, format="PNG")
    r = client.post("/api/chat/upload", data={"question": "late fees"}, files={"file": ("a.png", buf.getvalue(), "image/png")})
    assert r.status_code == 501 and "tesseract" in r.json()["detail"]
    pdf = io.BytesIO()
    _text_image(["x"]).save(pdf, format="PDF")
    r2 = client.post("/api/chat/upload", data={"question": "late fees waiver"}, files={"file": ("s.pdf", pdf.getvalue(), "application/pdf")})
    assert r2.status_code == 200 and r2.json()["attachment"]["extraction"].startswith("text-layer")


def test_ocr_mocked_pipeline_routes_scanned_pdf_to_ocr(monkeypatch):
    monkeypatch.setattr(ocr, "ocr_pdf_bytes", lambda data, max_pages=None, dpi=None: "ocr text about dispute settlement")
    pdf = io.BytesIO()
    _text_image(["x"]).save(pdf, format="PDF")
    assert ocr.extract_pdf(pdf.getvalue()) == ("ocr text about dispute settlement", "ocr")


def test_normalize_text_fixes_arabic_presentation_forms():
    assert ocr.normalize_text("ﻗﺎﻧﻮﻥ ﺭﻗﻢ") == "قانون رقم"


# ------------------------------------------------------------------ ASR (Whisper)
def test_asr_endpoint_wiring_masks_pii(client, monkeypatch):
    monkeypatch.setattr(asr, "transcribe_detailed", lambda data, filename, lang: {
        "text": "رقمي القومي 29001011234567 وعايز أعرف غرامات التأخير", "language": "ar",
        "provider": "faster-whisper", "model": "tiny", "duration": 2.0})
    r = client.post("/api/asr", data={"lang": "ar"}, files={"file": ("clip.webm", b"fake", "audio/webm")})
    assert r.status_code == 200
    j = r.json()
    assert "29001011234567" not in j["text"] and j["pii"]["detected"] and j["provider"] == "faster-whisper"


def test_asr_provider_resolution(monkeypatch):
    monkeypatch.setenv("ASR_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert asr.provider() == "none" and not asr.is_enabled()
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert asr.provider() == "openai"
    monkeypatch.setenv("ASR_PROVIDER", "none")
    with pytest.raises(asr.ASRNotConfigured):
        asr.transcribe(b"abc", "a.wav")


def test_asr_openai_provider_posts_to_transcriptions(monkeypatch):
    import httpx
    seen = {}

    def fake_post(url, data=None, files=None, headers=None, timeout=None):
        seen.update(url=url, data=data, auth=headers["Authorization"], fname=files["file"][0])
        return httpx.Response(200, json={"text": "late fees"}, request=httpx.Request("POST", url))
    monkeypatch.setenv("ASR_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(httpx, "post", fake_post)
    out = asr.transcribe_detailed(b"RIFF....", "clip.wav", "en")
    assert out["text"] == "late fees" and out["provider"] == "openai"
    assert seen["url"].endswith("/audio/transcriptions") and seen["data"]["language"] == "en" and seen["fname"] == "clip.wav"


@pytest.mark.skipif(not asr._faster_whisper_installed(), reason="faster-whisper not installed (requirements-ml.txt)")
def test_real_whisper_transcribes_wav_fixture(client, monkeypatch):
    monkeypatch.setenv("ASR_PROVIDER", "faster-whisper")
    monkeypatch.setenv("ASR_MODEL", "tiny")
    try:
        asr._load_local_model()
    except Exception as exc:  # pragma: no cover - offline CI without a cached model
        pytest.skip("Whisper tiny model unavailable offline: %s" % exc)
    wav = (FIXTURES / "sample_en.wav").read_bytes()
    r = client.post("/api/asr", data={"lang": "en"}, files={"file": ("sample_en.wav", wav, "audio/wav")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["provider"] == "faster-whisper" and j["duration"] > 1
    words = j["text"].lower()
    # Whisper "tiny" on a synthetic espeak voice: assert on the robustly recognised words
    assert "small business" in words and "egypt" in words, words


# ------------------------------------------------------------------ official ETA corpus
def test_split_passages_bounds():
    text = ("مادة 1\nيعمل بأحكام هذا القانون. " * 40) + "\n\n" + "short"
    ps = split_passages(text, max_chars=300)
    assert ps and all(len(p) <= 480 for p in ps)


def test_parse_portal_extracts_official_pdf_links():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ingest_eta", ROOT / "data" / "ingest_eta.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    html = ('<a href="https://eta.gov.eg/sites/default/files/2025-02/law_no.6.of_.2025.pdf">القانون رقم 6 لسنة 2025</a>'
            '<a href="/sites/default/files/x.pdf"><span>نموذج</span></a><a href="/x.html">no</a>')
    docs = mod.parse_portal(html)
    assert [d["file"] for d in docs] == ["law_no.6.of_.2025.pdf", "x.pdf"]
    assert docs[0]["title_ar"] == "القانون رقم 6 لسنة 2025" and docs[1]["url"].startswith("https://www.eta.gov.eg/")
    assert mod.slug_for("law_no.6.of_.2025.pdf") == "eta-law-no-6-of-2025"


@pytest.mark.skipif(not (HAVE_OCR and shutil.which("pdftoppm")), reason="tesseract/pdftoppm not installed")
def test_ingest_cli_extracts_manual_scanned_pdf(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ingest_eta2", ROOT / "data" / "ingest_eta.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    pdf = tmp_path / "support_guide.pdf"
    _text_image(["Technical support guide", "dispute settlement procedure"]).save(pdf, format="PDF", resolution=150)
    monkeypatch.setattr(mod, "CORPUS", tmp_path / "corpus.json")
    assert mod.main(["extract", "--files", str(pdf), "--title-ar", "دليل الدعم الفني", "--url", "https://example.org/g.pdf"]) == 0
    corpus = json.loads((tmp_path / "corpus.json").read_text(encoding="utf-8"))
    doc = corpus["documents"][0]
    assert doc["extraction_method"] == "ocr" and "support" in doc["text"].lower()
    store = Store(":memory:")
    assert load_corpus(store, tmp_path / "corpus.json") == 1
    assert store.get_package(doc["id"]).source == "official"


@pytest.mark.skipif(not (ROOT / "data" / "official_corpus.json").exists(), reason="official corpus not extracted")
def test_official_corpus_is_grounded_and_retrievable():
    corpus = json.loads((ROOT / "data" / "official_corpus.json").read_text(encoding="utf-8"))
    all_docs = corpus["documents"]
    docs = [d for d in all_docs if d.get("file", "").endswith(".pdf")]  # the ETA PDFs (HTML / ITIDA entries: test_ingest_html.py)
    assert len(docs) >= 10
    assert all(d["url"].startswith(("https://eta.gov.eg/", "https://www.eta.gov.eg/", "https://portal.eta.gov.eg/"))
               for d in docs)
    assert all(d["extraction_method"] in ("text-layer", "ocr", "ocr-best-of-psm", "ocr-with-checked-provisions",
                                         "verified-transcription")
               and d["text"] for d in docs)
    store = Store(":memory:")
    store.seed_from_json(SEED)
    n = load_corpus(store, ROOT / "data" / "official_corpus.json")
    assert n == len(all_docs)
    a = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    hits, _ = a.retrieve("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016")
    assert any(hit.pkg.id.startswith("eta-") and hit.pkg.source_url.endswith(".pdf") for hit in hits)
    original_query = "الضريبة العقارية"
    assert a.retrieve(original_query)[0]
    response = a.answer(original_query, lang="ar")
    assert response["intent"] == "needs_clarification" and not response["citations"]
    for off_topic in ("best pizza restaurant", "passport renewal appointment", "weather in cairo tomorrow",
                      "تجديد جواز السفر", "عايز أجدد الباسبور"):
        assert a.retrieve(off_topic) == ([], 0.0), off_topic
    tax_passport, _ = a.retrieve("هل لازم أجدد جواز السفر للتسجيل الضريبي؟")
    assert any(hit.pkg.source == "official" for hit in tax_passport)
    passport = a.answer("تجديد جواز السفر", lang="ar")
    assert passport["intent"] == "out_of_scope" and not passport["citations"]
    pkg = document_to_package(docs[0])
    assert pkg.source == "official" and pkg.effective_date == docs[0]["effective_date"] != ""


# ------------------------------------------------------------------ ETA PDF digit / OCR cleanup + verified dates
def _load_ingest():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ingest_eta_cleanup", ROOT / "data" / "ingest_eta.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


INGEST = _load_ingest()
OFFICIAL_DIR = ROOT / "data" / "official"
HAVE_ETA_PDFS = (OFFICIAL_DIR / "law.no_.148.of_.2026.pdf").exists() and bool(shutil.which("pdftotext"))


def test_fix_reversed_arabic_digits_years_dates_and_numbers():
    fix = INGEST.fix_reversed_arabic_digits
    # visual-order years / law numbers / dates from the 2026 gazette laws
    assert fix("قانون رقم ٨٤١ لسنة ٦٢٠٢") == "قانون رقم ١٤٨ لسنة ٢٠٢٦"
    assert fix("فى ٨٢ یولیة سنة ٦٢٠٢") == "فى ٢٨ یولیة سنة ٢٠٢٦"
    assert fix("القانون رقم ٦٠٢ لسنة ٠٢٠٢ والقانون ٧٤١ لسنة ٤٨٩١") == "القانون رقم ٢٠٦ لسنة ٢٠٢٠ والقانون ١٤٧ لسنة ١٩٨٤"
    assert fix("لسنة ٥٢٠٢") == "لسنة ٢٠٢٥" and fix("لسنة 5202") == "لسنة ٢٠٢٥" and fix("لسنة 4202") == "لسنة ٢٠٢٤"
    assert fix("العام المالى ٦١٠٢/٧١٠٢") == "العام المالى ٢٠١٦/٢٠١٧"  # each side of a '/' is reversed on its own
    # (other runs are reversed once the text shows reversed years, i.e. a visual-order font)
    assert fix("لسنة ٦٢٠٢ نسبة )٥,٢١٪(") == "لسنة ٢٠٢٦ نسبة )١٢,٥٪("  # decimals reverse as one token
    assert fix("لسنة ٦٢٠٢ العدد ٠٣ مكرر") == "لسنة ٢٠٢٦ العدد ٣٠ مكرر"
    # Persian digits become Arabic-Indic; single digits and legitimate forward numbers are untouched
    assert fix("المادة ۸ لسنة ۰۲۰۲") == "المادة ٨ لسنة ٢٠٢٠"
    assert fix("لسنة ٢٠٢٦م و ٢٠٢٥ و ١٩٩١ و ٢٠٠٢") == "لسنة ٢٠٢٦م و ٢٠٢٥ و ١٩٩١ و ٢٠٠٢"
    assert fix("مادة )٥( و ١- المصلحة") == "مادة )٥( و ١- المصلحة"
    assert fix("") == "" and fix("بدون أرقام") == "بدون أرقام"
    # a document that has no reversed year is not in reversed mode: other numbers stay as they are
    assert fix("القانون رقم ١٤٨ لسنة ٢٠٢٦ وفى ٣٠ يوما") == "القانون رقم ١٤٨ لسنة ٢٠٢٦ وفى ٣٠ يوما"


def test_fix_reversed_arabic_digits_reference_repairs_scrambled_runs():
    fix = INGEST.fix_reversed_arabic_digits
    stats: dict = {}
    # '٠٢٢٦' is a scrambled 2026 (neither forward nor reversed); the reference (reading-order digits) settles it
    ref = "حتى ٣١ ديسمبر سنة ٢٠٢٦ و ١٧٣ لسنة ٢٠٢٠"
    assert fix("حتى ١٣ ديسمبر سنة ٠٢٢٦ و ٧١٣ لسنة ٠٢٠٢", reference_text=ref, stats=stats) == "حتى ٣١ ديسمبر سنة ٢٠٢٦ و ١٧٣ لسنة ٢٠٢٠"
    assert stats["scrambled_fixed"] >= 1
    # without a reference an ambiguous scrambled year is only repaired when exactly one year fits its digits
    assert fix("سنة ٠٢٢٦ و٦٢٠٢") == "سنة ٢٠٢٦ و٢٠٢٦"
    assert fix("سنة ٢٣٢٠ و٦٢٠٢").startswith("سنة ") and "٦٢٠٢" not in fix("سنة ٢٣٢٠ و٦٢٠٢")
    # forward numbers present in the reference are kept even in a document with reversed years
    assert fix("لسنة ٦٢٠٢ و٢٠٢٠", reference_text="لسنة ٢٠٢٦ و٢٠٢٠") == "لسنة ٢٠٢٦ و٢٠٢٠"


def test_clean_arabic_pdf_text_text_layer_artifacts():
    clean = INGEST.clean_arabic_pdf_text
    raw = ("الجریدة الرسمیة – العدد ٠٣ مكرر )أ( فى ٨٢ یولیة سنة ٦٢٠٢\n٣\n"
           "قانون رقم ٨٤١ لسنة ٦٢٠٢\n) المادة الأولى (\nيجدد  العمل  وفق ً ا لأحكام   القانون\u200f رقـم ٧٩\n"
           "مادة )٥٤ مكررا(\nالجریدة الرسمیة – العدد ٠٣ مكرر )أ( فى ٨٢ یولیة سنة ٦٢٠٢\n٤\n(أ) الحصول على أمر (ب) صدور حكم\n\n\n\nنهاية")
    out = clean(raw)
    assert "٢٠٢٦" in out and "٦٢٠٢" not in out and "٨٤١" not in out
    assert out.count("الجريدة الرسمية") == 1                       # running header kept once, Farsi yeh normalised
    assert "فى ٢٨" in out and "العدد ٣٠ مكرر (أ)" in out
    assert "(المادة الأولى)" in out and "مادة (٤٥ مكررا)" in out    # mirrored parentheses repaired
    assert "(أ) الحصول على أمر (ب) صدور حكم" in out                 # correct parentheses not swapped
    assert "وفقًا" in out and "\u200f" not in out and "  " not in out
    assert not any(line.strip() in ("٣", "٤") for line in out.splitlines())  # bare page numbers dropped
    assert "\n\n\n" not in out and clean("لـسنة الـضريبة") == "لسنة الضريبة"  # tatweel noise


def test_clean_arabic_pdf_text_ocr_artifacts():
    clean = INGEST.clean_arabic_pdf_text
    raw = ("‎Sheba‏ تنفيذية | رقم ‎(١٧)‏ لسنة ٢٠٢٥\n2 2 2 2 2 2 2 2 < 2\n~ ~ |\n"
           "المأموريه ........................ اسم الممول: ‏\nبشأن VAT ~ بعض القواعد¢ والضوابط\n\n\n\nآخر سطر")
    out = clean(raw, is_ocr=True)
    assert "Sheba" not in out and "|" not in out and "~" not in out and "¢" not in out
    assert "\u200e" not in out and "\u200f" not in out
    assert "2 2 2" not in out and "رقم (١٧) لسنة ٢٠٢٥" in out and "VAT" in out   # real content and whitelisted Latin kept
    assert "........" not in out and "المأموريه" in out and "\n\n\n" not in out
    # OCR digits are not "reversed": the visual-order repair must not run on OCR text
    assert clean("لسنة ٥٢٠٢", is_ocr=True) == "لسنة ٥٢٠٢"


@pytest.mark.skipif(not HAVE_ETA_PDFS, reason="official PDFs / pdftotext not available (python data/ingest_eta.py download)")
def test_text_layer_pdfs_are_cleaned_and_match_reading_order_digits():
    """Real PDFs: every multi-digit number of the cleaned pypdf text appears in poppler's reading-order text."""
    from collections import Counter

    from app import ocr as ocr_mod
    for name in ("law.no_.152.of_.2026.pdf", "law.no_.151.of_.2026.pdf", "law_no.5.of_.2025.pdf"):
        path = OFFICIAL_DIR / name
        raw, _ = ocr_mod.pdf_text_layer(path.read_bytes())
        ref = INGEST.pdftotext_reference(path)
        assert INGEST.reversed_year_tokens(raw), name  # the artifact really is there before cleaning
        cleaned = INGEST.clean_arabic_pdf_text(raw, reference_text=ref)
        assert not INGEST.reversed_year_tokens(cleaned), name
        assert not (Counter(INGEST.numeric_tokens(cleaned)) - Counter(INGEST.numeric_tokens(ref))), name
        # the pure heuristic (no poppler reference) also clears every reversed year
        assert not INGEST.reversed_year_tokens(INGEST.clean_arabic_pdf_text(raw)), name
    t152 = INGEST.clean_arabic_pdf_text(ocr_mod.pdf_text_layer((OFFICIAL_DIR / "law.no_.152.of_.2026.pdf").read_bytes())[0],
                                        reference_text=INGEST.pdftotext_reference(OFFICIAL_DIR / "law.no_.152.of_.2026.pdf"))
    assert "حتى ٣١ ديسمبر ٢٠٢٦" in t152 and "حتى ٣١ ديسمبر سنة ٢٠٢٦" in t152 and "قانون رقم ١٥٢ لسنة ٢٠٢٦" in t152


# every date below was read from the PDF (text layer, or the page image for the scanned ones); see
# date_source_note in data/official/manifest.json for the clause behind each
VERIFIED_DATES = {
    "eta-law-no-148-of-2026": ("2026-07-29", None), "eta-law-no-149-of-2026": ("2026-07-29", None),
    "eta-law-no-150-of-2026": ("2026-07-29", None), "eta-law-no-151-of-2026": ("2026-07-29", None),
    "eta-law-no-152-of-2026": ("2026-07-29", "2026-12-31"), "eta-law-no-153-of-2026": ("2026-07-29", None),
    "eta-law-no-5-of-2025": ("2025-02-13", None), "eta-law-no-6-of-2025": ("2025-03-01", None),
    "eta-law-no-7-of-2025": ("2025-02-13", None), "eta-qarar-no-167-of-2025": ("2025-05-13", None),
    "eta-decision-no-90-of-2025": ("2025-03", None),
    "eta-instructions-no-17-of-2025": ("2025-02-13", None), "eta-instructions-no-25-of-2025": ("2025-02-13", None),
    "eta-nmwdhj-1-tysyrat-tlb-tswyt-nza-0": ("2025-03", None),
    "eta-nmwdhj-2-tysyrat-tlb-mhasbt-n-tsrf-qary-arbah-rasmalyt-0": ("2025-03", None),
    "eta-the-tax-incentives-and-facilitation-guide-v1": ("2025-02", None),
}


def _manifest_docs():
    return [d for d in json.loads((OFFICIAL_DIR / "manifest.json").read_text(encoding="utf-8"))["documents"]
            if d["doc_type"] != "corrigendum" and not d.get("catalog_url")]


def test_manifest_has_verified_dates_for_all_16_documents():
    import re
    from datetime import date

    docs = _manifest_docs()
    assert len(docs) == 16 and {d["id"] for d in docs} == set(VERIFIED_DATES)
    for d in docs:
        eff, exp = VERIFIED_DATES[d["id"]]
        assert d["effective_date"] == eff and d.get("expiry_date") == exp, d["id"]
        if d["date_precision"] == "day":
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", eff) and date.fromisoformat(eff), d["id"]
        else:  # the PDF itself prints only a month: no day is invented
            assert d["date_precision"] == "month" and re.fullmatch(r"\d{4}-\d{2}", eff), d["id"]
        if exp:
            assert date.fromisoformat(exp) >= date.fromisoformat(eff[:7] + "-01")
        assert d["date_kind"] in ("own", "inherited"), d["id"]
        assert len(d["date_source_note"]) > 80 and len(d["date_source_note_ar"]) > 80, d["id"]
    kinds = {d["id"]: d["date_kind"] for d in docs}
    assert sorted(i for i, k in kinds.items() if k == "inherited") == sorted(
        ["eta-instructions-no-17-of-2025", "eta-instructions-no-25-of-2025", "eta-nmwdhj-1-tysyrat-tlb-tswyt-nza-0",
         "eta-nmwdhj-2-tysyrat-tlb-mhasbt-n-tsrf-qary-arbah-rasmalyt-0"])
    assert sum(d["date_precision"] == "day" for d in docs) == 12  # 12 full ISO dates, 4 month-precision (printed month only)


def test_income_tax_provisions_use_the_requested_version_and_form():
    store = Store(":memory:")
    load_corpus(store, ROOT / "data" / "official_corpus.json")
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    for query, lang, source_id, page in (
        ("ماذا تنص المادة ١٧ من قانون الضريبة على الدخل ٩١ لسنة ٢٠٠٥؟", "ar",
         "real-estate-eta-income-hub-331b14c49", 14),
        ("What does Article 13(1) of Income Tax Law 91/2005 provide?", "en",
         "eta-law-no-7-of-2024", 2),
        ("What does Article 42 of Income Tax Law 91/2005 say after Law 151/2026?", "en",
         "eta-gazette-correction-149-150-151-of-2026", 2),
        ("ما نص المادة ٤٢ من قانون ٩١ لسنة ٢٠٠٥ بتعديل القانون ١٥٨ لسنة ٢٠١٨؟", "ar",
         "eta-law-no-158-of-2018", 1),
        ("فين نموذج المحاسبة للمشروعات الصغيرة وفق قانون الضريبة على الدخل رقم ٩١ لسنة ٢٠٠٥؟", "ar",
         "eta-law152-2020-form-income-assessment", None),
    ):
        answer = assistant.answer(query, lang=lang)
        citation = answer["citations"][0]
        package = store.get_package(source_id)
        expected_url = package.source_url + (f"#page={page}" if page else "")
        assert citation["id"] == source_id and citation["source_url"] == expected_url
        assert answer["evidence"]
    unsupported = assistant.answer("Article 13(2) of Income Tax Law 91/2005", lang="en")
    assert not unsupported["citations"]
    form = store.get_package("eta-law152-2020-form-income-assessment")
    assert "law_no.91-2005.pdf#page=14" in form.summary_en
    assert "law_no.991-2005.pdf" in form.summary_ar


def test_treasury_citations_follow_the_disposal_date():
    from datetime import date

    store = Store(":memory:")
    load_corpus(store, ROOT / "data" / "official_corpus.json")
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    today = date(2026, 12, 14)
    for query, lang, source, page in (
        ("ما ضريبة الأرباح الرأسمالية لغير المقيم على أذون الخزانة في ٢٠٢٢؟", "ar",
         "eta-decree-no-428-of-2021", 29),
        ("Which provision covers nonresident capital gains on Treasury bills in 2025?", "en",
         "eta-law-no-30-of-2023", 7),
        ("هل تخضع الأرباح الرأسمالية لغير المقيم على أذون الخزانة في ٣٠ يوليو ٢٠٢٦؟", "ar",
         "eta-law-no-151-of-2026", 3),
        ("What waiver covers unpaid capital gains on listed shares in 2025?", "en",
         "eta-law-no-151-of-2026", 9),
    ):
        answer = assistant.answer(query, lang=lang, today=today)
        assert answer["citations"][0]["id"] == source
        assert answer["citations"][0]["source_url"] == f"{store.get_package(source).source_url}#page={page}"
    answer = assistant.answer("What stamp duty applied to same-day listed securities trades in 2026?",
                              lang="en", today=today)
    assert answer["intent"] == "needs_clarification" and not answer["citations"]


def test_official_corpus_is_clean_and_carries_the_manifest_dates():
    corpus = json.loads((ROOT / "data" / "official_corpus.json").read_text(encoding="utf-8"))
    docs = {d["id"]: d for d in corpus["documents"]
            if d.get("file", "").endswith(".pdf") and d.get("doc_type") != "corrigendum" and not d.get("catalog_url")}
    assert set(docs) == set(VERIFIED_DATES)
    manifest = {d["id"]: d for d in _manifest_docs()}
    for did, d in docs.items():
        assert d["effective_date"] == manifest[did]["effective_date"] != "", did
        assert d.get("expiry_date") == manifest[did].get("expiry_date"), did
        assert not INGEST.reversed_year_tokens(d["text"]), did
        assert not any(bad in d["text"] for bad in ("٦٢٠٢", "٥٢٠٢", "٤٢٠٢", "6202", "5202", "4202")), did
        assert "\u200f" not in d["text"] and "\u200e" not in d["text"] and "\u0640" not in d["text"], did
        assert "cleanup" in d, did
    # reading-order text of the 2026 gazette laws
    assert "قانون رقم ١٤٨ لسنة ٢٠٢٦" in docs["eta-law-no-148-of-2026"]["text"]
    assert "حتى ٣١ ديسمبر ٢٠٢٦" in docs["eta-law-no-152-of-2026"]["text"]
    assert "١٦ يونيو ٢٠٢٣" in docs["eta-law-no-151-of-2026"]["text"]
    assert "(١٢,٥٪)" in docs["eta-law-no-7-of-2025"]["text"]


def test_official_packages_and_citations_show_verified_dates_not_placeholder():
    corpus_path = ROOT / "data" / "official_corpus.json"
    store = Store(":memory:")
    store.seed_from_json(SEED)
    n_pdf = sum(d.get("file", "").endswith(".pdf") for d in json.loads(corpus_path.read_text(encoding="utf-8"))["documents"])
    assert n_pdf == len(VERIFIED_DATES) + 52 and load_corpus(store, corpus_path) >= n_pdf
    for did, (eff, exp) in VERIFIED_DATES.items():
        pkg = store.get_package(did)
        assert pkg.source == "official" and pkg.effective_date == eff and pkg.expiry_date == exp, did
        assert "مصدر التحقق من تاريخ السريان" in pkg.summary_ar and "Effective-date source" in pkg.summary_en, did
        assert not pkg.details_en, did
    assert "inherited" in store.get_package("eta-instructions-no-17-of-2025").summary_en
    assert "month" in store.get_package("eta-decision-no-90-of-2025").summary_en
    a = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    for q in ("tax dispute settlement deadline", "property transfer tax rate", "simplified tax regime for small businesses"):
        resp = a.answer(q, today=date(2026, 12, 31))
        citation = resp["citations"][0]
        assert (citation["effective_date"], citation["expiry_date"]) == VERIFIED_DATES[citation["id"]]
    assert not a.answer("tax dispute settlement deadline", today=date(2027, 1, 1))["citations"]
    assert not a.answer("property transfer tax rate", today=date(2026, 7, 28))["citations"]


def test_stamp_tax_overview_requires_official_evidence():
    store = Store(":memory:")
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    today = date(2026, 12, 14)
    question_ar = "قولي تفاصيل قانون ضريبة الدمغة"
    missing = assistant.answer(question_ar, today=today)
    assert missing["intent"] == "unsupported_tax" and not missing["citations"]

    load_corpus(store, ROOT / "data" / "official_corpus.json")
    for question, expected in (
        (question_ar, "ضريبة دمغة نوعية وضريبة دمغة نسبية"),
        ("What is stamp duty?", "fixed and proportional stamp tax"),
    ):
        answer = assistant.answer(question, today=today)
        assert answer["answered_by"] == "verified-source" and expected in answer["answer"]
        assert [citation["id"] for citation in answer["citations"]] == ["eta-law-no-111-of-1980"]
        assert answer["citations"][0]["source_url"].endswith("#page=2")

    specific = assistant.answer("ضريبة الدمغة على بيع الأوراق المالية المقيدة بالبورصة", today=today)
    assert [citation["id"] for citation in specific["citations"]] == ["eta-law-no-153-of-2026"]
    assert not assistant.answer("كام ضريبة الدمغة على عقد الإيجار؟", today=today)["citations"]


def test_gazette_correction_replaces_stale_passages_and_supports_bilingual_answers():
    from datetime import date

    corpus_path = ROOT / "data" / "official_corpus.json"
    store = Store(":memory:")
    load_corpus(store, corpus_path)
    correction_id = "eta-gazette-correction-149-150-151-of-2026"
    correction = store.get_package(correction_id)
    assert correction.source_pages == 2 and correction.document_type == "notice"
    assert not correction.effective_date
    checks = {
        149: (
            ("الأجهزة الطبية، الواردة", "المصلحة مد هذه المدة", "وسداد الضريبة المستحقة", "حكم الأجهزة الطبية"),
            ("المصلحة ومد هذه المدة", "وسداد الضريبة المستحق وفق"),
        ),
        150: (("إجراءات حوكمتها",), ("إجراءات ح كومتها", "إجراءات حكومتها")),
        151: (
            ("مادة (٤٢)", "وبغير أى تخفيض", "العقارات المبنية", "المتعلقة بتنفيذ الأعمال الأساسية",
             "٢- ألا تقل نسبة مساهمة الشركة", "يناير عام ٢٠٢٣", "٣٩ مكررًا", "والمادة السابعة"),
            ("مادة (٤٣)", "ويغير أى تخفيض", "العقارات العينية", "يناير عام ٢٠٢٢", "وبالمادة السابعة",
             "كما تلغى المواد (٢٩ مكررًا"),
        ),
    }
    for number, (corrected, stale) in checks.items():
        pkg = store.get_package(f"eta-law-no-{number}-of-2026")
        assert pkg.effective_date == "2026-07-29"
        assert correction.source_url in pkg.summary_en
        passages = " ".join(row.text for row in store.list_chunks() if row.package_id == pkg.id)
        assert all(term in passages for term in corrected)
        assert not any(term in passages for term in stale)
    assert "206 لسنة 2020" in store.get_package("eta-law-no-150-of-2026").title_ar
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    for question, lang, text, page in (
        ("ماذا صحح استدراك القانون 149 لسنة 2026", "ar", "الأغراض الطبية", 1),
        ("What did the Gazette correct in Law 149 of 2026", "en", "medical purposes", 1),
        ("ماذا صحح استدراك القانون 150 لسنة 2026", "ar", "إجراءات حوكمتها", 1),
        ("What did the Gazette correct in Law 150 of 2026", "en", "governance procedures", 1),
        ("ماذا صحح استدراك القانون 151 لسنة 2026", "ar", "يناير 2023", 2),
        ("When do the tax periods under Article 4 of Law 151 of 2026 start", "en", "January 2023", 2),
    ):
        answer = assistant.answer(question, lang=lang, today=date(2026, 12, 14))
        assert answer["answered_by"] == "verified-source" and text in answer["answer"]
        assert answer["citations"][0]["source_url"] == f"{correction.source_url}#page={page}"
    transfer = assistant.answer("what is the property transfer tax rate", lang="en", today=date(2026, 12, 14))
    assert "Article 42" in transfer["answer"] and "Article 43" not in transfer["answer"]
    assert [citation["id"] for citation in transfer["citations"]] == ["eta-law-no-151-of-2026", correction_id]


def test_dispute_settlement_selects_the_official_form_and_deadline_in_both_languages():
    from datetime import date

    store = Store(":memory:")
    load_corpus(store, ROOT / "data" / "official_corpus.json")
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    today = date(2026, 12, 14)
    renewal_id = "eta-law-no-152-of-2026"
    decree_id = "eta-decree-no-450-of-2026"
    decree = store.get_package(decree_id)
    renewal = store.get_package(renewal_id)
    law = store.get_package("eta-law-no-79-of-2016")
    assert renewal.source_url in law.summary_en and law.source_url in renewal.summary_en
    assert renewal.source_url in decree.summary_ar and decree.source_url in renewal.summary_ar
    for question, lang, kind, page, deadline in (
        ("محتاج نموذج طلب إنهاء منازعة ضريبية", "ar", "tax", 4, "31 ديسمبر 2026"),
        ("Where can I download the tax dispute settlement application?", "en", "tax", 4, "31 December 2026"),
        ("فين نموذج طلب إنهاء المنازعة الجمركية؟", "ar", "customs", 3, "31 ديسمبر 2026"),
        ("Where can I get the form to settle a customs dispute?", "en", "customs", 3, "31 December 2026"),
    ):
        answer = assistant.answer(question, lang=lang, today=today)
        form_id = f"eta-decree-450-2026-{kind}-dispute-form"
        assert answer["answered_by"] == "verified-source" and deadline in answer["answer"]
        assert [entry["id"] for entry in answer["citations"]] == [form_id, decree_id, renewal_id]
        assert answer["citations"][0]["source_url"] == f"{decree.source_url}#page={page}"
        assert answer["citations"][0]["source_url"] in renewal.summary_en
        assert not assistant.answer(question, lang=lang, today=date(2027, 1, 1))["citations"]
    for question, lang, expected in (
        ("آخر موعد لتقديم طلب إنهاء المنازعات الضريبية؟", "ar", "31 ديسمبر 2026"),
        ("What is the deadline for new applications under Law 152 of 2026?", "en", "31 December 2026"),
    ):
        answer = assistant.answer(question, lang=lang, today=today, allow_context=False)
        assert expected in answer["answer"] and answer["citations"][0]["id"] == renewal_id
    clarify = assistant.answer("Where is the dispute settlement form?", lang="en", today=today)
    assert clarify["intent"] == "needs_clarification" and not clarify["citations"]
    choice = assistant.answer("Customs", today=today, lang="en", history=[{"role": "assistant", "content": clarify["answer"]}])
    assert choice["citations"][0]["source_url"] == f"{decree.source_url}#page=3"


def test_vat_and_unified_procedures_corpus_preserves_full_pdf_and_provision_links():
    corpus = json.loads((ROOT / "data" / "official_corpus.json").read_text(encoding="utf-8"))
    docs = {doc["id"]: doc for doc in corpus["documents"]}
    expected = {
        "eta-law-no-67-of-2016": (50, "eta-decree-no-66-of-2017"),
        "eta-decree-no-66-of-2017": (120, "eta-decree-no-417-of-2025"),
        "eta-law-no-157-of-2025": (5, "eta-decree-no-418-of-2025"),
        "eta-decree-no-417-of-2025": (3, "eta-decree-no-66-of-2017"),
        "eta-decree-no-418-of-2025": (2, "eta-law-no-157-of-2025"),
        "eta-law-no-206-of-2020": (43, "eta-decree-no-286-of-2021"),
        "eta-decree-no-286-of-2021": (132, "eta-law-no-206-of-2020"),
        "eta-law-no-211-of-2020": (3, "eta-law-no-206-of-2020"),
    }
    for identifier, (pages, target) in expected.items():
        doc = docs[identifier]
        assert doc["pages"] == pages and doc["extraction_method"] == "ocr"
        assert doc["text"].count("\nصفحة ملف المصدر ") == pages
        assert target in {link["id"] for link in doc["related_sources"]}
        pkg = document_to_package(doc)
        assert pkg.source_pages == pages and pkg.source_url == doc["url"]
        assert all(f"صفحة ملف المصدر {page} —" in pkg.details_ar for page in range(1, pages + 1))
        marker = "Editorial reference to the Arabic source"
        assert marker in pkg.details_en and marker not in pkg.details_ar
        assert docs[target]["url"] in pkg.summary_en

    vat_id, regulations_id = "eta-law-no-67-of-2016", "eta-decree-no-66-of-2017"
    stamp_id, advertising_id = "eta-law-no-111-of-1980", "eta-law-no-3-of-2022"
    for identifier, pages in {
        "eta-law-no-177-of-2023": 4,
        "eta-decree-no-24-of-2023": 20,
        advertising_id: 11,
        "eta-law-no-13-of-2020": 3,
        "eta-decree-no-329-of-2017": 2,
        "eta-law-no-208-of-2017": 2,
    }.items():
        doc = docs[identifier]
        assert doc["pages"] == pages
        assert doc["text"].count("من ملف PDF\n\n") == pages
        assert {vat_id, regulations_id} <= {link["id"] for link in doc["related_sources"]}
        for base_id in (vat_id, regulations_id):
            assert identifier in {link["id"] for link in docs[base_id]["related_sources"]}
    assert stamp_id in {link["id"] for link in docs[advertising_id]["related_sources"]}
    advertising_url = docs[advertising_id]["url"] + "#page=11"
    assert advertising_url in document_to_package(docs[stamp_id]).summary_en
