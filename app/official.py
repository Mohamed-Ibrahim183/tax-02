"""Load the official ETA document corpus (data/official_corpus.json) into the knowledge base.

The corpus is produced by data/ingest_eta.py from the PDFs published on the ETA portal page
"الأدلة التعريفية والقوانين والقرارات لمبادرة الحوافز والتسهيلات الضريبية". Each document becomes one
FacilitationPackage with source="official", category="official_document", the exact official
URL, and its text split into retrievable passages (embedded for vector search like any other chunk).
Besides the PDFs, the corpus holds ETA portal news pages (publisher "eta_news", category "eta_news") and the ITIDA
TAX-02 track brief + Q&A (publisher "itida", category "itida_track"), both extracted from saved snapshots; they carry
their page's published_date but no effective_date (none is stated on the page, so none is guessed).
No legal text is invented: passages are what pypdf / OCR extracted from the official PDFs (after the digit /
OCR cleanup in data/ingest_eta.py). effective_date / expiry_date come from data/official/manifest.json, where each
date was read from the PDF itself and is documented in date_source_note (+ _ar); the note is also stored as the
first passage so the assistant can cite where a date came from. Dates are ISO YYYY-MM-DD, or YYYY-MM when the PDF
prints only the month (date_precision == "month").
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .models import FacilitationPackage

PORTAL_URL = "https://www.eta.gov.eg/ar/content/aladlt-altryfyt-lmbadrt-alhwafz-w-altshylat-aldrybyt"
PASSAGE_CHARS = 550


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
    return ("وثيقة رسمية منشورة على بوابة مصلحة الضرائب المصرية — %s" % title_ar,
            "Official document published on the Egyptian Tax Authority portal — %s" % title_en,
            ("%s (نص مستخرج آليًا من ملف PDF الرسمي؛ طريقة الاستخراج: %s). %s" % (title_ar, method, _date_summary(doc, "ar"))).strip(),
            ("%s (text extracted automatically from the official PDF; method: %s). %s" % (title_en, method, _date_summary(doc, "en"))).strip())


def document_to_package(doc: dict) -> FacilitationPackage:
    passages = split_passages(doc.get("text", ""))
    note_ar, note_en = (doc.get("date_source_note_ar") or "").strip(), (doc.get("date_source_note") or "").strip()
    if note_ar:
        passages.insert(0, "مصدر التحقق من تاريخ السريان: " + note_ar)
    title_ar, title_en = doc["title_ar"], doc.get("title_en") or doc["title_ar"]
    ref_ar, ref_en, sum_ar, sum_en = _source_texts(doc, title_ar, title_en)
    return FacilitationPackage(
        id=doc["id"], category=doc.get("category") or "official_document", title_ar=title_ar, title_en=title_en,
        source_reference_ar=ref_ar, source_reference_en=ref_en,
        source_url=doc["url"], effective_date=doc.get("effective_date") or "", expiry_date=doc.get("expiry_date") or None,
        summary_ar=sum_ar, summary_en=sum_en,
        details_ar="\n".join(passages), details_en=("Effective-date source: " + note_en) if note_en else "",
        keywords_ar=[title_ar] + list(doc.get("keywords_ar", [])), keywords_en=[title_en] + list(doc.get("keywords_en", [])),
        follow_ups_ar=[], follow_ups_en=[], source="official")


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
