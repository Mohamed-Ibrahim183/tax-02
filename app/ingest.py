"""Admin ingestion: uploaded files and URLs -> text -> passages -> knowledge package -> vector index.

Files: .txt/.md, .pdf (text layer first, Tesseract OCR fallback for scanned PDFs via app/ocr.py),
images (OCR), .docx (stdlib zip/XML, no extra dependency), .html/.htm.
URLs: http/https only, every hop (redirects included) must resolve to public IP addresses (SSRF guard:
loopback, private, link-local, reserved and multicast ranges are blocked), size and time limited.
An HTML page is reduced to its main text (<article>/<main> when present; scripts, navigation, headers and
footers dropped); a link to a PDF is extracted like an uploaded PDF. The source URL is kept for citations.
Nothing is invented: the stored passages are exactly what was extracted.
"""
from __future__ import annotations

import io
import ipaddress
import os
import re
import socket
import uuid
import zipfile
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

from . import ocr
from .language import group_passages
from .models import FacilitationPackage
from .official import split_passages

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_URL_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 4
URL_TIMEOUT = 20.0
FILE_TYPES = (".txt", ".md", ".pdf", ".docx", ".html", ".htm") + ocr.IMAGE_EXTENSIONS
_AR = re.compile(r"[\u0621-\u064A]")
_LATIN = re.compile(r"[A-Za-z]")


class IngestError(ValueError):
    """User-facing ingestion problem (bad type, empty text, blocked URL...). status = suggested HTTP code."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ extraction
def docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise IngestError("Not a valid .docx file") from exc
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", " ", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        text = text.replace(a, b)
    return text


_SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "button", "select", "template", "iframe"}
_BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "main", "table", "ul", "ol", "blockquote"}


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.title = ""
        self._in_title = False
        self.parts: dict[str, list[str]] = {"all": [], "main": []}
        self.main_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
        elif tag == "title":
            self._in_title = True
        if tag in ("article", "main"):
            self.main_depth += 1
        if tag in _BLOCK:
            self._add("\n")

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self._add("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self._in_title = False
        if tag in ("article", "main") and self.main_depth:
            self.main_depth -= 1
        if tag in _BLOCK:
            self._add("\n")

    def _add(self, s: str) -> None:
        self.parts["all"].append(s)
        if self.main_depth:
            self.parts["main"].append(s)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if not self.skip:
            self._add(data)


def html_text(html: str) -> tuple[str, str]:
    """Return (title, main_text) of an HTML page."""
    p = _HTMLText()
    p.feed(html)
    p.close()

    def tidy(chunks: list[str]) -> str:
        lines = [" ".join(x.split()) for x in "".join(chunks).splitlines()]
        out, prev = [], None
        for ln in lines:
            if ln and ln != prev:
                out.append(ln)
            prev = ln
        return "\n".join(out)

    main = tidy(p.parts["main"])
    text = main if len(main) >= 200 else tidy(p.parts["all"])
    return " ".join(p.title.split()), text


def extract_file(filename: str, data: bytes) -> tuple[str, str]:
    """Return (text, method) for an uploaded file. method: plain-text | text-layer | ocr | docx | html."""
    text, method, _ = extract_file_source(filename, data)
    return text, method


def extract_file_source(filename: str, data: bytes) -> tuple[str, str, int | None]:
    name = (filename or "").lower().strip()
    if not name.endswith(FILE_TYPES):
        raise IngestError("Unsupported file type. Allowed: " + ", ".join(FILE_TYPES), status=415)
    if len(data) > MAX_FILE_BYTES:
        raise IngestError("File larger than %d MB" % (MAX_FILE_BYTES // (1024 * 1024)), status=413)
    if not data:
        raise IngestError("Empty file")
    if name.endswith(".docx"):
        return docx_text(data), "docx", None
    if name.endswith((".html", ".htm")):
        return html_text(data.decode("utf-8", errors="replace"))[1], "html", None
    try:
        if name.endswith(".pdf"):
            return ocr.extract_pdf_source(data)
        if name.endswith(".md"):
            name = name[:-3] + ".txt"
        text, method = ocr.extract_document(name, data)
        return text, method, None
    except ocr.OCRUnavailable as exc:
        raise IngestError("OCR unavailable: %s" % exc, status=501) from exc
    except ocr.ExtractionError as exc:
        raise IngestError(str(exc)) from exc


# ------------------------------------------------------------------ URL fetch (SSRF-safe)
def _resolve(host: str) -> list[str]:
    try:
        return sorted({ai[4][0] for ai in socket.getaddrinfo(host, None)})
    except socket.gaierror as exc:
        raise IngestError("Could not resolve host %s" % host) from exc


def _allowed_nets() -> list:
    """INGEST_ALLOW_NETS: optional comma-separated CIDRs exempted from the private-range block, for hosts behind a
    fake-IP DNS proxy (e.g. 198.18.0.0/15 in some sandboxes). Empty by default; never put loopback/metadata here."""
    out = []
    for part in os.environ.get("INGEST_ALLOW_NETS", "").split(","):
        part = part.strip()
        if part:
            try:
                out.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                continue
    return out


def check_url(url: str) -> str:
    """Validate scheme/host and that every resolved address is public. Returns the normalised URL."""
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https"):
        raise IngestError("Only http:// and https:// URLs are allowed")
    if not u.hostname:
        raise IngestError("URL has no host")
    if u.username or u.password:
        raise IngestError("URLs with credentials are not allowed")
    host = u.hostname
    try:
        addrs = [str(ipaddress.ip_address(host))]
    except ValueError:
        if host.lower() in ("localhost",) or host.lower().endswith((".localhost", ".local", ".internal")):
            raise IngestError("Blocked host: %s" % host, status=400)
        addrs = _resolve(host)
    for a in addrs:
        ip = ipaddress.ip_address(a)
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_loopback and not ip.is_link_local and any(ip in net for net in _allowed_nets()):
            continue
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_private or ip.is_link_local:
            raise IngestError("Blocked address for %s (private, loopback or reserved network)" % host, status=400)
    return u.geturl()


def fetch_url(url: str, transport: httpx.BaseTransport | None = None) -> tuple[bytes, str, str]:
    """GET a URL following redirects manually (each hop re-checked). Returns (body, content_type, final_url)."""
    current = check_url(url)
    headers = {"User-Agent": "TAX-02-assistant-ingest/1.0 (+admin knowledge ingestion)", "Accept": "text/html,application/pdf,*/*;q=0.5"}
    with httpx.Client(timeout=URL_TIMEOUT, follow_redirects=False, transport=transport, headers=headers) as client:
        for _ in range(MAX_REDIRECTS + 1):
            with client.stream("GET", current) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    current = check_url(urljoin(current, r.headers["location"]))
                    continue
                if r.status_code != 200:
                    raise IngestError("The URL returned HTTP %d" % r.status_code, status=502)
                declared = int(r.headers.get("content-length") or 0)
                if declared > MAX_URL_BYTES:
                    raise IngestError("Remote file larger than %d MB" % (MAX_URL_BYTES // (1024 * 1024)), status=413)
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_URL_BYTES:
                        raise IngestError("Remote file larger than %d MB" % (MAX_URL_BYTES // (1024 * 1024)), status=413)
                return bytes(buf), (r.headers.get("content-type") or "").lower(), current
    raise IngestError("Too many redirects", status=502)


def extract_url(url: str, transport: httpx.BaseTransport | None = None) -> tuple[str, str, str, str]:
    """Return (title, text, method, final_url)."""
    title, text, method, final, _ = extract_url_source(url, transport)
    return title, text, method, final


def extract_url_source(url: str, transport: httpx.BaseTransport | None = None) -> tuple[str, str, str, str, int | None]:
    try:
        body, ctype, final = fetch_url(url, transport=transport)
    except httpx.HTTPError as exc:
        raise IngestError("Could not fetch the URL: %s" % type(exc).__name__, status=502) from exc
    path = urlparse(final).path.lower()
    if "pdf" in ctype or path.endswith(".pdf") or body[:5] == b"%PDF-":
        text, method, pages = extract_file_source("remote.pdf", body)
        title = re.sub(r"[_\-]+", " ", path.rsplit("/", 1)[-1].rsplit(".", 1)[0]).strip()
        return title, text, method, final, pages
    if "html" in ctype or body.lstrip()[:1] == b"<":
        title, text = html_text(body.decode("utf-8", errors="replace"))
        return title, text, "html", final, None
    if ctype.startswith("text/"):
        return "", body.decode("utf-8", errors="replace"), "plain-text", final, None
    raise IngestError("Unsupported content type: %s" % (ctype or "unknown"), status=415)


# ------------------------------------------------------------------ package
def build_package(*, title: str, text: str, source_url: str, kind: str, effective_date: str = "",
                  expiry_date: str | None = None, method: str = "") -> tuple[FacilitationPackage, int]:
    text = (text or "").strip()
    passages = split_passages(text)
    if not passages:
        raise IngestError("No readable text was extracted (%s)" % (method or "extraction"))
    title = (title or "").strip()[:200] or passages[0][:80]
    native = group_passages(passages)
    is_url = kind == "url"
    ref_ar = ("رابط أضافه مسؤول النظام — %s" if is_url else "مستند رفعه مسؤول النظام — %s") % title
    ref_en = ("Admin-added link — %s" if is_url else "Admin-uploaded document — %s") % title
    method_txt = " (OCR)" if method == "ocr" else ""
    pkg = FacilitationPackage(
        id="admin-" + uuid.uuid4().hex[:10], category="admin_url" if is_url else "admin_upload",
        title_ar=title, title_en=title, source_reference_ar=ref_ar, source_reference_en=ref_en,
        source_url=source_url, effective_date=effective_date or "", expiry_date=expiry_date or None,
        summary_ar="%s — نص مستخرج آليًا%s، أضافه مسؤول النظام بتاريخ %s." % (title, method_txt, date.today().isoformat()),
        summary_en="%s — text extracted automatically%s, added by an administrator on %s." % (title, method_txt, date.today().isoformat()),
        details_ar="\n".join(native["ar"]), details_en="\n".join(native["en"]),
        keywords_ar=[title], keywords_en=[title], follow_ups_ar=[], follow_ups_en=[], source="custom")
    return pkg, len(passages)
