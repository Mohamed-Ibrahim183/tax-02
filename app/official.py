"""Load the official ETA document corpus (data/official_corpus.json) into the knowledge base.

The corpus is produced by data/ingest_eta.py from the PDFs published on the ETA portal page
"الأدلة التعريفية والقوانين والقرارات لمبادرة الحوافز والتسهيلات الضريبية". Each document becomes one
FacilitationPackage with source="official", category="official_document", the exact official
URL, and its text split into retrievable passages (embedded for vector search like any other chunk).
Besides the PDFs, the corpus holds ETA portal news pages (publisher "eta_news", category "eta_news") and the ITIDA
TAX-02 track brief + Q&A (publisher "itida", category "itida_track"), both extracted from saved snapshots; they carry
their page's published_date but no effective_date (none is stated on the page, so none is guessed).
Search uses original headings and passages from the source. Effective and expiry dates come from
data/official/manifest.json. The verification notes are display metadata. Dates are ISO YYYY-MM-DD or
YYYY-MM for a source that prints only the month.
"""
from __future__ import annotations

import json
import math
import re
from functools import cache
from pathlib import Path

from .language import detect_lang, group_passages
from .models import FacilitationPackage

PORTAL_URL = "https://www.eta.gov.eg/ar/content/aladlt-altryfyt-lmbadrt-alhwafz-w-altshylat-aldrybyt"
PASSAGE_CHARS = 550
_EDITORIAL_REFERENCE = re.compile(r"^(Editorial reference to the Arabic source:[^\r\n]+)$", re.MULTILINE)


def split_passages(text: str, max_chars: int = PASSAGE_CHARS) -> list[str]:
    """Split extracted text into single-line passages of roughly max_chars (paragraph/sentence aware)."""
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n(?=\(?\s*(?:مادة|المادة|البند|أولا|ثانيا|ثالثا)\b)", text or "")]
    out: list[str] = []
    buf = ""
    for para in paras:
        if not para:
            continue
        pieces = [para] if len(para) <= max_chars else re.split(r"(?<=[.!؟?؛:])\s+", para)
        for piece in pieces:
            while len(piece) > max_chars * 1.6:  # very long OCR lines without punctuation
                cut = piece.rfind(" ", 0, max_chars)
                cut = cut if cut > 0 else max_chars
                if buf:
                    out.append(buf)
                    buf = ""
                out.append(piece[:cut].strip())
                piece = piece[cut:].strip()
            if len(buf) + len(piece) + 1 <= max_chars:
                buf = (buf + " " + piece).strip()
            else:
                if buf:
                    out.append(buf)
                buf = piece
    if buf:
        out.append(buf)
    return [p for p in out if len(p) >= 20]


def _date_summary(doc: dict, lang: str) -> str:
    """One short sentence about how the shown effective date was obtained (empty when the doc has no date)."""
    if not doc.get("effective_date"):
        return ""
    ar = lang == "ar"
    out = []
    if doc.get("date_kind") == "inherited":
        out.append("تاريخ السريان موروث من القانون/القرار المنفَّذ (لا يحمل المستند تاريخًا خاصًا به)." if ar
                   else "The effective date is inherited from the law/decision it implements (the document carries no date of its own).")
    if doc.get("date_precision") == "month":
        out.append("المطبوع في المستند هو الشهر فقط." if ar else "The document prints only the month.")
    return " ".join(out)


def _source_texts(doc: dict, title_ar: str, title_en: str) -> tuple[str, str, str, str]:
    """(reference_ar, reference_en, summary_ar, summary_en) by publisher: ETA PDF (default), ETA news page, ITIDA track."""
    pub, method, day = doc.get("publisher"), doc.get("extraction_method", "?"), doc.get("published_date")
    if pub == "official_external":
        return (f"{doc['publisher_ar']} — {title_ar}", f"{doc['publisher_en']} — {title_en}",
                title_ar, title_en)
    if pub == "eta_news":
        on_ar, on_en = (" بتاريخ %s" % day, " on %s" % day) if day else ("", "")
        return ("خبر رسمي منشور على بوابة مصلحة الضرائب المصرية%s — %s" % (on_ar, title_ar),
                "Official news item published on the Egyptian Tax Authority portal%s — %s" % (on_en, title_en),
                "%s (نص الخبر كما نُشر على بوابة المصلحة%s، من لقطة HTML محفوظة)." % (title_ar, on_ar),
                "%s (news text as published on the ETA portal%s, from a saved HTML snapshot)." % (title_en, on_en))
    if pub == "itida":
        on_ar, on_en = (" (نُشر %s)" % day, " (published %s)" % day) if day else ("", "")
        return ("موقع هاكاثون المالية العامة (ITIDA) — صفحة مسار TAX-02%s — %s" % (on_ar, title_ar),
                "Public Finance Impact Hackathon site (ITIDA) — TAX-02 track page%s — %s" % (on_en, title_en),
                "%s (نص صفحة المسار الرسمية على موقع الهاكاثون؛ توضيحات للمسابقة وليست نصًا تشريعيًا)." % title_ar,
                "%s (official track page text on the hackathon site; competition clarifications, not legal text)." % title_en)
    if pub == "eta_public_resource":
        return ("مورد عام منشور أو مشار إليه لدى مصلحة الضرائب المصرية — %s" % title_ar,
                "Public resource published or linked by the Egyptian Tax Authority — %s" % title_en,
                "%s (طريقة الاستخراج: %s)." % (title_ar, method),
                "%s (extraction method: %s)." % (title_en, method))
    if method == "verified-transcription":
        return (doc.get("source_reference_ar") or title_ar,
                doc.get("source_reference_en") or title_en,
                f"{title_ar}. نُقل النص من صفحات المصدر الرسمي بعد مراجعتها.",
                f"{title_en}. The text was transcribed from the reviewed official source pages.")
    return ("وثيقة رسمية منشورة على بوابة مصلحة الضرائب المصرية — %s" % title_ar,
            "Official document published on the Egyptian Tax Authority portal — %s" % title_en,
            ("%s (نص مستخرج آليًا من ملف PDF الرسمي؛ طريقة الاستخراج: %s). %s" % (title_ar, method, _date_summary(doc, "ar"))).strip(),
            ("%s (text extracted automatically from the official PDF; method: %s). %s" % (title_en, method, _date_summary(doc, "en"))).strip())


def document_to_package(doc: dict) -> FacilitationPackage:
    text = doc.get("text", "")
    # Keep labeled English navigation apart from the adjacent Arabic PDF text.
    native = group_passages([
        passage for section in _EDITORIAL_REFERENCE.split(text) for passage in split_passages(section)
    ])
    source_lang = detect_lang(text)
    source_title = doc["title_ar"] if source_lang == "ar" else (doc.get("title_en") or "")
    if source_lang == "en" and doc.get("title_en_is_translation"):
        source_title = ""
    if source_title and not any(source_title in passage for passage in native[source_lang]):
        native[source_lang].insert(0, source_title)
    note_ar, note_en = (doc.get("date_source_note_ar") or "").strip(), (doc.get("date_source_note") or "").strip()
    title_ar, title_en = doc["title_ar"], doc.get("title_en") or doc["title_ar"]
    ref_ar, ref_en, sum_ar, sum_en = _source_texts(doc, title_ar, title_en)
    if note_ar:
        sum_ar += "\nمصدر التحقق من تاريخ السريان: " + note_ar
    if note_en:
        sum_en += "\nEffective-date source: " + note_en
    if correction_url := doc.get("gazette_correction_url"):
        sum_ar += f"\nأُدرجت تصويبات استدراك الجريدة الرسمية المؤرخ ٨ أغسطس ٢٠٢٦: {correction_url}"
        sum_en += f"\nIncludes the Official Gazette corrections published on 8 August 2026: {correction_url}"
    for related in doc.get("related_sources", ()):
        sum_ar += f"\n{related['title_ar']} — {related['url']}"
        sum_en += f"\n{related['title_en']} — {related['url']}"
    return FacilitationPackage(
        id=doc["id"], category=doc.get("category") or "official_document", title_ar=title_ar, title_en=title_en,
        source_reference_ar=ref_ar, source_reference_en=ref_en,
        source_url=doc["url"], effective_date=doc.get("effective_date") or "", expiry_date=doc.get("expiry_date") or None,
        summary_ar=sum_ar, summary_en=sum_en,
        details_ar="\n".join(native["ar"]), details_en="\n".join(native["en"]),
        keywords_ar=[title_ar] + list(doc.get("keywords_ar", [])), keywords_en=[title_en] + list(doc.get("keywords_en", [])),
        follow_ups_ar=[], follow_ups_en=[], source="official", document_type=doc.get("document_type", ""),
        source_pages=pages if type(pages := doc.get("pages")) is int and pages > 0 else None,
        source_coverage=doc.get("coverage_mode") or "")


def load_corpus(store, path: str | Path) -> int:
    p = Path(path)
    if not p.exists():
        return 0
    raw = json.loads(p.read_text(encoding="utf-8"))
    n = 0
    for doc in raw.get("documents", []):
        if not (doc.get("text") or "").strip():
            continue
        store.upsert_package(document_to_package(doc))
        n += 1
    return n


@cache
def _registered_documents() -> dict[str, dict]:
    path = Path(__file__).resolve().parents[1] / "data" / "official_corpus.json"
    if not path.exists():
        return {}
    return {doc["id"]: doc for doc in json.loads(path.read_text(encoding="utf-8"))["documents"]}


@cache
def reviewed_corpus_package(source_id: str) -> FacilitationPackage | None:
    """Read the reviewed source identity independently of the live search library."""
    document = _registered_documents().get(source_id)
    return document_to_package(document) if document else None


def index_public_corpus(store, path: str | Path, embedder) -> dict[str, int]:
    """Prepare every source vector before publishing the batch to the shared index."""
    rows = json.loads(Path(path).read_text(encoding="utf-8"))["documents"]
    ids = set()
    pending = []
    for doc in rows:
        pkg = document_to_package(doc)
        if pkg.id in ids:
            raise ValueError(f"Duplicate source id in this corpus: {pkg.id}")
        ids.add(pkg.id)
        chunks = store.package_chunks(pkg)
        if not chunks:
            raise ValueError(f"No extractable text for {pkg.id}")
        pending.append((pkg, chunks))

    written = {}
    for pkg, chunks in pending:
        vectors = embedder.embed([chunk.text for chunk in chunks])
        if len(vectors) != len(chunks) or any(len(vector) != embedder.dim or not any(vector)
                or not all(math.isfinite(value) for value in vector) for vector in vectors):
            raise ValueError(f"Invalid embeddings for source {pkg.id}")
        for chunk, vector in zip(chunks, vectors):
            chunk.embedding, chunk.embedding_model = vector, embedder.name
        written[pkg.id] = len(chunks)
    store.publish_official_corpus(pending)
    return written
