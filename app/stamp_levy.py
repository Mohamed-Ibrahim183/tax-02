"""Reviewed stamp tax and development levy provisions."""
from __future__ import annotations

import re
from datetime import date

from .models import FacilitationPackage
from .tax_answers import ReviewedAnswer, question_key

_STAMP = ("law", 111, 1980)
_STAMP_AMENDMENT = ("law", 153, 2026)
_LEVY = ("law", 147, 1984)
_LEVY_AMENDMENT = ("law", 148, 2026)
_FROM_2026 = date(2026, 7, 29)

_STAMP_RATES = ReviewedAnswer(
    "stamp-tax-listed-securities", "eta-law-no-153-of-2026",
    "https://eta.gov.eg/sites/default/files/2026-08/law.no_.153.of_.2026.pdf#page=1",
    "المادة 83 مكررًا من قانون ضريبة الدمغة بصيغة القانون 153 لسنة 2026",
    "Stamp Tax Law Article 83 bis as amended by Law 153/2026", _FROM_2026,
    "من 29 يوليو 2026، تُحسب ضريبة الدمغة على إجمالي بيع الأوراق المالية المقيدة بالبورصة المصرية دون خصم التكاليف. يتحمل كل من البائع والمشتري 0.5 في الألف، أو 0.25 في الألف لكل طرف لعمليات الشراء والبيع في اليوم نفسه. يستثني النص وثائق الاستثمار المقيدة وعمليات الشركات المرخص لها بمزاولة نشاط صانع السوق المعتمد [1].",
    "From 29 July 2026, stamp tax applies to gross sales of securities listed on the Egyptian Exchange, without deducting costs. The seller and buyer each pay 0.5 per thousand, or 0.25 per thousand each for same-day buy-and-sell trades. The provision excludes listed investment certificates and transactions by companies licensed to act as approved market makers [1].",
    ("و (٠,٢٥) فى الألف", "عدا وثائق الاستثمار المقيدة بالبورصة"), (),
)
_STAMP_TYPES = ReviewedAnswer(
    "stamp-tax-types", "eta-law-no-111-of-1980",
    "https://www.eta.gov.eg/sites/default/files/2026-05/law.no_.111.of_.1981.pdf#page=2",
    "المادتان 1 و2 من قانون ضريبة الدمغة المرافق للقانون 111 لسنة 1980",
    "Articles 1 and 2 of the Stamp Tax Law annexed to Law 111/1980", date(1980, 6, 1),
    "يفرض قانون ضريبة الدمغة رقم 111 لسنة 1980 الضريبة على الأوعية التي تحددها المادة 1، ومنها المحررات والمطبوعات والمعاملات. وتصنفها المادة 2 إلى ضريبة دمغة نوعية وضريبة دمغة نسبية [1].",
    "Under Stamp Tax Law No. 111 of 1980, Article 1 sets out what is subject to the tax, including documents, printed matter and transactions. Article 2 divides the tax into fixed and proportional stamp tax [1].",
    (
        "تفرض ضريبة دمغة على المحررات والمطبوعات والمعاملات",
        "ضريبة الدمغة نوعان: (أ) ضريبة دمغة نوعية. (ب) ضريبة دمغة نسبية.",
    ),
    tuple(map(question_key, (
        "ضريبة الدمغة", "قانون ضريبة الدمغة", "تفاصيل قانون ضريبة الدمغة",
        "قولي تفاصيل قانون ضريبة الدمغة", "قول لي تفاصيل قانون ضريبة الدمغة",
        "اشرح قانون ضريبة الدمغة", "ما هي ضريبة الدمغة", "قانون ضريبة الدمغة رقم 111 لسنة 1980",
        "stamp tax", "stamp duty", "stamp tax law", "stamp duty law",
        "what is stamp tax", "what is stamp duty", "explain the stamp duty law",
    ))),
    plain_ar="ببساطة، فيه أوراق ومطبوعات ومعاملات معينة عليها ضريبة اسمها ضريبة الدمغة. "
             "القانون بيحدد نوعين منها، دمغة نوعية ودمغة نسبية [1].",
    plain_en="Stamp duty is a tax on certain documents, printed items and transactions. "
             "The law has two types of stamp duty, fixed and proportional [1].",
)
_LEVY_ESTABLISHMENT = ReviewedAnswer(
    "development-levy-establishment", "eta-law-no-147-of-1984",
    "https://www.eta.gov.eg/sites/default/files/2026-05/law.no_.147.of_.1984.pdf#page=1",
    "المادة الأولى من قانون رسم تنمية الموارد المالية للدولة رقم 147 لسنة 1984",
    "Article 1 of State Financial Resources Development Levy Law 147/1984", date(1984, 10, 5),
    "أنشأت المادة الأولى رسم تنمية الموارد المالية للدولة وحددت الأوعية التي يفرض عليها. وتعرض صفحة المصدر النص عند صدوره [1].",
    "Article 1 established the State Financial Resources Development Levy and specified the items subject to it. The cited page shows the provision as enacted [1].",
    ("يفرض رسم يسمى رسم تنمية الموارد المالية للدولة",), (),
)
_DEPARTURE = ReviewedAnswer(
    "development-levy-departure", "eta-law-no-148-of-2026",
    "https://eta.gov.eg/sites/default/files/2026-08/law.no_.148.of_.2026.pdf#page=1",
    "المادة الأولى، البند 5، من قانون رسم التنمية بصيغة القانون 148 لسنة 2026",
    "Development Levy Law Article 1(5) as amended by Law 148/2026", _FROM_2026,
    "من 29 يوليو 2026، رسم مغادرة أراضي الجمهورية 100 جنيه. يستثني النص سائقي سيارات النقل العمومي للركاب والبضائع، مصريين وأجانب، الذين يعملون على خطوط أو شاحنات تعتاد عبور الحدود المصرية [1].",
    "From 29 July 2026, the departure levy is EGP 100. The provision exempts Egyptian and foreign drivers of public passenger or goods transport working on routes or trucks that regularly cross Egypt’s borders [1].",
    ("١٠٠ جنيه عند مغادرة أراضى الجمهورية",), (),
)
_CEMENT = ReviewedAnswer(
    "development-levy-cement", "eta-law-no-148-of-2026",
    "https://eta.gov.eg/sites/default/files/2026-08/law.no_.148.of_.2026.pdf#page=1",
    "المادة الأولى، البند 19، من قانون رسم التنمية بصيغة القانون 148 لسنة 2026",
    "Development Levy Law Article 1(19) as amended by Law 148/2026", _FROM_2026,
    "من 29 يوليو 2026، يفرض رسم 35 جنيهًا عن كل طن أسمنت يُنتج، بجميع أنواعه. تلتزم المصانع بتوريد الرسم إلى مصلحة الضرائب المصرية عما تنتجه [1].",
    "From 29 July 2026, the levy is EGP 35 per tonne of cement produced, covering all types of cement. Factories remit the levy on their production to the Egyptian Tax Authority [1].",
    ("عن كل طن أسمنت يتم إنتاجه",), (),
)

REVIEWED_STAMP_LEVY_ANSWERS = (_STAMP_TYPES, _STAMP_RATES, _LEVY_ESTABLISHMENT, _DEPARTURE, _CEMENT)


_STAMP_SCOPE = re.compile(r"\b(?:stamp (?:tax|duty)|[بل]?ضريبه الدمغه|دمغه)\b")
_STAMP_OVERVIEW = re.compile(
    r"(?:(?:could|can) you give me an? )?(?:an? )?overview of (?:egypt s |the )?stamp (?:tax|duty)(?: law)?"
    r"|ما المقصود بضريبه الدمغه(?: وما انواعها)?(?: وفق القانون)?"
    r"|(?:ايه|ما هي|ما) تفاصيل (?:قانون )?ضريبه الدمغه",
)
_STAMP_LEASE = re.compile(r"\b(?:lease (?:agreement|contract)|rental (?:agreement|contract)|عقد (?:ال)?ايجار)\b")
_LEVY_SCOPE = re.compile(r"\b(?:development levy|development fee|رسم (?:تنميه الموارد الماليه|التنميه))\b")
_HISTORICAL = re.compile(
    r"\b(?:historical|original|previous|prior|before|as enacted|الاصلي|القديم|قبل|"
    r"january|february|march|april|may|june|يناير|فبراير|مارس|ابريل|مايو|يونيو)\b",
)


def stamp_levy_answer(key: str, instruments: frozenset[tuple[str, int, int]], today: date) -> ReviewedAnswer | None:
    if not instruments - {_STAMP, _STAMP_AMENDMENT} and (instruments or _STAMP_SCOPE.search(key)):
        if (instruments != {_STAMP_AMENDMENT} and (
            key in _STAMP_TYPES.questions or _STAMP_OVERVIEW.fullmatch(key)
            or re.search(r"\b(?:article (?:1|2)|الماده (?:1|2)|types of stamp|انواع ضريبه الدمغه)\b", key)
        )):
            return _STAMP_TYPES if _STAMP_TYPES.applies(today) else None
        if not _STAMP_LEASE.search(key) and re.search(
            r"\b(?:83 (?:bis|مكرر\w*)|securities|stock exchange|shares|الاوراق الماليه|البورصه|الاسهم)\b", key,
        ):
            provision = _STAMP_RATES
        else:
            return None
    elif not instruments - {_LEVY, _LEVY_AMENDMENT} and (instruments or _LEVY_SCOPE.search(key)):
        departure = re.search(
            r"\b(?:departure|(?:leaving|departing) egypt|مغادره|اسافر بره مصر|(?:item|clause|بند|البند) 5)\b", key,
        )
        cement = re.search(r"\b(?:cement|الاسمنت|اسمنت|(?:item|clause|بند|البند) 19)\b", key)
        if (not departure and not cement and _LEVY in instruments and _LEVY_AMENDMENT not in instruments
                and re.search(r"\b(?:article 1|first article|الماده (?:1|الاولي)|اول ماده)\b", key)):
            return _LEVY_ESTABLISHMENT if _LEVY_ESTABLISHMENT.applies(today) else None
        if bool(departure) == bool(cement):
            return None
        provision = _DEPARTURE if departure else _CEMENT
    else:
        return None
    years = {int(year) for year in re.findall(r"\b(?:19\d\d|20\d\d)\b", key)}
    if _HISTORICAL.search(key) or years - {2026, *(year for _, _, year in instruments)}:
        return None
    return provision if provision.applies(today) else None


def matches_stamp_levy_source(entry: ReviewedAnswer, package: FacilitationPackage | None) -> bool:
    return bool(package and package.source == "official" and entry.url.partition("#")[0] == package.source_url
                and all(excerpt in package.details_ar for excerpt in entry.excerpts))
