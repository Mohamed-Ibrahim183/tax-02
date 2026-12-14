"""Official HTML sources: ETA portal news pages and the ITIDA TAX-02 track page (brief + Q&A), plus the re-OCR'd guide.

Everything runs offline from the snapshots committed under data/official/html/ and data/official/itida/."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from app.embeddings import HashingEmbedder
from app.official import document_to_package, index_public_corpus, load_corpus
from app.rag import Assistant, tokenize
from app.store import Store

ROOT = Path(__file__).resolve().parent.parent
OFFICIAL = ROOT / "data" / "official"
CORPUS = ROOT / "data" / "official_corpus.json"
SEED = ROOT / "data" / "tax_packages.json"
_spec = importlib.util.spec_from_file_location("ingest_eta_html", ROOT / "data" / "ingest_eta.py")
INGEST = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(INGEST)

NEWS_IDS = ["eta-news-mof-decree-420-of-2025", "eta-news-temporary-tax-cards-8-months",
            "eta-news-egyptian-lebanese-businessmen-association", "eta-news-austrian-chamber-of-commerce",
            "eta-news-amcham-tax-and-customs-committee"]


def _manifest():
    return json.loads((OFFICIAL / "manifest.json").read_text(encoding="utf-8"))


def _corpus():
    return {d["id"]: d for d in json.loads(CORPUS.read_text(encoding="utf-8"))["documents"]}


def test_public_corpus_publishes_with_source_vectors_and_citations(tmp_path):
    path = tmp_path / "public.json"
    sources = [
        {"id": "public-hub", "url": "https://example.test/eta-hub", "publisher": "eta_public_resource",
         "extraction_method": "original-html", "title_ar": "مبادرة التسهيلات الضريبية",
         "text": "مبادرة التسهيلات الضريبية تشمل أدلة ونماذج رسمية باللغة العربية."},
        {"id": "public-guide", "url": "https://example.test/eta-guide.pdf", "title_ar": "",
         "title_en": "Payroll guide", "text": "This official guide contains payroll registration documentation."},
    ]
    path.write_text(json.dumps({"documents": sources}, ensure_ascii=False), encoding="utf-8")
    store = Store()
    embedder = HashingEmbedder(tokenizer=tokenize)
    written = index_public_corpus(store, path, embedder)
    assert set(written) == {doc["id"] for doc in sources}
    assert store.version == 1
    assert {c.lang for c in store.list_chunks()} == {"en", "ar"}
    assert all(c.embedding_model == embedder.name and c.embedding for c in store.list_chunks())
    assert {c.source_url for c in store.list_citations()} == {doc["url"] for doc in sources}
    assert "PDF" not in store.get_package("public-hub").summary_en


def test_public_corpus_does_not_publish_incomplete_embeddings(tmp_path, monkeypatch):
    path = tmp_path / "public.json"
    path.write_text(json.dumps({"documents": [{"id": "public-guide", "url": "https://example.test/guide.pdf",
        "title_ar": "", "title_en": "Payroll guide", "text": "This official guide contains payroll documentation."}]}),
        encoding="utf-8")
    store = Store()
    embedder = HashingEmbedder(tokenizer=tokenize)
    monkeypatch.setattr(embedder, "embed", lambda texts: [])
    with pytest.raises(ValueError, match="Invalid embeddings"):
        index_public_corpus(store, path, embedder)
    assert store.list_packages() == store.list_chunks() == [] and store.version == 0


def test_parse_eta_news_reads_title_date_and_body_from_the_saved_snapshot():
    page = (OFFICIAL / "html" / "qrar-wzyr-almalyt-rqm-420-lsnt-2025.html").read_text(encoding="utf-8")
    art = INGEST.parse_eta_news(page)
    assert art["title_ar"] == "قرار وزير المالية رقم 420 لسنة 2025"
    assert art["published_date"] == "2025-11-12" and art["published_date_printed"] == "12-11-2025"
    assert art["page_category_ar"] == "توعية ضريبية"
    t = art["text"]
    assert "النموذج (1/10) طلبات" in t and "النموذج (1/11) طلبات" in t
    assert "سجل الأصول الثابتة" in t and "دفتر يومية المبيعات" in t
    assert "<" not in t and "مصلحة الضرائب المصرية" in t
    assert "(٢٠) إقرارات" in t  # Persian digits on the page are normalised to Arabic-Indic
    assert "الصفحة الرئيسية" not in t  # no site navigation leaks into the body


def test_parse_eta_news_rejects_pages_that_are_not_articles():
    with pytest.raises(ValueError):
        INGEST.parse_eta_news("<html><body><h1>Access denied</h1></body></html>")


def test_html_to_text_keeps_paragraphs_lists_and_optionally_link_urls():
    frag = '<p>أولا&nbsp;نص</p><ol><li>بند <a href="https://x.example/a.pdf">الرابط</a></li><li>ثان</li></ol>'
    assert INGEST.html_to_text(frag) == "أولا نص\n\n- بند الرابط\n\n- ثان"
    assert "الرابط (https://x.example/a.pdf)" in INGEST.html_to_text(frag, keep_link_urls=True)


def test_itida_entries_cover_the_brief_and_every_published_qa():
    track = json.loads((OFFICIAL / "itida" / "tax02_track_guide.json").read_text(encoding="utf-8"))
    entries = INGEST.itida_entries(track)
    assert len(entries) == 1 + len(track["qa"]) == 12
    assert len({e["id"] for e in entries}) == 12
    brief = entries[0]
    assert brief["id"] == "itida-tax-02-challenge-brief" and brief["category"] == "itida_track"
    for heading in ("خلفية على الموضوع", "التحدي", "البيانات التي يمكن استخدامها", "المخرج المتوقع"):
        assert heading in brief["text"], heading
    assert set(brief["fields_empty"]) == {k for k in ("goalAr", "agenciesAr") if not track.get(k)}
    qa = {e["qa_code"]: e for e in entries[1:]}
    assert set(qa) == {q["code"] for q in track["qa"]}
    q1 = qa["INQ-TAX-02-B2-01"]
    assert q1["text"].startswith("السؤال: ") and "\n\nالإجابة: " in q1["text"]
    assert q1["published_date"] == "2026-12-10" and q1["effective_date"] is None
    assert "(https://portal.eta.gov.eg/ar/news/qrar-wzyr-almalyt-rqm-420-lsnt-2025)" in qa["INQ-PG-PRG4-012"]["text"]


def test_fetch_html_reports_unfetchable_pages_and_writes_nothing(tmp_path, monkeypatch):
    man = {"documents": [], "html_sources": [{"id": "x", "url": "https://portal.eta.gov.eg/ar/news/x", "file": "html/x.html"}]}
    (tmp_path / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    monkeypatch.setattr(INGEST, "OFFICIAL_DIR", tmp_path)
    monkeypatch.setattr(INGEST, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setattr(INGEST, "PORTAL_SNAPSHOT", tmp_path / "html" / "portal.html")
    monkeypatch.setattr(INGEST, "ITIDA_SNAPSHOT", tmp_path / "itida" / "t.json")

    def boom(url, timeout=60):
        raise OSError("HTTP Error 403: Forbidden")
    monkeypatch.setattr(INGEST, "_get", boom)
    assert INGEST.cmd_fetch_html(None) == 1
    assert not (tmp_path / "html").exists() and not (tmp_path / "itida").exists()


def test_eta_portal_snapshot_still_lists_exactly_the_16_manifest_pdfs():
    found = INGEST.parse_portal(INGEST.PORTAL_SNAPSHOT.read_text(encoding="utf-8"))
    assert {f["file"] for f in found} == {
        d["file"] for d in _manifest()["documents"] if d["doc_type"] != "corrigendum" and not d.get("catalog_url")
    }
    assert len(found) == 16


def test_every_link_on_the_itida_track_page_is_in_the_corpus():
    """The 15 distinct links of the TAX-02 track page (portal page on www/portal hosts counted once) are all ingested."""
    track_blob = (OFFICIAL / "itida" / "tax02_track_guide.json").read_text(encoding="utf-8")
    links = {u.rstrip("\\") for u in re.findall(r'https?://[^\s"<>)\]]+', track_blob)}
    portal = {u for u in links if "/content/aladlt-altryfyt" in u}
    links = (links - portal) | {"PORTAL"}
    assert len(links) == 15
    corpus = _corpus()
    by_url = {d["url"].replace("://www.", "://"): d for d in corpus.values()}
    man_files = {d["file"] for d in _manifest()["documents"]}
    for u in links - {"PORTAL"}:
        d = by_url.get(u.replace("://www.", "://"))
        assert d is not None and d["chars"] > 300 and d["text"], u
    # the portal page itself is a list of 16 PDFs: every one of them is in the corpus
    assert {d["file"] for d in corpus.values() if d.get("file", "").endswith(".pdf")} == man_files


def test_corpus_has_the_news_and_itida_entries_with_honest_dates():
    corpus = _corpus()
    for i in NEWS_IDS:
        d = corpus[i]
        assert d["extraction_method"] == "html" and d["category"] == "eta_news" and d["chars"] > 2000, i
        assert d["url"].startswith("https://portal.eta.gov.eg/ar/news/") and (OFFICIAL / d["file"]).exists(), i
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", d["published_date"]) and d["effective_date"] is None, i
        assert d["body_links"] == [], i  # none of the five pages links to a PDF
    assert corpus["eta-news-mof-decree-420-of-2025"]["title_ar"] == "قرار وزير المالية رقم 420 لسنة 2025"
    assert sum(d.get("category") == "itida_track" for d in corpus.values()) == 12
    pkg = document_to_package(corpus["eta-news-mof-decree-420-of-2025"])
    assert pkg.source == "official" and pkg.category == "eta_news" and pkg.effective_date == ""
    assert "2025-11-12" in pkg.source_reference_ar and pkg.source_url.endswith("qrar-wzyr-almalyt-rqm-420-lsnt-2025")
    ip = document_to_package(corpus["itida-tax-02-qa-inq-tax-02-b2-01"])
    assert "ITIDA" in ip.source_reference_en and "not legal text" in ip.summary_en


def test_guide_was_reocred_page_by_page_and_grew():
    g = _corpus()["eta-the-tax-incentives-and-facilitation-guide-v1"]
    c = g["cleanup"]
    assert g["extraction_method"] == "ocr-best-of-psm" and g["pages"] == 48 == len(c["pages_ocr"])
    assert c["ocr_dpi"] >= 300 and set(c["ocr_psm_candidates"]) == {3, 4, 6}
    assert g["chars"] > c["chars_before_reocr"] == 24485
    assert all(p["chars"] > 0 for p in c["pages_ocr"])  # no page came out empty
    assert c["page_chars_avg"] == round(sum(p["chars"] for p in c["pages_ocr"]) / 48)


def test_official_search_indexes_native_passages_and_keeps_citations(tmp_path):
    arabic = "يوضح المصدر كيفية الاحتفاظ بدفتر خاص بنفقات المشروع."
    english = "Keep a dedicated expense ledger for the project."
    ar = {"id": "eta-original-ar", "url": "https://www.eta.gov.eg/original-ar.pdf",
          "title_ar": "سجلات المشروع", "title_en": "Translated project title", "text": arabic,
          "date_source_note_ar": "التاريخ من المستند الأصلي", "date_source_note": "Date from the original"}
    en = {"id": "eta-original-en", "url": "https://www.eta.gov.eg/original-en.pdf",
          "title_ar": "عنوان العرض بالعربية", "title_en": "Original English guidance", "text": english}
    corpus = tmp_path / "official_corpus.json"
    corpus.write_text(json.dumps({"documents": [ar, en]}, ensure_ascii=False), encoding="utf-8")
    store = Store(":memory:")
    assert load_corpus(store, corpus) == 2
    package = store.get_package(ar["id"])
    assert not package.details_en and "Date from the original" in package.summary_en
    assistant = Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))
    assert {(chunk.package_id, chunk.lang, chunk.text) for chunk in store.list_chunks() if chunk.embedding} == {
        (ar["id"], "ar", ar["title_ar"]), (ar["id"], "ar", arabic),
        (en["id"], "en", en["title_en"]), (en["id"], "en", english),
    }
    assert {citation.source_url for citation in store.list_citations()} == {ar["url"], en["url"]}
    hits, _ = assistant.retrieve("dedicated expense ledger")
    assert hits and hits[0].pkg.source_url == en["url"]


@pytest.fixture(scope="module")
def assistant():
    store = Store(":memory:")
    store.seed_from_json(SEED)
    load_corpus(store, CORPUS)
    return Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize))


@pytest.mark.parametrize("query,expected", [
    ("قرار وزير المالية 420 لسنة 2025", "eta-news-mof-decree-420-of-2025"),
    ("البطاقة الضريبية المؤقتة 8 أشهر", "eta-news-temporary-tax-cards-8-months"),
    ("لقاء رئيس مصلحة الضرائب مع غرفة التجارة النمساوية", "eta-news-austrian-chamber-of-commerce"),
    ("هل ستتاح نصوص تشريعية موحدة ومعتمدة", "itida-tax-02-qa-inq-tax-02-b2-01"),
])
def test_new_entries_are_retrieved_first(assistant, query, expected):
    hits, _ = assistant.retrieve(query)
    assert hits and hits[0].pkg.id == expected, [h.pkg.id for h in hits[:3]]


def test_itida_entries_do_not_outrank_the_laws(assistant):
    for q, law in (("تسوية أوضاع الممولين والمكلفين القانون رقم 5 لسنة 2025", "eta-law-no-5-of-2025"),
                   ("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016 تجديد العمل", "eta-law-no-152-of-2026")):
        hits, _ = assistant.retrieve(q)
        ids = [h.pkg.id for h in hits]
        assert law in ids[:3], ids[:5]
        assert not ids[0].startswith("itida-"), ids[:3]


def test_news_is_searchable_without_being_used_as_a_legal_answer(assistant):
    question = "ما هو قرار وزير المالية رقم 420 لسنة 2025؟"
    hits, _ = assistant.retrieve(question)
    news = next(hit.pkg for hit in hits if hit.pkg.id == "eta-news-mof-decree-420-of-2025")
    assert news.source_url == "https://portal.eta.gov.eg/ar/news/qrar-wzyr-almalyt-rqm-420-lsnt-2025"
    assert not assistant.answer(question)["citations"]
