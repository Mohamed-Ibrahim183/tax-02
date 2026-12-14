"""OCR for scanned PDFs and images (Arabic + English).

* Images (.png .jpg .jpeg .webp .tif .tiff .bmp) are OCR'd with Tesseract (lang "ara+eng").
* PDFs: the text layer is extracted first with pypdf; when it is empty or shorter than
  OCR_MIN_CHARS (default 25) characters - i.e. an image-only / scanned PDF - pages are
  rendered to images with poppler's pdftoppm (via pdf2image) and OCR'd.

System requirements (Debian/Ubuntu): apt-get install tesseract-ocr tesseract-ocr-ara poppler-utils
Python: pytesseract, pdf2image, Pillow (requirements.txt).
Arabic text-layer PDFs often contain "presentation form" glyphs; they are NFKC-normalized.
"""
from __future__ import annotations

import io
import os
import shutil
import unicodedata

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp")
OCR_LANG = os.environ.get("OCR_LANG", "ara+eng")
OCR_MIN_CHARS = int(os.environ.get("OCR_MIN_CHARS", "25"))
OCR_MAX_PAGES = int(os.environ.get("OCR_MAX_PAGES", "15"))
OCR_DPI = int(os.environ.get("OCR_DPI", "200"))


class OCRUnavailable(RuntimeError):
    """Tesseract / pytesseract / poppler missing (maps to HTTP 501 with setup instructions)."""


class ExtractionError(RuntimeError):
    """The file could not be read at all (maps to HTTP 422)."""


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    out, blank = [], False
    for line in lines:
        if line:
            out.append(line)
            blank = False
        elif not blank:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def tesseract_languages() -> list[str]:
    try:
        import pytesseract

        return sorted(pytesseract.get_languages(config=""))
    except Exception:
        return []


def status() -> dict:
    langs = tesseract_languages()
    have = set(langs)
    wanted = OCR_LANG.split("+")
    return {"available": bool(shutil.which("tesseract")) and all(l in have for l in wanted),
            "tesseract": shutil.which("tesseract"), "languages": langs, "ocr_lang": OCR_LANG,
            "pdftoppm": shutil.which("pdftoppm"), "scanned_pdf": bool(shutil.which("pdftoppm"))}


def is_available() -> bool:
    return status()["available"]


def _lang() -> str:
    have = set(tesseract_languages())
    usable = [l for l in OCR_LANG.split("+") if l in have]
    if not usable:
        raise OCRUnavailable("Tesseract OCR with Arabic/English data is not installed. Install it with: "
                             "apt-get install tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng poppler-utils")
    return "+".join(usable)


def ocr_pil_image(img) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise OCRUnavailable("pip install pytesseract pdf2image Pillow") from exc
    lang = _lang()
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    return pytesseract.image_to_string(img, lang=lang, config="--psm 3")


def ocr_image_bytes(data: bytes) -> str:
    try:
        from PIL import Image
    except ImportError as exc:
        raise OCRUnavailable("pip install Pillow") from exc
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise ExtractionError("Could not read the image: %s" % exc) from exc
    return normalize_text(ocr_pil_image(img))


def pdf_text_layer(data: bytes) -> tuple[str, int]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ExtractionError("PDF support needs 'pip install pypdf'") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        return normalize_text("\n".join((page.extract_text() or "") for page in reader.pages)), len(reader.pages)
    except Exception as exc:
        raise ExtractionError("Could not read the PDF: %s" % exc) from exc


def ocr_pdf_bytes(data: bytes, max_pages: int | None = None, dpi: int | None = None) -> str:
    if not shutil.which("pdftoppm"):
        raise OCRUnavailable("Scanned-PDF OCR needs poppler-utils (pdftoppm): apt-get install poppler-utils")
    try:
        from pdf2image import convert_from_bytes
    except ImportError as exc:
        raise OCRUnavailable("pip install pdf2image") from exc
    _lang()  # fail early with a clear message
    pages = convert_from_bytes(data, dpi=dpi or OCR_DPI, first_page=1, last_page=max_pages or OCR_MAX_PAGES)
    return normalize_text("\n\n".join(ocr_pil_image(p) for p in pages))


def extract_pdf(data: bytes, min_chars: int | None = None, max_pages: int | None = None) -> tuple[str, str]:
    """Return (text, method) where method is "text-layer" or "ocr"."""
    text, method, _ = extract_pdf_source(data, min_chars, max_pages)
    return text, method


def extract_pdf_source(data: bytes, min_chars: int | None = None,
                       max_pages: int | None = None) -> tuple[str, str, int]:
    text, pages = pdf_text_layer(data)
    if len(text.replace("\n", "").strip()) >= (OCR_MIN_CHARS if min_chars is None else min_chars):
        return text, "text-layer", pages
    try:
        return ocr_pdf_bytes(data, max_pages=max_pages), "ocr", pages
    except OCRUnavailable:
        if text:
            return text, "text-layer", pages
        return "", "text-layer (ocr-unavailable)", pages


def extract_document(filename: str, data: bytes) -> tuple[str, str]:
    """Extract text from an uploaded .txt / .pdf / image. Returns (text, method)."""
    name = (filename or "").lower()
    if name.endswith(".txt"):
        for enc in ("utf-8-sig", "utf-16", "cp1256"):
            try:
                return data.decode(enc), "plain-text"
            except (UnicodeDecodeError, UnicodeError):
                continue
        return data.decode("utf-8", errors="replace"), "plain-text"
    if name.endswith(".pdf"):
        return extract_pdf(data)
    if name.endswith(IMAGE_EXTENSIONS):
        return ocr_image_bytes(data), "ocr"
    raise ValueError("unsupported")
