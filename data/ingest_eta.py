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


def extract_one(path: Path, max_ocr_pages: int) -> tuple[str, str, int]:
    data = path.read_bytes()
    text, pages = ocr.pdf_text_layer(data)
    if len(text.replace("\n", "")) >= ocr.OCR_MIN_CHARS:
        return text, "text-layer", pages
    return ocr.ocr_pdf_bytes(data, max_pages=max_ocr_pages), "ocr", pages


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
            text, method, pages = extract_one(path, args.max_ocr_pages)
        except ocr.OCRUnavailable as exc:
            print("! %s needs OCR but OCR is unavailable: %s" % (path.name, exc))
            continue
        entry = {k: v for k, v in d.items() if k != "path"}
        entry.update({"extraction_method": method, "pages": pages, "chars": len(text), "text": text})
        by_id[d["id"]] = entry
        print("~ %-60s %-10s %3d pages %6d chars" % (path.name[:60], method, pages, len(text)))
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
