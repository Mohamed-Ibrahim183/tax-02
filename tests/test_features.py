"""Tests for the v1.1 gap-closing features: hybrid vector retrieval, OCR, Whisper ASR,
official ETA corpus ingestion. Offline by default; real OCR / Whisper run when available."""
import io
import json
import shutil
from pathlib import Path

import pytest

from app import asr, ocr
from app.embeddings import HashingEmbedder, cosine, get_provider
from app.official import document_to_package, load_corpus, split_passages
from app.rag import Assistant, tokenize
from app.store import Store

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


def test_health_exposes_vector_retrieval(client):
    j = client.get("/api/health").json()
    assert j["embedding_provider"] == "hashing" and "dense-vector" in j["retrieval_backend"]
    r = j["retrieval"]
    assert r["indexed_vectors"] > 0 and r["embedded_chunks"] == r["total_chunks"] > 0
    assert "asr" in j and "ocr" in j and "official_documents" in j


def test_chat_response_carries_dense_and_bm25_scores(client):
    d = client.post("/api/chat", json={"message": "How can I get late payment penalties waived?"}).json()
    assert d["retrieval"]["embedding_provider"] == "hashing"
    top = d["matched"][0]
    assert top["dense"] > 0.2 and top["bm25"] > 0 and top["score"] >= top["bm25"]


def test_search_endpoint_ranks_by_hybrid_score(client):
    j = client.get("/api/search", params={"q": "غرامات التأخير 29001011234567"}).json()
    assert "29001011234567" not in j["query"]
    assert j["hits"][0]["id"] == "late-fee-penalty-cap-waiver"
    assert all(h["dense"] >= 0 for h in j["hits"])
    scores = [h["score"] for h in j["hits"]]
    assert scores == sorted(scores, reverse=True)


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
    docs = corpus["documents"]
    assert len(docs) >= 10
    assert all(d["url"].startswith(("https://eta.gov.eg/", "https://www.eta.gov.eg/")) for d in docs)
    assert all(d["extraction_method"] in ("text-layer", "ocr") and d["text"] for d in docs)
    store = Store(":memory:")
    store.seed_from_json(SEED)
    n = load_corpus(store, ROOT / "data" / "official_corpus.json")
    assert n == len(docs)
    a = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    resp = a.answer("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016", lang="ar")
    ids = [m["id"] for m in resp["matched"]]
    assert any(i.startswith("eta-") for i in ids), ids
    off = [c for c in resp["citations"] if c["id"].startswith("eta-")][0]
    assert off["source_url"].endswith(".pdf")
    assert len(resp["follow_ups"]) == 3 and resp["disclaimer"]
    for off_topic in ("best pizza restaurant", "passport renewal appointment", "weather in cairo tomorrow", "تجديد جواز السفر"):
        assert a.retrieve(off_topic)[0] == [], off_topic
    pkg = document_to_package(docs[0])
    assert pkg.source == "official" and pkg.effective_date == ""
