#!/usr/bin/env python3
"""Fetch, extract and ingest the official ETA tax-facilitation documents.

Usage (from the repo root, inside the virtualenv):

    python data/ingest_eta.py discover   # parse the ETA portal page -> refresh data/official/manifest.json
    python data/ingest_eta.py download   # download every PDF in the manifest into data/official/
    python data/ingest_eta.py extract    # pypdf text layer, OCR fallback (ara+eng) -> data/official_corpus.json
    python data/ingest_eta.py load       # upsert the corpus into the SQLite knowledge base (TAX_AI_DB)
    python data/ingest_eta.py all        # discover + download + extract + load
    python data/ingest_eta.py extract --files path/to/manual.pdf --title-ar "..." --url "https://..."

If eta.gov.eg blocks automated downloads (WAF / 403 / timeout), download the PDFs manually in a
browser into data/official/ (file names as in manifest.json) and run "extract" + "load".
The Stage-2 "Technical Support Guide" (دليل الدعم الفني للتيسيرات الضريبية) is released by ITIDA only to
Stage-2 qualifiers: drop it into data/official/ and run:
    python data/ingest_eta.py extract --files data/official/<guide>.pdf --title-ar "دليل الدعم الفني للتيسيرات الضريبية" --url "<link from ITIDA>"
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import ocr  # noqa: E402
from app.official import PORTAL_URL, load_corpus  # noqa: E402

OFFICIAL_DIR = ROOT / "data" / "official"
MANIFEST = OFFICIAL_DIR / "manifest.json"
CORPUS = ROOT / "data" / "official_corpus.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed official https URLs
        return r.read()


def slug_for(filename: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", Path(filename).stem.lower()).strip("-")
    return ("eta-" + s)[:64].rstrip("-")


def parse_portal(page_html: str) -> list[dict]:
    """Return [{url, file, title_ar}] for every PDF link on the ETA facilitation portal page."""
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', page_html, re.S | re.I):
        url = html.unescape(m.group(1))
        if url.startswith("/"):
            url = "https://www.eta.gov.eg" + url
        title = " ".join(html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).split())
        f = Path(url).name
        if f in seen:
            continue
        seen.add(f)
        out.append({"url": url, "file": f, "title_ar": title or f})
    return out


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"portal": PORTAL_URL, "documents": []}


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- text cleanup
# The ETA gazette PDFs store Arabic-Indic digits in *visual* order, so pypdf returns "٦٢٠٢" for 2026,
# "٨٤١" for 148, "٥,٢١" for 12,5, "٠٣ مكرر" for "30 bis", and so on; a few runs are even scrambled
# ("٠٢٢٦" for 2026). pdftotext (poppler) keeps the digits in reading order but loses letters/spaces,
# so it is used only as a digit *reference* to repair the pypdf text (see fix_reversed_arabic_digits).
_ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
_PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
_TO_ARABIC_INDIC = str.maketrans(_PERSIAN, _ARABIC_INDIC)
_PERSIAN_LETTERS = str.maketrans({"ی": "ي", "ک": "ك", "ھ": "ه", "ە": "ه"})
_TO_ASCII = str.maketrans(_ARABIC_INDIC + _PERSIAN, "0123456789" * 2)
_FROM_ASCII = str.maketrans("0123456789", _ARABIC_INDIC)
_NUM_RE = re.compile(r"[0-9٠-٩۰-۹]+(?:[.,٫][0-9٠-٩۰-۹]+)*")
_FORMAT_CHARS_RE = re.compile("[\u00ad\u061c\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u0640]")
_MONTHS_AR = ("يناير|فبراير|مارس|ابريل|أبريل|إبريل|مايو|يونيو|يونية|يوليو|يوليه|يولية|اغسطس|أغسطس|سبتمبر|اكتوبر|أكتوبر|نوفمبر|ديسمبر")


def _ascii_digits(token: str) -> str:
    return token.translate(_TO_ASCII)


def _is_year(ascii_token: str) -> bool:
    """A plausible Gregorian (1900-2099) or Hijri (1300-1499) year written with 4 digits."""
    if len(ascii_token) != 4 or not ascii_token.isdigit():
        return False
    y = int(ascii_token)
    return 1900 <= y <= 2099 or 1300 <= y <= 1499


def reversed_year_tokens(text: str) -> list[str]:
    """Digit runs that are a year only when read backwards ('٦٢٠٢' / '6202' -> 2026), i.e. visual-order artifacts."""
    out = []
    for m in _NUM_RE.finditer(text or ""):
        a = _ascii_digits(m.group(0))
        if len(a) == 4 and a.isdigit() and not _is_year(a) and _is_year(a[::-1]):
            out.append(m.group(0))
    return out


def numeric_tokens(text: str) -> list[str]:
    """Multi-digit numbers (ASCII-folded, decimal separators kept) in reading order."""
    return [t for t in (_ascii_digits(m.group(0)) for m in _NUM_RE.finditer(text or "")) if sum(c.isdigit() for c in t) >= 2]


def _unique_year_permutation(ascii_token: str) -> str | None:
    if len(ascii_token) != 4 or not ascii_token.isdigit():
        return None
    cands = {"".join(p) for p in __import__("itertools").permutations(ascii_token)}
    cands = [c for c in cands if 1990 <= int(c) <= 2035 and c[0] != "0"]
    return cands[0] if len(cands) == 1 else None


def fix_reversed_arabic_digits(text: str, reference_text: str | None = None, reverse_mode: bool | None = None,
                               stats: dict | None = None) -> str:
    """Repair digit runs stored in visual order (and Persian digits) in pypdf output.

    * Every multi-digit run (decimal separators included: '٥,٢١' -> '١٢,٥') is a candidate for reversal; single
      digits are never touched, palindromes are no-ops.
    * With reference_text (pdftotext of the same PDF, whose digits are in reading order) each run is matched
      against the reference numbers: reversed if only the reversed form exists there, kept if only the
      forward form exists, and, for scrambled runs ('٠٢٢٦'), replaced by the single reference number that has
      the same digits.
    * Without a reference, years are decided by plausibility (1900-2099 / Hijri 1300-1499: '٦٢٠٢' -> '٢٠٢٦',
      '٢٠٢٦' stays), a scrambled year is fixed only when exactly one year in 1990-2035 has those digits, and any
      other run is reversed only when the document is in "reversed mode" (it contains reversed years).
    Output digits are Arabic-Indic. Legitimate forward numbers are left alone. stats (optional dict) counts
    'reversed', 'kept', 'scrambled_fixed' and 'unresolved'.
    """
    from collections import Counter

    if not text:
        return text
    st = stats if stats is not None else {}
    for k in ("reversed", "kept", "scrambled_fixed", "unresolved"):
        st.setdefault(k, 0)
    mode = bool(reversed_year_tokens(text)) if reverse_mode is None else reverse_mode
    ref = Counter(numeric_tokens(reference_text)) if reference_text else None

    def repl(m: re.Match) -> str:
        raw = m.group(0)
        a = _ascii_digits(raw)
        ndig = sum(c.isdigit() for c in a)
        if ndig < 2:
            return raw.translate(_TO_ARABIC_INDIC)
        rev = a[::-1]
        if a == rev:
            st["kept"] += 1
            return a.translate(_FROM_ASCII)
        choice = None
        if ref is not None:
            nf, nr = ref.get(a, 0), ref.get(rev, 0)
            if nf or nr:
                choice = rev if (nr > nf or (nr == nf and mode)) else a
                ref[choice] -= 1
            else:
                same = [r for r, n in ref.items() if n > 0 and len(r) == len(a) and sorted(r) == sorted(a)]
                if len(same) == 1:
                    ref[same[0]] -= 1
                    st["scrambled_fixed"] += 1
                    return same[0].translate(_FROM_ASCII)
        if choice is None:
            if len(a) == 4 and a.isdigit():
                if _is_year(a) and not _is_year(rev):
                    choice = a
                elif _is_year(rev) and not _is_year(a):
                    choice = rev
                elif not _is_year(a) and not _is_year(rev):
                    fixed = _unique_year_permutation(a)
                    if fixed:
                        st["scrambled_fixed"] += 1
                        return fixed.translate(_FROM_ASCII)
                    st["unresolved"] += 1
                    choice = rev if mode else a
                else:
                    choice = rev if mode else a
            else:
                choice = rev if mode else a
        st["reversed" if choice == rev else "kept"] += 1
        return choice.translate(_FROM_ASCII)

    return _NUM_RE.sub(repl, text)


def fix_mirrored_parentheses(text: str) -> str:
    """Visual-order lines come out as ') المادة الأولى (' / 'مادة )٣١(': swap them when a line opens with ')'."""
    out = []
    for line in text.split("\n"):
        first = next((c for c in line if c in "()"), "")
        if first == ")":
            line = line.translate(str.maketrans("()", ")("))
        line = re.sub(r"\(\s+", "(", line)
        line = re.sub(r"\s+\)", ")", line)
        out.append(line)
    return "\n".join(out)


_OCR_NOISE_CHARS_RE = re.compile(r"[|~¢¦¬°©®§¶^_=<>\\{}\[\]*#@$%&+]|[\u0300-\u036f]")
_OCR_LATIN_WORD_RE = re.compile(r"(?<![\w])[A-Za-z][A-Za-z']{0,9}(?![\w])")
_KEEP_LATIN = {"VAT", "PDF", "ID", "TAX", "ETA", "SMS", "QR", "OTP", "URL", "EGP"}


def _clean_ocr_line(line: str) -> str:
    line = _OCR_NOISE_CHARS_RE.sub(" ", line)
    ar = len(re.findall(r"[\u0600-\u06ff]", line))
    if ar >= 4:  # mostly-Arabic line: lone short Latin tokens are Tesseract noise
        line = _OCR_LATIN_WORD_RE.sub(lambda m: m.group(0) if m.group(0).upper() in _KEEP_LATIN else " ", line)
    line = re.sub(r"[.\u2026·•]{3,}", " … ", line)
    line = re.sub(r"(?:(?<=\s)|^)[-–—:;,.'\"!?)(]+(?=\s|$)", " ", line)
    toks = line.split()
    if toks and sum(len(t) == 1 for t in toks) / len(toks) >= 0.7 and len(toks) >= 4:
        return ""  # '2 2 2 2 2 2' signature-line garbage
    return " ".join(toks)


def clean_arabic_pdf_text(text: str, is_ocr: bool = False, reference_text: str | None = None,
                          stats: dict | None = None) -> str:
    """Clean text extracted from an Arabic PDF (pypdf text layer, or Tesseract OCR when is_ocr=True).

    Common to both: NFKC (presentation forms/ligatures -> letters), drop bidi/zero-width/soft-hyphen/tatweel
    noise, Persian -> Arabic-Indic digits, rejoin detached tanween ('وفق ً ا' -> 'وفقًا'), collapse spaces and
    blank lines, drop repeated running headers and bare page numbers.
    Text layer only: repair visual-order digits (fix_reversed_arabic_digits, optional pdftotext reference_text)
    and mirrored parentheses. OCR only: strip Tesseract symbol noise, stray Latin tokens and garbage lines.
    """
    import unicodedata

    t = unicodedata.normalize("NFKC", text or "")
    t = _FORMAT_CHARS_RE.sub("", t).translate(_PERSIAN_LETTERS)
    t = t.replace("\r", "\n").replace("\u00a0", " ")
    if not is_ocr:
        t = fix_reversed_arabic_digits(t, reference_text=reference_text, stats=stats)
        t = fix_mirrored_parentheses(t)
    else:
        t = t.translate(_TO_ARABIC_INDIC)
    t = re.sub(r"([\u0621-\u064a]) *([\u064b-\u0652]) +ا(?!\w)", r"\1\2ا", t)  # 'وفق ً ا' -> 'وفقًا'
    lines = []
    seen_headers: set[str] = set()
    for raw in t.split("\n"):
        line = _clean_ocr_line(raw) if is_ocr else " ".join(raw.split())
        line = re.sub(r"\s+([،؛:.,!؟])", r"\1", line)
        if not line:
            lines.append("")
            continue
        if re.fullmatch(r"[\d٠-٩]{1,3}", line):  # bare page number
            continue
        if len(line) > 25 and not is_ocr and re.match(r"^(الجريدة|الجریدة)", line):
            if line in seen_headers:
                continue  # repeated gazette running header (kept once: it carries the issue and date)
            seen_headers.add(line)
        lines.append(line)
    out, blank = [], False
    for line in lines:
        if line:
            out.append(line)
            blank = False
        elif not blank:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def pdftotext_reference(path: Path) -> str | None:
    """pdftotext keeps digit runs in reading order; used only as a digit reference for the pypdf text."""
    import shutil
    import subprocess

    if not shutil.which("pdftotext"):
        return None
    try:
        r = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=120, check=True)
    except Exception:
        return None
    import unicodedata

    return _FORMAT_CHARS_RE.sub("", unicodedata.normalize("NFKC", r.stdout.decode("utf-8", errors="replace")))


def cmd_discover(_args) -> int:
    try:
        page = _get(PORTAL_URL).decode("utf-8", errors="replace")
    except Exception as exc:
        print("! Could not fetch the ETA portal (%s). Download the PDFs manually; see data/OFFICIAL_SOURCES.md" % exc)
        return 2
    man = load_manifest()
    known = {d["file"]: d for d in man.get("documents", [])}
    found = parse_portal(page)
    for item in found:
        d = known.get(item["file"], {})
        d.update({k: v for k, v in item.items() if k != "title_ar" or not d.get("title_ar_override")})
        d.setdefault("id", slug_for(item["file"]))
        known[item["file"]] = d
    man["documents"] = list(known.values())
    man["discovered_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_json(MANIFEST, man)
    print("discovered %d PDF links -> %s" % (len(found), MANIFEST.relative_to(ROOT)))
    return 0


def cmd_download(_args) -> int:
    OFFICIAL_DIR.mkdir(parents=True, exist_ok=True)
    failed = 0
    for d in load_manifest()["documents"]:
        dest = OFFICIAL_DIR / d["file"]
        if dest.exists() and dest.stat().st_size > 0:
            print("= %s (cached)" % d["file"])
            continue
        try:
            dest.write_bytes(_get(d["url"], timeout=180))
            print("+ %s (%d KB)" % (d["file"], dest.stat().st_size // 1024))
        except Exception as exc:
            failed += 1
            print("! %s: %s -> download it manually from %s" % (d["file"], exc, d["url"]))
    return 1 if failed else 0


def extract_one(path: Path, max_ocr_pages: int) -> tuple[str, str, int, dict]:
    """Extract and clean one PDF -> (text, method, pages, cleanup_stats)."""
    data = path.read_bytes()
    text, pages = ocr.pdf_text_layer(data)
    stats: dict = {}
    if len(text.replace("\n", "")) >= ocr.OCR_MIN_CHARS:
        before = len(reversed_year_tokens(text))
        cleaned = clean_arabic_pdf_text(text, reference_text=pdftotext_reference(path), stats=stats)
        stats.update({"reversed_years_before": before, "reversed_years_after": len(reversed_year_tokens(cleaned))})
        return cleaned, "text-layer", pages, stats
    raw = ocr.ocr_pdf_bytes(data, max_pages=max_ocr_pages)
    cleaned = clean_arabic_pdf_text(raw, is_ocr=True)
    stats.update({"ocr_chars_before": len(raw), "ocr_chars_after": len(cleaned)})
    return cleaned, "ocr", pages, stats


def cmd_extract(args) -> int:
    man = load_manifest()
    docs = man["documents"]
    if args.files:  # ad-hoc documents (e.g. the Stage-2 Technical Support Guide)
        docs = []
        for f in args.files:
            p = Path(f)
            docs.append({"id": slug_for(p.name), "file": p.name, "path": str(p), "url": args.url or "",
                         "title_ar": args.title_ar or p.stem, "title_en": args.title_en or args.title_ar or p.stem,
                         "doc_type": "manual"})
    corpus = json.loads(CORPUS.read_text(encoding="utf-8")) if CORPUS.exists() else {"documents": []}
    by_id = {d["id"]: d for d in corpus.get("documents", [])}
    for d in docs:
        path = Path(d.get("path") or OFFICIAL_DIR / d["file"])
        if not path.exists():
            print("! missing %s (run download, or place it manually)" % path)
            continue
        try:
            text, method, pages, stats = extract_one(path, args.max_ocr_pages)
        except ocr.OCRUnavailable as exc:
            print("! %s needs OCR but OCR is unavailable: %s" % (path.name, exc))
            continue
        entry = {k: v for k, v in d.items() if k != "path"}
        entry.update({"extraction_method": method, "pages": pages, "chars": len(text), "cleanup": stats, "text": text})
        by_id[d["id"]] = entry
        print("~ %-60s %-10s %3d pages %6d chars  %s" % (path.name[:60], method, pages, len(text), stats))
    corpus = {"meta": {"portal": PORTAL_URL,
                       "note_en": "Text extracted automatically (pypdf text layer or Tesseract OCR ara+eng) from official PDFs "
                                  "published by the Egyptian Tax Authority. Extraction/OCR errors are possible; the official PDF prevails.",
                       "note_ar": "نصوص مستخرجة آليًا من ملفات PDF رسمية منشورة على بوابة مصلحة الضرائب المصرية، وقد تحتوي أخطاء استخراج؛ والعبرة بالملف الرسمي.",
                       "extracted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
              "documents": sorted(by_id.values(), key=lambda x: x["id"])}
    save_json(CORPUS, corpus)
    print("corpus: %d documents -> %s" % (len(corpus["documents"]), CORPUS))
    return 0


def cmd_load(args) -> int:
    import os

    from app.store import Store

    db = args.db or os.environ.get("TAX_AI_DB", str(ROOT / "data" / "tax02.db"))
    n = load_corpus(Store(db), CORPUS)
    print("loaded %d official documents into %s" % (n, db))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["discover", "download", "extract", "load", "all"])
    ap.add_argument("--files", nargs="*", help="extract these PDFs instead of the manifest")
    ap.add_argument("--title-ar")
    ap.add_argument("--title-en")
    ap.add_argument("--url")
    ap.add_argument("--db")
    ap.add_argument("--max-ocr-pages", type=int, default=60)
    args = ap.parse_args(argv)
    if args.command == "all":
        rc = cmd_discover(args)
        rc = max(rc, cmd_download(args))
        rc = max(rc, cmd_extract(args))
        return max(rc, cmd_load(args))
    return {"discover": cmd_discover, "download": cmd_download, "extract": cmd_extract, "load": cmd_load}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
