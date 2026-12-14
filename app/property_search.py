"""Match specific built-property questions to official search sources."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlsplit

from .models import FacilitationPackage
from .tax_answers import ANNUAL_PROPERTY, question_key

_OTHER_TAX = re.compile(
    r"\b(?:vat|income tax|rental income|property transfer|property sale|capital gains|simplified (?:tax|regime)|"
    r"(?:ضريبه )?التصرفات العقاريه|بيع (?:العقار|الشقه)|دخل الايجار|ايراد(?:ات)? الايجار|الثروه العقاريه|"
    r"القيمه المضافه|ضريبه الدخل|(?:[وبل]?ال|لل)?نظام (?:الضريبي )?المبسط)\b"
)
_ANNUAL_TERMS = re.compile(
    r"\b(?:annual (?:property|real estate|building) tax|property tax|built property|"
    r"(?:ال)?عوايد|(?:ال)?عوائد|(?:ال)?ضرايب العقاريه|(?:ال)?ضرائب العقاريه|(?:ال)?ضريبه العقاريه)\b"
)
_FILING = re.compile(r"\b(?:filing|file|declarations?|returns?|(?:ال)?اقرار(?:ات)?|تقديم)\b")
_DEADLINE = re.compile(
    r"\b(?:deadlines?|extensions?|extended|due date|last day|(?:ال)?مد|تمديد|اخر (?:ميعاد|موعد)|"
    r"اخر يوم|امتي|لحد امتي)\b"
)
_DISPUTE = re.compile(r"\b(?:settlement|appeals?|disputes?|تصالح|طعن|منازعات)\b")
_EXEMPTION = re.compile(r"\b(?:exempt(?:ion|ions)?|tax free|معف(?:ي|اه|يه)|(?:ال)?اعفاء(?:ات)?)\b")
_HOME = re.compile(
    r"\b(?:main (?:home|residence)|primary (?:home|residence)|principal (?:home|residence)|"
    r"own(?:er)?|live in|سكن (?:رئيسي|خاص)|(?:ال)?سكن الرئيسي|ساكن|شقتي)\b"
)
_FORM = re.compile(
    r"\b(?:forms?|declarations?|downloads?|which return|(?:ال)?نموذج|(?:ال)?استماره|"
    r"انهي اقرار|انزل|تحميل|فين (?:ال)?اقرار)\b"
)
_RESIDENTIAL = re.compile(
    r"\b(?:residential (?:flats?|apartments?|units?|buildings?)|apartment buildings?|"
    r"(?:عماره|وحده|شقه|عمارات) سكنيه|عماره سكن|شقه سكن)\b"
)
_STANDALONE = re.compile(r"\b(?:standalone|stand alone|independent|مستقل(?:ه)?)\b")
_UNIT = re.compile(
    r"\b(?:buildings?|premises|properties|property|units?|(?:[بل]?(?:ال)?|لل)(?:مبني|عقار|وحده|محل|منشاه))\b"
)
_FORM_TYPES = (
    (re.compile(r"\b(?:commercial|administrative|تجاري(?:ه)?|اداري(?:ه)?)\b"), "Commercial.pdf"),
    (re.compile(r"\b(?:industrial|factories|factory|صناعي(?:ه)?|مصنع)\b"), "Industrial.pdf"),
    (re.compile(r"\b(?:tourism|hotel|tourist|سياحي(?:ه)?|فندق)\b"), "Tourism.pdf"),
    (re.compile(r"\b(?:petroleum|بترولي(?:ه)?)\b"), "Petroleum.pdf"),
)
MOF_GUIDE = {"ar": "/ar/media/learn-more/news-2", "en": "/en/media/learn-more/news-2"}
MOF_EXTENSION = {
    "ar": "/ar/media/ministry-news/wzyr-almalyt-fa-astjabt-sryet-llkhbrae-walielamyyn-walmwatnyn-"
          "md-ftrt-tqdym-iqrarat-aldrayb-aleqaryt-hta-nhayt-dysmbr-2026-llastfadt-mn-altshylat-walhwafz-aljdydt",
    "en": "/en/media/ministry-news/finance-minister-responds-swiftly-to-experts-media-professionals-and-citizens-"
          "real-estate-tax-return-filing-deadline-extended-until-end-december-2026-to-benefit-from-new-facilitations-and-incentives",
}


def property_source(query: str, language: str) -> tuple[str, str] | None:
    text = question_key(query)
    if _OTHER_TAX.search(text):
        return None
    annual = ANNUAL_PROPERTY.search(text) or _ANNUAL_TERMS.search(text)
    if annual and _FILING.search(text) and _DEADLINE.search(text) and not _DISPUTE.search(text):
        # The extension applies to the 2026 filing period. Leave other named years to hybrid search.
        years = set(re.findall(r"\b20\d{2}\b", text))
        if years == {"2026"} or (not years and date.today().year == 2026):
            return "mof.gov.eg", MOF_EXTENSION[language]
    if annual and _HOME.search(text) and _EXEMPTION.search(text):
        return "mof.gov.eg", MOF_GUIDE[language]
    if not _FORM.search(text):
        return None
    standalone = _STANDALONE.search(text) and _UNIT.search(text)
    if annual or standalone:
        for pattern, filename in _FORM_TYPES:
            if pattern.search(text) and (standalone or not _RESIDENTIAL.search(text)):
                return "rta.gov.eg", "/sites/default/files/2022-03/" + filename
    if _RESIDENTIAL.search(text):
        return "rta.gov.eg", "/sites/default/files/2022-03/Residential.pdf"
    return None


def matches_property_source(pkg: FacilitationPackage, source: tuple[str, str]) -> bool:
    url = urlsplit(pkg.source_url)
    return (pkg.source == "official" and pkg.category == "real_estate_tax" and url.scheme == "https"
            and (url.hostname.removeprefix("www.") if url.hostname else "", url.path) == source)
