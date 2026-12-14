"""Exact identities for imported files, extracted text and source links."""
from hashlib import sha256
from unicodedata import normalize
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


SourceIdentity = tuple[str, str]


def file_identity(data: bytes) -> SourceIdentity:
    return "file", sha256(data).hexdigest()


def text_identity(text: str) -> SourceIdentity | None:
    canonical = " ".join(normalize("NFC", text).split())
    return ("text", sha256(canonical.encode()).hexdigest()) if canonical else None


def url_identity(url: str) -> SourceIdentity | None:
    try:
        parts = urlsplit(url.strip())
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not host or parts.username is not None:
        return None
    if ":" in host:
        host = f"[{host}]"
    default_port = 443 if parts.scheme == "https" else 80
    netloc = f"{host}:{port}" if port is not None and port != default_port else host
    # Keep meaningful query parameters, including the order of repeated values.
    tracking = {"fbclid", "gclid", "msclkid"}
    query = sorted(((key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
                    if key.lower() not in tracking and not key.lower().startswith("utm_")), key=lambda item: item[0])
    canonical = urlunsplit((parts.scheme, netloc, parts.path or "/", urlencode(query), ""))
    return "url", sha256(canonical.encode()).hexdigest()
