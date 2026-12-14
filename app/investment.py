"""Reviewed lookups for investment incentives and activity classifications."""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from .models import FacilitationPackage
from .tax_answers import ReviewedAnswer

_LAW = ("law", 72, 2017)
_REGULATIONS = ("decree", 2310, 2017)
_CLASSIFICATIONS = ("decree", 104, 2022)
_INSTRUMENTS = {_LAW, _REGULATIONS, _CLASSIFICATIONS}
_ROOT = "https://www.eta.gov.eg/sites/default/files/2024-10/"


def _entry(topic, instrument, page, effective, title_ar, title_en, ar, en, excerpt):
    kind, number, year = instrument
    source_id = f"eta-{kind}-no-{number}-of-{year}"
    prefix = "law" if kind == "law" else "qarar"
    url = f"{_ROOT}{prefix}-{number}-{year}.pdf#page={page}"
    return ReviewedAnswer(topic, source_id, url, title_ar, title_en, effective, ar, en, (excerpt,), ())


_RATES = _entry(
    "investment-sector-rates", _LAW, 12, date(2017, 6, 1),
    "المادة 11 من قانون الاستثمار 72 لسنة 2017", "Article 11 of Investment Law 72/2017",
    "تحدد المادة 11 حافزًا يُخصم من صافي الأرباح الخاضعة للضريبة، يعادل 50% من التكاليف الاستثمارية للقطاع (أ) و30% للمشروعات المؤهلة في القطاع (ب) [1]. ويُراجع النطاق الجغرافي في اللائحة وجداول الأنشطة والقرارات اللاحقة بحسب موقع المشروع ونشاطه.",
    "Article 11 sets a deduction from net taxable profits equal to 50% of investment costs for Sector A and 30% for eligible Sector B projects [1]. Check the geography in the regulations, the activity tables and later decisions for the project's location and activity.",
    "50% من التكاليف الاستثمارية للقطاع (أ)، و30%",
)
_LIMITS = _entry(
    "investment-sector-limits", _LAW, 13, date(2017, 6, 1),
    "حدود حافز المادة 11 من قانون الاستثمار", "Article 11 investment incentive limits",
    "تحدد المادة 11 سقف الحافز بـ80% من رأس المال المدفوع حتى بدء مزاولة النشاط. ولا تزيد مدة الخصم على سبع سنوات من بدء مزاولة النشاط [1].",
    "Article 11 caps the incentive at 80% of paid-up capital up to commencement of operations and limits the deduction period to seven years from commencement [1].",
    "لا تزيد مدة الخصم على سبع سنوات من تاريخ بدء مزاولة النشاط",
)
_GEOGRAPHY = _entry(
    "investment-sector-geography", _REGULATIONS, 21, date(2017, 10, 29),
    "المادة 10 من اللائحة التنفيذية لقانون الاستثمار", "Article 10 of the Investment Law Executive Regulations",
    "تحدد المادة 10 من اللائحة النطاق الجغرافي لتطبيق حافز المادة 11. ويشمل القطاع (أ) المنطقة الاقتصادية لقناة السويس والمنطقة الاقتصادية للمثلث الذهبي والمناطق الأخرى الأكثر احتياجًا للتنمية التي يحددها مجلس الوزراء [1].",
    "Article 10 of the regulations defines the geographical scope for Article 11. Sector A includes the Suez Canal Economic Zone, the Golden Triangle Economic Zone and other areas most in need of development designated by the Cabinet [1].",
    "القطاع (أ) يشمل المنطقة الاقتصادية لقناة السويس",
)
_GEOGRAPHY_B = _entry(
    "investment-sector-b-geography", _REGULATIONS, 22, date(2017, 10, 29),
    "المادة 10 من اللائحة التنفيذية، النطاق الجغرافي للقطاع (ب)",
    "Executive Regulations Article 10, Sector B geography",
    "تشمل المادة 10 في نطاق القطاع (ب) باقي أنحاء الجمهورية في المناطق التي تتوافر فيها مقومات التنمية [1].",
    "Article 10 places the remaining areas of Egypt with the conditions for development in Sector B [1].",
    "يشمل باقي أنحاء الجمهورية في المناطق التي تتمتع بتوافر مقومات التنمية",
)

_DATE = date(2022, 1, 5)
_TABLES = {}
for sector, table, page in (("A", 1, 3), ("B", 2, 8)):
    ar_sector = "أ" if sector == "A" else "ب"
    _TABLES[sector] = _entry(
        f"investment-activity-table-{sector.lower()}", _CLASSIFICATIONS, page, _DATE,
        f"القرار 104 لسنة 2022 — جدول {table} للقطاع ({ar_sector})",
        f"Decree 104/2022 — Table {table} for Sector {sector}",
        f"يبدأ جدول {table} للقطاع ({ar_sector}) في الصفحة {page} من القرار 104 لسنة 2022 [1]. ويربط قانون الاستثمار هذا التصنيف الجغرافي بحافز المادة 11 [2].",
        f"Table {table} for Sector {sector} starts on page {page} of Decree 104/2022 [1]. Article 11 of the Investment Law links the geographical classification to the incentive [2].",
        f"جدول {table} للقطاع ({ar_sector})، قطاع الصناعة",
    )

_DATE_PROCESSING = {}
for sector, table, page, rate in (("A", 1, 3, 50), ("B", 2, 9, 30)):
    ar_sector = "أ" if sector == "A" else "ب"
    _DATE_PROCESSING[sector] = _entry(
        f"investment-date-processing-{sector.lower()}", _CLASSIFICATIONS, page, _DATE,
        f"القرار 104 لسنة 2022 — الصناعات الغذائية في القطاع ({ar_sector})",
        f"Decree 104/2022 — Food industries in Sector {sector}",
        f"يدرج جدول {table} التمور ضمن الصناعات الغذائية والحاصلات الزراعية في القطاع ({ar_sector}) [1]. وتحدد المادة 11 خصمًا يعادل {rate}% من التكاليف الاستثمارية للمشروع المؤهل في هذا القطاع [2]. ويتوقف الاستحقاق على الموقع وباقي الشروط والتعديلات اللاحقة.",
        f"Table {table} lists dates under food industries and agricultural crops in Sector {sector} [1]. Article 11 provides a deduction equal to {rate}% of investment costs for a qualifying project in that sector [2]. Eligibility also depends on location, other conditions and subsequent changes.",
        "التمور مدرجة ضمن الصناعات الغذائية والحاصلات الزراعية",
    )

_SCOPE = re.compile(r"\b(?:investment (?:law|incentives?|tax)|(?:tax|special) investment incentives?|"
                    r"قانون الاستثمار|حوافز الاستثمار|الحوافز الاستثماريه|القطاعين)\b")
_SECTOR_A = re.compile(r"\b(?:sector a|(?:ال|لل)قطاع ا|جدول 1|table 1)\b")
_SECTOR_B = re.compile(r"\b(?:sector b|(?:ال|لل)قطاع ب|جدول 2|table 2)\b")
_GEOGRAPHICAL = re.compile(r"\b(?:geograph\w*|suez canal economic zone|golden triangle|النطاق الجغرافي|"
                           r"المناطق الجغرافيه|منطقه قناه السويس|المثلث الذهبي)\b")


def investment_answer(key: str, instruments: frozenset[tuple[str, int, int]], today: date) -> ReviewedAnswer | None:
    if instruments - _INSTRUMENTS or not (instruments or _SCOPE.search(key)):
        return None
    if re.search(r"\b(?:11 (?:bis|مكرر\w*)|cash incentive|الحافز النقدي)\b", key):
        return None
    sectors = [sector for sector, pattern in (("A", _SECTOR_A), ("B", _SECTOR_B)) if pattern.search(key)]
    if len(sectors) == 1 and re.search(r"\b(?:dates|date processing|التمور|تصنيع التمور)\b", key):
        entry = replace(_DATE_PROCESSING[sectors[0]], supporting_sources=(_RATES,))
    elif len(sectors) == 1 and (_CLASSIFICATIONS in instruments or re.search(r"\b(?:table|جدول|subsectors|القطاعات الفرعيه)\b", key)):
        entry = replace(_TABLES[sectors[0]], supporting_sources=(_RATES,))
    elif ((_REGULATIONS in instruments and re.search(r"\b(?:article 10|الماده 10)\b", key))
          or _GEOGRAPHICAL.search(key)):
        entry = _GEOGRAPHY_B if sectors == ["B"] else _GEOGRAPHY
        if entry is _GEOGRAPHY and _TABLES["A"].applies(today):
            entry = replace(entry, supporting_sources=(_TABLES["A"],))
    elif re.search(r"\b(?:paid up capital|seven years|cap|maximum|السقف|الحد الاقصي|راس المال المدفوع|مده الخصم)\b", key):
        entry = _LIMITS
    elif _CLASSIFICATIONS not in instruments and re.search(r"\b(?:article 11(?! bis)|الماده 11(?! مكرر)|"
                                                             r"deduction|50|30|نسبه الحافز|خصم)\b", key):
        entry = _RATES
    else:
        return None
    return entry if entry.applies(today) else None


def reviewed_investment_answers(today: date) -> tuple[ReviewedAnswer, ...]:
    geography = replace(_GEOGRAPHY, supporting_sources=(_TABLES["A"],)) if _TABLES["A"].applies(today) else _GEOGRAPHY
    limits = replace(_LIMITS, questions=(
        "أقصى خصم للحافز الاستثماري من رأس المال المدفوع ولمدة قد إيه؟",
        "الحافز بتاع الاستثمار ليه سقف من رأس المال وبيفضل لحد كام سنة؟",
        "How long does the investment deduction run and what percentage of paid-up capital caps it?",
    ))
    activity_answers = tuple(replace(entry, supporting_sources=(_RATES,))
                             for entry in (*_TABLES.values(), *_DATE_PROCESSING.values()))
    return (_RATES, limits, geography, _GEOGRAPHY_B, *activity_answers)


def matches_investment_source(entry: ReviewedAnswer, package: FacilitationPackage | None) -> bool:
    return bool(package and package.source == "official" and package.source_url == entry.url.partition("#")[0]
                and all(excerpt in package.details_ar for excerpt in entry.excerpts))
