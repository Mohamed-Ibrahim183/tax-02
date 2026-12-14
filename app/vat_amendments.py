"""Reviewed, page-specific lookups for the VAT amendment chain."""
from __future__ import annotations

import re
from datetime import date

from .models import FacilitationPackage
from .tax_answers import ReviewedAnswer

VAT = ("law", 67, 2016)
REGULATIONS = ("decree", 66, 2017)
STAMP = ("law", 111, 1980)
LAW_3 = ("law", 3, 2022)
DECREE_24 = ("decree", 24, 2023)


def _provision(instrument, page, key, effective, ar, en, excerpt):
    kind, number, year = instrument
    source = f"eta-{kind}-no-{number}-of-{year}"
    url = f"https://www.eta.gov.eg/sites/default/files/2024-03/vat-law_no.{number}-{year}.pdf#page={page}"
    return ReviewedAnswer(
        f"vat-{key}", source, url,
        f"{'القانون' if kind == 'law' else 'قرار وزير المالية'} {number} لسنة {year}",
        f"{'Law' if kind == 'law' else 'Minister of Finance Decree'} {number}/{year}",
        effective, ar + " [1].", en + " [1].", (excerpt,), (),
    )


_ADVERTISING = _provision(
    LAW_3, 11, "advertising-services", date(2022, 1, 27),
    "أخضعت المادة الخامسة من القانون 3 لسنة 2022 الخدمات الإعلانية لضريبة القيمة المضافة بنسبة 14%، وألغت المادتين 60 و64 من قانون ضريبة الدمغة 111 لسنة 1980",
    "Article Five of Law 3/2022 subjected advertising services to 14% VAT and repealed Articles 60 and 64 of Stamp Tax Law 111/1980",
    "تخضع الخدمات الإعلانية لضريبة القيمة المضافة بسعر (14%)، وتلغى المادتان (60)، (64)",
)
_SUPPLIERS = _provision(
    LAW_3, 2, "simplified-supplier-registration", date(2022, 1, 27),
    "تنص المادة 17 من قانون القيمة المضافة بصيغة القانون 3 لسنة 2022 على التسجيل بموجب نظام الموردين المبسط لغير المقيم وغير المسجل الذي يبيع سلعًا أو يقدم خدمات خاضعة للضريبة لشخص غير مسجل داخل مصر، دون منشأة دائمة فيها",
    "Article 17 of the VAT Law, as amended by Law 3/2022, requires a nonresident supplier who is unregistered and has no permanent establishment in Egypt to use simplified supplier registration when selling taxable goods or services to an unregistered customer in Egypt",
    "التقدم بطلب للتسجيل بموجب نظام تسجيل الموردين المبسط الذي تحدده اللائحة التنفيذية",
)
_IMPORTED_SERVICES = _provision(
    DECREE_24, 3, "imported-services", date(2023, 1, 12),
    "توضح المادة 7، البند 4، من اللائحة المعدلة بالقرار 24 لسنة 2023 أن الاستفادة من الخدمة في مصر قد تتحقق حتى عند تقديمها إلكترونيًا من غير مقيم، أو عند تقديمها من خارج مصر بواسطة شخص مقيم",
    "Article 7(4) of the regulations as amended by Decree 24/2023 explains that a service can be used in Egypt even where a nonresident provides it electronically or an Egyptian resident provides it from outside Egypt",
    "من خلال الوسائل الإلكترونية أو غيرها من الوسائل",
)
_HISTORICAL = {
    ("law", 177, 2023): (r"\b(?:e liquids?|electronic liquid|السائل الالكتروني|سائل الفيب|مسلسل 14)\b", _provision(
        ("law", 177, 2023), 3, "e-liquid-2023", date(2023, 11, 5),
        "في النص الصادر بالقانون 177 لسنة 2023، حدد المسلسل 14 ضريبة الجدول على السائل الإلكتروني بمبلغ 4 جنيهات لكل مليلتر، سواء احتوى على نيكوتين أم لا",
        "In Law 177/2023 as enacted, Schedule Item 14 set the tax on e-liquid at EGP 4 per millilitre, whether or not it contained nicotine",
        "4 جنيهات لكل مليلتر من السائل",
    )),
    ("law", 13, 2020): (r"\b(?:heated tobacco|e liquids?|electronic liquid|(?:ال|لل)تبغ المسخن|"
                       r"السائل الالكتروني|article 3|الماده (?:الثالثه|3))\b", _provision(
        ("law", 13, 2020), 3, "tobacco-2020", date(2020, 2, 25),
        "في النص التاريخي للمادة الثالثة من القانون 13 لسنة 2020، أضيف التبغ المسخن بمبلغ 1400 جنيه لكل كيلوجرام صافٍ، والسائل الإلكتروني بمبلغ جنيهين لكل مليلتر",
        "Article Three of Law 13/2020 added schedule entries for heated tobacco at EGP 1,400 per net kilogram and e-liquid at EGP 2 per millilitre. These are the historical rates in that law",
        "1400 جنيه على الكيلوجرام الصافي من التبغ",
    )),
    ("law", 208, 2017): (r"\b(?:tobacco|التبغ|article 1|الماده الاولي|الماده 1)\b", _provision(
        ("law", 208, 2017), 1, "tobacco-2017", date(2017, 11, 24),
        "في النص التاريخي للمادة الأولى من القانون 208 لسنة 2017، بلغت ضريبة الجدول على صنف التبغ الوارد بالمسلسل أولًا (1/أ/2) نسبة 75%، بحد أدنى 20 جنيهًا للكيلوجرام الصافي",
        "Article One of Law 208/2017 set the historical schedule tax for the tobacco category in Item First (1/A/2) at 75%, with a minimum of EGP 20 per net kilogram",
        "بحد أدنى 20 جنيهًا على الكيلوجرام الصافي",
    )),
    ("decree", 329, 2017): (r"\b(?:return|filing|april|article 16|الاقرار|اقرار|ابريل|الماده 16)\b", _provision(
        ("decree", 329, 2017), 1, "returns-2017", date(2017, 11, 13),
        "في النص التاريخي للفقرة الثانية من المادة 16 المعدلة بالقرار 329 لسنة 2017، يقدم إقرار أبريل وتؤدى الضريبة المستحقة بحلول 15 يونيو",
        "In the historical version of Article 16(2) amended by Decree 329/2017, the April return and payment were due by 15 June",
        "اليوم الخامس عشر من شهر يونية",
    )),
}
REVIEWED_VAT_ANSWERS = (_ADVERTISING, _SUPPLIERS, _IMPORTED_SERVICES, *(entry for _, entry in _HISTORICAL.values()))


_ADVERTISING_TERMS = re.compile(r"\b(?:advertis(?:ing|ements?)|(?:ال|وال)?اعلان(?:يه|ات)?|الدعايه)\b")
_TAX_TERMS = re.compile(r"\b(?:vat|value added tax|stamp (?:tax|duty)|(?:ال)?قيمه المضافه|الدمغه)\b")
_HISTORICAL_LOOKUP = re.compile(r"\b(?:before|prior to|pre 2022|قبل|سابقا)\b")


def vat_amendment_answer(
    key: str, instruments: frozenset[tuple[str, int, int]], today: date,
) -> ReviewedAnswer | None:
    years = {int(year) for year in re.findall(r"\b(?:19\d\d|20\d\d)\b", key)}
    for instrument in instruments & _HISTORICAL.keys():
        pattern, entry = _HISTORICAL[instrument]
        if instruments <= {instrument, VAT, REGULATIONS} and re.search(pattern, key):
            return entry if entry.applies(today) else None
    if _HISTORICAL_LOOKUP.search(key) or years - {today.year, *(year for _, _, year in instruments)}:
        return None
    if instruments <= {VAT, STAMP, LAW_3} and (
        (_ADVERTISING_TERMS.search(key) and (instruments or _TAX_TERMS.search(key)))
        or (LAW_3 in instruments and re.search(r"\b(?:article (?:5|five)|الماده (?:5|الخامسه))\b", key))
    ):
        entry = _ADVERTISING
    elif instruments and instruments <= {VAT, LAW_3} and re.search(
        r"\b(?:article 17|الماده (?:رقم )?17|simplified supplier registration|"
        r"تسجيل الموردين المبسط|التسجيل المبسط للموردين)\b", key,
    ):
        entry = _SUPPLIERS
    elif DECREE_24 in instruments and instruments <= {DECREE_24, REGULATIONS, VAT, LAW_3} and re.search(
        r"\b(?:imported services|article 7|الخدمات المستورده|الماده (?:رقم )?7|"
        r"الخدمه اللي (?:جايه|بتتقدم) من بره (?:و)?بتستخدم في مصر)\b", key,
    ):
        entry = _IMPORTED_SERVICES
    else:
        return None
    return entry if entry.applies(today) else None


def matches_vat_amendment_source(entry: ReviewedAnswer, package: FacilitationPackage | None) -> bool:
    return bool(package and package.source == "official" and entry.url.partition("#")[0] == package.source_url
                and all(excerpt in package.details_ar for excerpt in entry.excerpts))
