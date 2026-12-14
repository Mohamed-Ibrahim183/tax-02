"""Source formats and coverage for the active Data Editor search library."""
from collections import Counter
from pathlib import PurePosixPath
from urllib.parse import parse_qs, unquote, urlsplit

from .models import FacilitationPackage
from .source_identity import url_identity


_FORMATS = {
    "document": {".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".ppt", ".pptx"},
    "spreadsheet": {".csv", ".xls", ".xlsx", ".xlsm", ".ods", ".tsv"},
    "image": {".png", ".jpg", ".jpeg", ".svg", ".webp", ".bmp", ".tif", ".tiff", ".gif"},
    "data": {".json", ".xml", ".yaml", ".yml", ".zip", ".rar"},
    "video": {".mp4", ".webm", ".mov", ".m4v", ".mkv"},
    "audio": {".mp3", ".wav", ".ogg", ".m4a", ".flac"},
}
_ETA_HOSTS = {"www.eta.gov.eg", "portal.eta.gov.eg", "eta.gov.eg"}


def source_details(pkg: FacilitationPackage, imported: dict | None) -> dict:
    try:
        path = urlsplit(pkg.source_url or "")
    except ValueError:
        path = urlsplit("")
    host = path.hostname or ""
    filename = (imported or {}).get("filename")
    name = filename or unquote(PurePosixPath(path.path).name)
    ext = PurePosixPath(name).suffix.casefold()
    youtube = host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")
    coverage = pkg.source_coverage or None
    video_id = None
    if pkg.source == "builtin" or pkg.source == "custom" and not imported and not pkg.uses_extracted_passages:
        kind = "record"
    elif pkg.source_pages or ext == ".pdf":
        kind = "pdf"
    elif youtube:
        query = parse_qs(path.query)
        if path.path.rstrip("/") in {"/playlist", "/embed/videoseries"}:
            kind = "playlist"
        elif host == "youtu.be" or query.get("v") or path.path.startswith(("/embed/", "/shorts/", "/live/")):
            kind = "video"
            video_id = query.get("v", [path.path.rstrip("/").rsplit("/", 1)[-1]])[0]
        else:
            kind = "web"
    elif path.scheme == "upload" or ext in {".html", ".htm"} and filename:
        kind = next((key for key, extensions in _FORMATS.items() if ext in extensions), "document")
    else:
        kind = next((key for key, extensions in _FORMATS.items() if ext in extensions), "web")
    file_kinds = {"pdf", "document", "spreadsheet", "image", "data", "video", "audio"}
    page = parse_qs(path.fragment).get("page", [""])[0]
    citation_page = int(page) if len(page) <= 8 and page.isascii() and page.isdecimal() and int(page) > 0 else None
    identity = pkg.id
    if kind in {"pdf", "web", "video"}:
        normalized = path._replace(scheme="https", netloc="eta.gov.eg") if host in _ETA_HOSTS else path
        key = url_identity(normalized.geturl())
        identity = video_id or (key[1] if key else pkg.id)
    return {
        "format": kind, "filename": filename or (name if ext and kind in file_kinds else None),
        "host": host if path.scheme in {"https", "http"} else None,
        "pages": pkg.source_pages, "citation_page": citation_page,
        "coverage": coverage, "asset_identity": identity,
    }


def index_totals(entries: list[dict], *, provider: str, backend: str) -> dict:
    indexed = [entry for entry in entries if entry["search"]["status"] == "ready"]
    formats = Counter(e["resource"]["format"] for e in indexed)
    coverage_order = {"unknown": 0, "metadata_only": 1, "publisher-description": 2, "body": 3}
    pdfs, web_pages, videos = {}, set(), {}
    for e in indexed:
        resource = e["resource"]
        key = resource["asset_identity"]
        if resource["format"] == "pdf":
            pdfs[key] = max(pdfs.get(key, 0), resource["pages"] or 0)
        elif resource["format"] == "web":
            web_pages.add(key)
        elif resource["format"] == "video":
            coverage = resource["coverage"] or "unknown"
            videos[key] = max(videos.get(key, "unknown"), coverage, key=lambda value: coverage_order.get(value, 0))
    return {
        "sources": len(indexed), "passages": sum(e["search"]["indexed_passages"] for e in indexed),
        "formats": dict(formats), "forms": sum(e["document_type"] == "form" for e in indexed),
        "pdf_files": len(pdfs), "pdf_pages": sum(pdfs.values()), "pdfs_with_page_count": sum(n > 0 for n in pdfs.values()),
        "web_pages": len(web_pages), "videos": len(videos), "video_coverage": dict(Counter(videos.values())),
        "provider": provider, "backend": backend,
    }
