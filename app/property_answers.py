"""Reviewed real estate tax replies and the official passages behind them."""
from __future__ import annotations

from dataclasses import replace
from datetime import date
from urllib.parse import urldefrag

from .models import FacilitationPackage
from .property_search import MOF_EXTENSION, MOF_GUIDE
from .tax_answers import ReviewedAnswer, _TRANSFER, question_key


def _mof_pair(entry: ReviewedAnswer, paths: dict[str, str], excerpt_en: str) -> tuple[ReviewedAnswer, ReviewedAnswer]:
    return (
        replace(entry, source_id=f"{entry.topic_id}-ar", url="https://mof.gov.eg" + paths["ar"]),
        replace(entry, source_id=f"{entry.topic_id}-en", url="https://mof.gov.eg" + paths["en"], excerpts=(excerpt_en,)),
    )


_EXEMPTION = _mof_pair(ReviewedAnswer(
    "real-estate-mof-guide", "", "",
    "وزارة المالية — دليل الضرائب العقارية، سؤال 2 عن إعفاء السكن الرئيسي",
    "Ministry of Finance property-tax guide, question 2 on the principal-residence exemption",
    None,
    "راجع السؤال التاني في دليل وزارة المالية. الدليل بيشرح شروط وحدود إعفاء وحدة واحدة بتستخدمها الأسرة كسكنها الرئيسي [1]. "
    "تقدر تسأل مأمورية الضرائب العقارية المختصة عن تقييم شقتك وهل الشروط بتنطبق عليها.",
    "See question 2 in the Ministry of Finance guide. It explains the conditions and limits of the exemption for one unit used as the family’s principal residence [1]. "
    "Ask your local Real Estate Tax Authority office to confirm your flat’s assessment and whether the conditions apply.",
    ("حد الإعفاء للسكن الخاص الرئيسي للأسرة",),
    ("I own and live in one flat in Cairo. Where do I check whether it is exempt from the annual tax on buildings?",
     "أنا ساكن في شقتي الوحيدة في القاهرة، أعرف منين لو معفاة من العوايد السنوية؟",
     "Where can I check whether my main home is exempt from annual property tax?",
     "أعرف منين لو سكني الرئيسي معفى من الضريبة العقارية؟"),
), MOF_GUIDE, "the exemption threshold for the family’s principal private residence")

_ANNUAL_ASSESSMENT = _mof_pair(ReviewedAnswer(
    "real-estate-mof-guide", "", "",
    "وزارة المالية — دليل الضرائب العقارية، سؤال 7 عن تقدير الضريبة",
    "Ministry of Finance property-tax guide, question 7 on annual assessment",
    date(2026, 10, 6),
    "لو قصدك الضريبة السنوية على العقار نفسه، المساحة لوحدها ما تكفيش لتحديد المبلغ. "
    "الحساب بيبدأ من القيمة الإيجارية السنوية اللي بتقدرها مصلحة الضرائب العقارية. الضريبة بتتحسب بنسبة ١٠٪ من وعاء الضريبة قبل حوافز السداد أو تقديم الإقرار [1]. "
    "هل معاك إخطار التقدير من المصلحة؟ لو معاك، اكتب القيمة الإيجارية السنوية المقدّرة أو مبلغ الضريبة السنوية الظاهر فيه، من غير بيانات شخصية.",
    "If you mean the annual tax on the property itself, the floor area alone is insufficient. "
    "The calculation starts with the annual rental value assessed by the Real Estate Tax Authority. The tax is 10% of the taxable amount before any filing or advance payment incentives [1]. "
    "Do you have the assessment notice? If so, share the assessed annual rental value or the annual tax shown on it, without personal details.",
    ("يتم تقدير القيمة الإيجارية السنوية للوحدات السكنية وغير السكنية", "الضريبة السنوية 10% وعاء الضريبة"),
    (),
    plain_ar="مصلحة الضرائب العقارية بتقدّر قيمة إيجار العقار في السنة. الضريبة ١٠٪ من وعاء الضريبة قبل الحوافز [1]. لو معاك الإخطار، قلّي الرقم واسم الخانة اللي جنبه من غير بيانات شخصية.",
    plain_en="The authority estimates the property's yearly rental value. The tax is 10% of the taxable amount before incentives [1]. If you have the notice, tell me the figure and its label without sharing personal details.",
), MOF_GUIDE, "Annual tax 10% taxable amount")

_ASSESSMENT_NOTICE = tuple(
    replace(entry,
            answer_ar="القيمة الإيجارية السنوية المقدّرة هي بداية الحساب. دليل وزارة المالية بيوضح إن نسبة ١٠٪ بتتطبق على وعاء الضريبة بعد الخصومات المقررة، قبل أي حوافز [1]. هل الإخطار كاتب وعاء الضريبة أو المبلغ السنوي المستحق؟",
            answer_en="The assessed annual rental value is the starting point. The Ministry of Finance guide applies 10% to the taxable amount after applicable deductions and before incentives [1]. Does the notice list the taxable amount or the annual tax due?",
            plain_ar="", plain_en="")
    for entry in _ANNUAL_ASSESSMENT
)


_FILING_EXTENSION = _mof_pair(ReviewedAnswer(
    "real-estate-mof-deadline", "", "",
    "وزارة المالية — بيان مد مهلة تقديم الإقرارات العقارية حتى نهاية ديسمبر 2026",
    "Ministry of Finance notice extending the real estate tax return deadline to the end of December 2026",
    date(2026, 9, 29),
    "حسب بيان وزارة المالية، المهلة الممددة لتقديم إقرار الضريبة على العقارات المبنية بتنتهي في ٣١ ديسمبر ٢٠٢٦ [1].",
    "The Ministry of Finance notice extends the built-property tax return filing deadline to 31 December 2026 [1].",
    ("مد فترة تقديم إقرارات الضرائب العقارية حتى نهاية ديسمبر ٢٠٢٦",),
    ("Where can I find the official extension for filing my annual property tax return this December?",
     "آخر ميعاد بعد المد لتقديم إقرار العوايد على شقتي في ديسمبر إمتى؟",
     "What is the extended deadline for filing the 2026 property tax return?",
     "إمتى تنتهي المهلة الممددة لتقديم إقرار الضريبة العقارية لسنة ٢٠٢٦؟"),
    through=date(2026, 12, 31),
), MOF_EXTENSION, "extend the deadline for filing real estate tax returns until the end of December 2026")

_RESIDENTIAL = ReviewedAnswer(
    "real-estate-residential-form", "real-estate-rta-returns-b794c2ca2",
    "https://rta.gov.eg/sites/default/files/2022-03/Residential.pdf#page=1",
    "مصلحة الضرائب العقارية — إقرار الوحدات السكنية والوحدات غير السكنية بعقارات سكنية",
    "Real Estate Tax Authority declaration for residential units and units in residential buildings",
    None,
    "نزّل إقرار الوحدات السكنية والوحدات غير السكنية بعقارات سكنية من مصلحة الضرائب العقارية. ده النموذج المخصص للشقة السكنية في عمارة [1].",
    "Download the Real Estate Tax Authority’s declaration for residential units and units in residential buildings. This is the form for a residential flat in an apartment building [1].",
    ("وحدات سكنية ووحدات غير سكنية بعقارات سكنية",),
    ("Which declaration should I download for a residential flat in an apartment building?",
     "معايا شقة سكنية في عمارة، أنزّل أنهي إقرار عشان أقدمه للضرائب العقارية؟",
     "Where is the declaration form for a residential flat?",
     "فين نموذج إقرار الضريبة العقارية لشقة سكنية؟"),
)

_COMMERCIAL = ReviewedAnswer(
    "real-estate-commercial-form", "real-estate-rta-returns-d21b0989a",
    "https://rta.gov.eg/sites/default/files/2022-03/Commercial.pdf#page=1",
    "مصلحة الضرائب العقارية — إقرار الوحدات غير السكنية المستقلة، التجاري والإداري",
    "Real Estate Tax Authority declaration for standalone commercial and administrative premises",
    None,
    "نزّل إقرار الوحدات غير السكنية المستقلة، المخصص للمباني التجارية والإدارية، من مصلحة الضرائب العقارية [1].",
    "Download the Real Estate Tax Authority declaration for standalone non-residential units in commercial or administrative buildings [1].",
    ("وحدات غير سكنية مستقلة تجارى وإدارى",),
    ("I need the annual property tax declaration for a standalone commercial or administrative building.",
     "فين الإقرار لمحل في مبنى تجاري مستقل مش في عمارة سكنية؟",
     "Where can I download the property tax form for a standalone commercial building?",
     "فين نموذج الضريبة العقارية لمبنى إداري مستقل؟"),
)

_TRANSFER_SHARE = ReviewedAnswer(
    "real-estate-transfer-share", "real-estate-eta-transfer-hub-d47478f52",
    "https://portal.eta.gov.eg/sites/default/files/2026-10/dlyl_alasylt_alshayt_-_mnzwmt_altsrfat_alqaryt_alasdar_alawl.pdf#page=15",
    "مصلحة الضرائب المصرية — أسئلة منظومة التصرفات العقارية، تحديد حصة المتصرف، صفحة 15",
    "Egyptian Tax Authority property-transfer FAQ, seller’s ownership share, page 15",
    None,
    "في خانة حصة المتصرف، اكتب نسبة ملكيتك في الشقة حسب مستندات الملكية. النسبة تخص حصتك في الملكية، ومساحة الشقة ليها بيانات منفصلة [1].",
    "In the seller’s share field, enter the percentage you own according to the ownership documents. The field asks for your ownership share, while the unit’s floor area is a separate detail [1].",
    ("نسبة ملكية المتصرف في العقار أو الوحدة محل التصرف وفقا للمستندات المؤيدة للملكية",),
    ("My sister and I jointly sold a flat. How do I enter my ownership share in the property sale tax app?",
     "أنا وأختي بعنا شقة، أسجل نصيبي من الملكية إزاي على تطبيق التصرفات العقارية؟",
     "How do I enter my ownership share in the property sale tax app?",
     "أسجل نسبة ملكيتي إزاي في تطبيق التصرفات العقارية؟"),
)

_RENTAL = ReviewedAnswer(
    "real-estate-rental-notification", "real-estate-eta-rental-notify",
    "https://eta.gov.eg/en/node/790",
    "مصلحة الضرائب المصرية — إخطار المأمورية بإيراد تأجير العقار",
    "Egyptian Tax Authority guidance on notifying the competent tax office of rental income",
    None,
    "مصلحة الضرائب المصرية بتوضح إنك بتخطر مأمورية الضرائب المختصة بالتأجير المفروش أو محدد المدة باستخدام نموذج ١ حصر. "
    "الإخطار بيتضمن بيانات المالك أو المنتفع والغرض من التأجير [1].",
    "The Egyptian Tax Authority says to notify the competent tax office about furnished or fixed-term rentals using Form 1 (Hasr). "
    "The notification includes the owner’s or usufructuary’s details and the purpose of the rental [1].",
    ("الأخطار يتم على نموذج ١ حصر", "والغرض المؤجر المستغل لأجله العقار او الوحدة", "تأجير العقار سواء كان محدد المدة أو مفروش"),
    ("I rent out my furnished apartment. Where does ETA explain how to report the rental income?",
     "مأجر شقتي مفروش، أبلغ مأمورية الضرايب عن دخل الإيجار إزاي؟",
     "How do I notify the tax office that I rent out a furnished apartment?",
     "أخطر مأمورية الضرائب إزاي بتأجير شقة مفروش؟"),
)

_LAW = ReviewedAnswer(
    "real-estate-law-3-of-2026", "real-estate-law-3-2026",
    "https://mediadr.sis.gov.eg/bitstream/handle/123456789/124706/OG14_20260402_9933.pdf?sequence=2&isAllowed=y#page=3",
    "الجريدة الرسمية — القانون رقم 3 لسنة 2026، العدد 14 تابع (أ)، صفحة 3",
    "Official Gazette, Law No. 3 of 2026, issue 14 supplement (A), page 3",
    date(2026, 4, 3),
    "نص القانون رقم ٣ لسنة ٢٠٢٦، اللي عدّل قانون الضريبة على العقارات المبنية، موجود في الجريدة الرسمية، العدد ١٤ تابع ألف بتاريخ ٢ أبريل ٢٠٢٦. النص بيبدأ في الصفحة التالتة [1].",
    "Law No. 3 of 2026 amending the built-property tax law starts on page 3 of Official Gazette issue 14, supplement A, dated 2 April 2026 [1].",
    ("قانون رقم 3 لسنة 2026 بتعديل قانون الضريبة على العقارات المبنية",),
    ("Find the Official Gazette text of Egypt’s 2026 amendment to the annual tax on built properties, Law No. 3 of 2026.",
     "فين نص الجريدة الرسمية لقانون ٣ لسنة ٢٠٢٦ اللي عدل قانون الضريبة على العقارات المبنية؟",
     "Where is the Official Gazette text of Law 3 of 2026 on built-property tax?",
     "فين نص قانون تلاتة لسنة ألفين ستة وعشرين في الجريدة الرسمية عن الضريبة على العقارات المبنية؟"),
)

_PROPERTY_TOPICS = {
    "assessment": _ANNUAL_ASSESSMENT, "assessment_notice": _ASSESSMENT_NOTICE,
    "principal_exemption": _EXEMPTION, "filing_extension": _FILING_EXTENSION,
    "residential_form": (_RESIDENTIAL, _RESIDENTIAL), "commercial_form": (_COMMERCIAL, _COMMERCIAL),
    "ownership_share": (_TRANSFER_SHARE, _TRANSFER_SHARE), "rental_notification": (_RENTAL, _RENTAL),
    "gazette": (_LAW, _LAW),
}
_PROPERTY_ANSWERS = {
    question_key(question): choices
    for choices in _PROPERTY_TOPICS.values()
    for question in choices[0].questions
}
PROPERTY_REVIEW_CATALOG = {**_PROPERTY_TOPICS, "transfer_rate": (_TRANSFER, _TRANSFER)}
_TOPIC_BY_QUESTION = {
    question_key(question): topic
    for topic, choices in PROPERTY_REVIEW_CATALOG.items()
    for question in choices[0].questions
}


def managed_property_topic(key: str, inferred: str | None) -> str | None:
    return _TOPIC_BY_QUESTION.get(key) or (inferred if inferred in PROPERTY_REVIEW_CATALOG else None)


def reviewed_property_scope(entry: ReviewedAnswer) -> str | None:
    """Recognize a curated route or an editor review of its approved aliases."""
    for scope in ("transfer_rate", "residential_form", "commercial_form"):
        if entry.topic_id == PROPERTY_REVIEW_CATALOG[scope][0].topic_id:
            return scope
    scopes = {_TOPIC_BY_QUESTION.get(question_key(question)) for question in entry.questions}
    if len(scopes) == 1:
        return next(iter(scopes))
    return None


def reviewed_property_answer(key: str, today: date, language: str, *, topic: str | None = None) -> ReviewedAnswer | None:
    choices = _PROPERTY_TOPICS.get(topic) if topic else _PROPERTY_ANSWERS.get(key)
    if not choices:
        return None
    entry = choices[0] if language == "ar" else choices[1]
    return entry if entry.applies(today) else None


def matches_reviewed_property_source(entry: ReviewedAnswer, package: FacilitationPackage | None) -> bool:
    if (not package or package.id != entry.source_id or package.source != "official"
            or package.category != "real_estate_tax" or urldefrag(package.source_url).url != urldefrag(entry.url).url):
        return False
    text = question_key("\n".join((package.details_ar, package.details_en)))
    return all(f" {question_key(excerpt)} " in f" {text} " for excerpt in entry.excerpts)
