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
    all_docs = corpus["documents"]
    docs = [d for d in all_docs if d.get("file", "").endswith(".pdf")]  # the ETA PDFs (HTML / ITIDA entries: test_ingest_html.py)
    assert len(docs) >= 10
    assert all(d["url"].startswith(("https://eta.gov.eg/", "https://www.eta.gov.eg/")) for d in docs)
    assert all(d["extraction_method"] in ("text-layer", "ocr", "ocr-best-of-psm") and d["text"] for d in docs)
    store = Store(":memory:")
    store.seed_from_json(SEED)
    n = load_corpus(store, ROOT / "data" / "official_corpus.json")
    assert n == len(all_docs)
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
    return json.loads((OFFICIAL_DIR / "manifest.json").read_text(encoding="utf-8"))["documents"]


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


def test_official_corpus_is_clean_and_carries_the_manifest_dates():
    corpus = json.loads((ROOT / "data" / "official_corpus.json").read_text(encoding="utf-8"))
    docs = {d["id"]: d for d in corpus["documents"] if d.get("file", "").endswith(".pdf")}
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
    assert n_pdf == 16 and load_corpus(store, corpus_path) >= 16
    for did, (eff, exp) in VERIFIED_DATES.items():
        pkg = store.get_package(did)
        assert pkg.source == "official" and pkg.effective_date == eff and pkg.expiry_date == exp, did
        assert pkg.details_ar.startswith("مصدر التحقق من تاريخ السريان") and pkg.details_en.startswith("Effective-date source"), did
    assert "inherited" in store.get_package("eta-instructions-no-17-of-2025").summary_en
    assert "month" in store.get_package("eta-decision-no-90-of-2025").summary_en
    a = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    cited = []
    for q, lang in (("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016 تجديد العمل", "ar"),
                    ("تسوية أوضاع الممولين والمكلفين القانون رقم 5 لسنة 2025", "ar"),
                    ("small businesses incentives law 6 of 2025 annual turnover 20 million", "en"),
                    ("stamp duty on securities sales law 153 of 2026", "en")):
        resp = a.answer(q, lang=lang)
        official = [c for c in resp["citations"] if c["id"] in VERIFIED_DATES]
        assert official, q
        for c in official:
            assert c["effective_date"] == VERIFIED_DATES[c["id"]][0] and c["effective_date"] != "راجع النص الرسمي", (q, c["id"])
        cited += [c["id"] for c in official]
    assert "eta-law-no-152-of-2026" in cited
    c152 = [c for c in a.answer("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016 تجديد العمل", lang="ar")["citations"]
            if c["id"] == "eta-law-no-152-of-2026"][0]
    assert c152["expiry_date"] == "2026-12-31"
