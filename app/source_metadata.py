"""Evidence-backed metadata suggestions for saved knowledge drafts."""
from __future__ import annotations

import json
import re
from datetime import date

from .llm_adapter import LLMAdapter, model_of
from .models import FacilitationPackage
from .privacy import mask_pii


_LANGUAGES = {"ar": re.compile(r"[\u0621-\u064a]"), "en": re.compile(r"[A-Za-z]")}
_ARABIC_MARKS = re.compile(r"[\u064b-\u065f\u0670]")
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_FIELDS = {"title_ar", "title_en", "source_reference_ar", "source_reference_en", "document_type", "effective_date", "expiry_date"}
_KINDS = {
    "law": r"\b(?:law|act|(?:ال)?قانون)\b", "decree": r"\b(?:decree|(?:ال)?قرار|(?:ال)?مرسوم)\b",
    "guide": r"\b(?:guide|guidance|(?:ال)?دليل)\b", "form": r"\b(?:form|(?:ال)?نموذج|استمارة)\b",
    "notice": r"\b(?:notice|circular|(?:ال)?منشور|(?:ال)?إخطار|تنويه)\b", "faq": r"\b(?:faq|frequently asked questions|الأسئلة الشائعة|أسئلة شائعة)\b",
}
_REFERENCES = {
    "en": re.compile(r"\b(?:ministerial\s+)?(?:decree|law|notice|circular|form)\s+(?:no\.?\s*|number\s*|#\s*)?\d+(?:\s+of\s+\d{4})?", re.I),
    "ar": re.compile(r"\b(?:(?:ال)?قرار|(?:ال)?قانون|(?:ال)?منشور|(?:ال)?نموذج)(?:\s+(?:وزاري|تنفيذي))?\s+رقم\s*\(?\d+\)?(?:\s+لسنة\s+\d{4})?"),
}
_DATE_LABEL = {
    "effective_date": r"effective(?:\s+date)?|takes? effect(?:\s+on)?|entered into force(?:\s+on)?|تاريخ السريان|يسري(?:\s+اعتبارا)?(?:\s+من)?|يعمل به(?:\s+اعتبارا)?(?:\s+من)?",
    "expiry_date": r"expir(?:y date|ation date|es)(?:\s+on)?|valid until|deadline(?:\s+is)?|تاريخ الانتهاء|ينتهي(?:\s+في)?|آخر موعد|ساري حتى",
}
_MONTHS = {
    **dict(zip("january february march april may june july august september october november december".split(), range(1, 13))),
    **dict(zip("يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split(), range(1, 13))),
    "ابريل": 4, "اغسطس": 8, "اكتوبر": 10,
}
_ISO = r"[0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}"
_NAMED = r"[0-9]{1,2}\s+(?:" + "|".join(_MONTHS) + r")\s+[0-9]{4}"
_NUMERIC = r"[0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{4}"
_DATE_MATCH = {field: re.compile(rf"(?<!\w)(?:{label})(?!\w)\s*(?:(?:on|from|في|من)\s+)?[:：\-]?\s*({_ISO}|{_NAMED}|{_NUMERIC})(?!\d)", re.I)
               for field, label in _DATE_LABEL.items()}


def _plain(text: str) -> str:
    return " ".join(text.split())


def _source_excerpts(pkg: FacilitationPackage) -> list[str]:
    bodies = dict.fromkeys([pkg.details_ar or pkg.summary_ar, pkg.details_en or pkg.summary_en])
    excerpts = []
    for body in bodies:
        # Keep both the opening and closing sections of long documents, where dates often appear.
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        selected = lines if len(lines) <= 18 else lines[:13] + lines[-5:]
        excerpts.extend(_plain(mask_pii(line).text[:420]) for line in selected)
    return list(dict.fromkeys(excerpt for excerpt in excerpts if excerpt))


def _document_kinds(excerpt: str) -> list[str]:
    return [kind for kind, pattern in _KINDS.items() if re.search(pattern, excerpt, re.I)]


def _date_value(raw: str) -> str | None:
    try:
        if " " in raw:
            day, month, year = raw.lower().split()
            return date(int(year), _MONTHS[month], int(day)).isoformat()
        first, middle, last = re.split(r"[-/]", raw)
        if len(first) == 4:
            return date(int(first), int(middle), int(last)).isoformat()
        if int(first) > 12:
            return date(int(last), int(middle), int(first)).isoformat()
    except ValueError:
        return None
    return None


def _labelled_dates(field: str, excerpt: str) -> set[str]:
    text = _ARABIC_MARKS.sub("", excerpt).translate(_DIGITS)
    return {value for match in _DATE_MATCH[field].finditer(text) if (value := _date_value(match[1]))}


def _supported(field: str, value: str, excerpt: str) -> bool:
    if field in _DATE_MATCH:
        return value in _labelled_dates(field, excerpt)
    if field == "document_type":
        return value in _document_kinds(excerpt)
    language = field[-2:]
    return (value in excerpt and len(excerpt) <= 420 and "[" not in value and len(value) <= (160 if field.startswith("title_") else 250)
            and bool(_LANGUAGES[language].search(value)) and (language != "en" or not _LANGUAGES["ar"].search(value)))


def _extractive_candidates(excerpts: list[str]) -> list[tuple[str, str, str]]:
    candidates = []
    for field in _DATE_MATCH:
        values = {value: excerpt for excerpt in excerpts for value in _labelled_dates(field, excerpt)}
        if len(values) == 1:
            value, excerpt = next(iter(values.items()))
            candidates.append((field, value, excerpt))
    for excerpt in excerpts[:8]:
        kinds = _document_kinds(excerpt)
        if len(kinds) == 1:
            candidates.append(("document_type", kinds[0], excerpt))
        for language, pattern in _REFERENCES.items():
            if match := pattern.search(excerpt):
                candidates.append(("source_reference_" + language, match[0], excerpt))
                if match.start() == 0 and len(excerpt) <= 150:
                    candidates.append(("title_" + language, excerpt, excerpt))
    return candidates


def suggest_metadata(pkg: FacilitationPackage, adapter: LLMAdapter) -> dict:
    excerpts = _source_excerpts(pkg)
    reply = adapter.suggest_source_metadata(excerpts) if excerpts else None
    suggestions = {}

    def accept(field: str, value: str, excerpt: str, method: str) -> None:
        if field not in _FIELDS or field in suggestions or not value or not excerpt:
            return
        if _plain(str(getattr(pkg, field) or "")) == value or not _supported(field, value, excerpt):
            return
        suggestions[field] = {"field": field, "value": value, "excerpt": excerpt, "method": method}

    if reply and len(reply) <= 20000:
        try:
            parsed = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip(), flags=re.I))
        except ValueError:
            parsed = {}
        items = parsed.get("suggestions") if isinstance(parsed, dict) else None
        for item in items[:20] if isinstance(items, list) else []:
            if not isinstance(item, dict) or not all(isinstance(item.get(key), str) for key in ("field", "value", "excerpt")):
                continue
            field, value, excerpt = (_plain(item[key]) for key in ("field", "value", "excerpt"))
            if any(excerpt in source for source in excerpts):
                accept(field, value, excerpt, "ai")
    for field, value, excerpt in _extractive_candidates(excerpts):
        accept(field, value, excerpt, "extractive")
    used_ai = any(item["method"] == "ai" for item in suggestions.values())
    return {"suggestions": list(suggestions.values()), "model": model_of(reply, adapter) if used_ai else None}
