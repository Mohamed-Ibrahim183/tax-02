"""P0 tax answers checked against individual official provisions.

Each entry couples fixed answer text with the questions it can answer and the
provision that supports it. Indexed documents and sample data are search leads
and do not grant permission to publish a tax claim.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .models import FacilitationPackage


def question_key(text: str) -> str:
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text.casefold())
    text = text.translate(str.maketrans("أإآٱىة٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "اااايه01234567890123456789"))
    return " ".join(re.findall(r"[^\W_]+", text))


PROPERTY_QUESTION = {
    "ar": "تقصد الضريبة السنوية على العقارات المبنية، ولا ضريبة التصرفات العقارية عند بيع عقار أو التصرف فيه؟",
    "en": "Do you mean the annual tax on buildings, or the tax on selling or otherwise transferring a property?",
}
ANNUAL_PROPERTY_REPLY = {
    "ar": "سؤالك عن الضريبة السنوية على العقارات المبنية. التفاصيل المعتمدة للإجابة مش متاحة عندي. تقدر تراجع مصلحة الضرائب العقارية.",
    "en": "Your question is about the annual tax on buildings. I don't have verified guidance for it. Please check with the Real Estate Tax Authority.",
}

AMBIGUOUS_PROPERTY = frozenset(map(question_key, (
    "الضريبة العقارية", "ضريبة عقارية", "ضريبة العقارات", "الضريبة العقاريه في مصر", "ما هي الضريبة العقارية",
    "كام الضريبة العقارية", "إيه الضريبة العقارية", "عايز أعرف الضريبة العقارية", "ممكن تشرح الضريبة العقارية",
    "property tax", "real estate tax", "what is property tax", "property tax in egypt", "what is the property tax in Egypt",
)))

ANNUAL_PROPERTY = re.compile(
    r"\b(?:العوايد|العوائد العقاريه|الضريبه السنويه علي العقار(?:ات)?|الضريبه علي العقارات المبنيه|"
    r"ضريبه العقارات المبنيه|الضريبه العقاريه السنويه|annual (?:property|real estate) tax|"
    r"annual tax on (?:buildings|built property))\b"
)
ANNUAL_CHOICE = frozenset(map(question_key, ("الأولى", "الأول", "السنوية", "الضريبة السنوية", "first", "the first one", "annual")))
TRANSFER_CHOICE = frozenset(map(question_key, ("التانية", "الثانية", "التاني", "الثاني", "التصرفات", "second", "the second one", "transfer")))


@dataclass(frozen=True)
class ReviewedAnswer:
    topic_id: str
    source_id: str
    url: str
    reference_ar: str
    reference_en: str
    effective: date
    answer_ar: str
    answer_en: str
    excerpts: tuple[str, ...]
    questions: tuple[str, ...]
    through: date | None = None
    covers_eligibility: bool = False

    def applies(self, today: date) -> bool:
        return self.effective <= today and (self.through is None or today <= self.through)

    def text(self, lang: str) -> str:
        return self.answer_ar if lang == "ar" else self.answer_en

    def citation(self, lang: str) -> dict:
        reference = self.reference_ar if lang == "ar" else self.reference_en
        return {"id": self.source_id, "title": reference, "reference": reference,
                "reference_ar": self.reference_ar, "reference_en": self.reference_en, "source_url": self.url,
                "effective_date": self.effective.isoformat(), "expiry_date": self.through.isoformat() if self.through else None,
                "is_expired": False, "source": "official"}


_TRANSFER = ReviewedAnswer(
    "eta-law-no-151-of-2026", "eta-law-no-151-of-2026",
    "https://eta.gov.eg/sites/default/files/2026-08/law.no_.151.of_.2026.pdf#page=2",
    "المادة 43 من قانون الضريبة على الدخل، بتعديل القانون رقم 151 لسنة 2026",
    "Income Tax Law, Article 43 as amended by Law No. 151 of 2026", date(2026, 7, 29),
    "في التصرفات العقارية الخاضعة للمادة 43، الضريبة 2.5% من إجمالي قيمة التصرف [1]. وعلى المتصرف سدادها خلال 60 يومًا من تاريخ التصرف [1]. المادة بتحدد حالات الاستثناء [1].",
    "For property transfers covered by Article 43, the tax is 2.5% of the total transfer value [1]. The transferor must pay within 60 days of the transfer [1]. The article specifies exceptions [1].",
    ("تفرض ضريبة بسعر ٢,٥٪ وبغير أى تخفيض على إجمالى قيمة التصرف", "ويلتزم المتصرف بسداد الضريبة خلال ستين يومًا من تاريخ التصرف"),
    ("ضريبة التصرفات العقارية", "الضريبة على التصرفات العقارية", "ما هي ضريبة التصرفات العقارية",
     "كام ضريبة التصرفات العقارية", "نسبة ضريبة التصرفات العقارية", "ما نسبة ضريبة التصرفات العقارية",
     "كم نسبة ضريبة التصرفات العقارية", "مهلة سداد ضريبة التصرفات العقارية", "الضريبة عند بيع عقار",
     "property transfer tax", "real estate transfer tax", "what is the property transfer tax",
     "property transfer tax rate", "what is the property transfer tax rate", "property transfer tax payment deadline"),
)

_SME = ReviewedAnswer(
    "simplified-regime-sme", "eta-law-no-6-of-2025", "https://www.eta.gov.eg/sites/default/files/2025-02/law_no.6.of_.2025.pdf#page=1",
    "القانون رقم 6 لسنة 2025، المادة 1", "Law No. 6 of 2025, Article 1", date(2025, 3, 1),
    "المادة الأولى من القانون رقم 6 لسنة 2025 بتحدد نطاق النظام الضريبي المبسط للمشروعات اللي بتطلب الاستفادة وحجم أعمالها السنوي ما يزيدش عن 20 مليون جنيه [1].",
    "Under Article 1 of Law 6 of 2025, the simplified tax regime covers businesses that apply and have annual turnover of no more than EGP 20 million [1].",
    ("المشروعات التى لا يتجاوز حجم أعمالها السنوى عشرين مليون جنيه التى تطلب الاستفادة من أحكام هذا القانون",),
    ("النظام الضريبي المبسط", "ما هي شروط الاستفادة من النظام الضريبي المبسط للمشروعات الصغيرة",
     "ما شروط النظام الضريبي المبسط", "ما هي شروط النظام الضريبي المبسط", "ما شروط النظام الضريبي المبسط للمشروعات الصغيرة",
     "إيه شروط النظام الضريبي المبسط للمشروعات الصغيرة",
     "simplified regime small business", "simplified tax regime for small businesses", "what is the simplified tax regime for small businesses",
     "conditions of the simplified tax regime for small businesses", "what are the conditions of the simplified tax regime",
     "what are the conditions of the simplified tax regime for small businesses"),
    covers_eligibility=True,
)

_DISPUTES = ReviewedAnswer(
    "eta-law-no-152-of-2026", "eta-law-no-152-of-2026",
    "https://eta.gov.eg/sites/default/files/2026-08/law.no_.152.of_.2026.pdf#page=1",
    "القانون رقم 152 لسنة 2026، المادة الأولى", "Law No. 152 of 2026, Article 1", date(2026, 7, 29),
    "القانون رقم 152 لسنة 2026 جدّد العمل بإجراءات إنهاء المنازعات الضريبية وفق القانون رقم 79 لسنة 2016 حتى 31 ديسمبر 2026 [1].",
    "Law 152 of 2026 renewed the tax dispute settlement procedures under Law 79 of 2016 through 31 December 2026 [1].",
    ("يُجدد العمل بالأحكام والإجراءات المنصوص عليها في القانون رقم ٧٩ لسنة ٢٠١٦ في شأن إنهاء المنازعات الضريبية", "حتى ٣١ ديسمبر ٢٠٢٦"),
    ("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016 تجديد العمل", "موعد انتهاء مهلة إنهاء المنازعات الضريبية",
     "مهلة إنهاء المنازعات الضريبية", "tax dispute settlement deadline", "what is the tax dispute settlement deadline"),
    through=date(2026, 12, 31),
)

_ANSWERS_BY_QUESTION = {question_key(q): entry for entry in (_TRANSFER, _SME, _DISPUTES) for q in entry.questions}


def reviewed_answer(key: str, today: date) -> ReviewedAnswer | None:
    entry = _ANSWERS_BY_QUESTION.get(key)
    return entry if entry and entry.applies(today) else None


_FORMS_GUIDE = "https://eta.gov.eg/sites/default/files/2025-08/guide.of_.the_.egyptian.tax_.authority.services.second_edition.pdf"


@dataclass(frozen=True)
class ReviewedForm:
    number: str
    page: int
    title_ar: str
    title_en: str
    excerpt: str

    @property
    def source_id(self) -> str:
        return f"eta-law6-2025-form-{self.number.replace('/', '-')}"

    @property
    def url(self) -> str:
        return f"{_FORMS_GUIDE}#page={self.page}"

    def matches(self, package: FacilitationPackage) -> bool:
        return (package.id == self.source_id and package.source == "official" and package.document_type == "form"
                and package.source_url == self.url and self.excerpt in package.details_ar)


_SIMPLIFIED_FORM_SCOPE = re.compile(
    r"\b(?:simplified (?:small business )?(?:(?:tax|taxation) )?(?:regime|scheme|system)|simplified taxation|"
    r"و?(?:ب?ال|لل|ل|ب)?نظام (?:الضريبي |الضرايب |الضرائب |المحاسبه )?المبسط|"
    r"(?:ال)?محاسبه (?:الضريبيه )?المبسطه|(?:ال)?معامله (?:الضريبيه )?المبسطه)\b"
)
_FORM_LOOKUP = re.compile(
    r"\b(?:where|which (?:tax |annual |income )*(?:form|application|return)|"
    r"what (?:tax |annual |income )*(?:form|application|return)|(?:send|show|share|give) (?:me|us)|"
    r"download|link to|point me to|(?:i need|looking for) (?:a |the )?(?:tax |annual |income )*(?:form|application|return)|"
    r"how (?:do|can) (?:i|we) (?:apply|join|opt|sign up|register|leave|withdraw|file|submit)|"
    r"فين|اين|منين|(?:انهي|اي) (?:نموذج|استماره|طلب|اقرار)|(?:ممكن )?(?:تبعتلي|ابعتلي|توريني|وريني)|"
    r"(?:عايز|عاوز|محتاج|ممكن) (?:ال)?(?:نموذج|استماره|طلب|اقرار)|"
    r"(?:ازاي|كيف) (?:اقدم|اتقدم|انضم|اشترك|اسجل|اطلع|انسحب|الغي|اقدم الاقرار))\b"
)
_OTHER_FORM_CONTEXT = re.compile(
    r"\b(?:vat|value added tax|(?:ال)?قيمه المضافه|quarterly (?:tax )?return|"
    r"irs|hmrc|united states|united kingdom|france|canada|australia|"
    r"امريكا|فرنسا|كندا|بريطانيا|السعوديه|الامارات)\b"
)
_FORM_PURPOSES = (
    (re.compile(r"\b(?:join(?:ing)?|apply (?:for|to join)|applying (?:for|to join)|opt(?:ing)? in(?:to)?|"
                r"enrol(?:l|ment)?|sign up|(?:ال)?انضمام|انضم|اشترك|الاشتراك|التسجيل|اسجل|"
                r"اقدم (?:بيها )?علي (?:ال)?نظام|اتحاسب بالنظام (?:الضريبي )?المبسط|طلب الاستفاده)\b"),
     ReviewedForm("1/10", 253, "نموذج 1/10 لطلب الانضمام للنظام الضريبي المبسط",
                  "Form 1/10, the application to join the simplified tax regime",
                  "طلب المحاسبة الضريبية وفقًا لنظام المحاسبة المبسط")),
    (re.compile(r"\b(?:withdraw(?:al|ing)?|opt(?:ing)? out|leav(?:e|ing)|exit(?:ing)?|"
                r"(?:go|switch|return) back to the (?:regular|standard) tax (?:system|regime)|"
                r"(?:ال)?عدول|انسحب|الانسحاب|(?:ال)?خروج|اطلع من|"
                r"(?:ارجع|الرجوع|العوده) (?:\w+ ){0,5}(?:العاديه?|الاصليه?))\b"),
     ReviewedForm("1/11", 255, "نموذج 1/11 لطلب العدول عن النظام المبسط والعودة للنظام الأصلي",
                  "Form 1/11, the request to leave the simplified tax regime and return to the standard regime",
                  "طلب المحاسبة الضريبية وفقًا للنظام الأصلي")),
    (re.compile(r"\b(?:(?:annual|yearly) (?:income |business |tax )*(?:return|declaration)|income tax return|"
                r"return (?:\w+ ){0,7}(?:end of the (?:tax )?year|year end)|"
                r"(?:ال)?اقرار (?:الضريبي )?السنوي|اقرار ضريبه (?:ال)?دخل|"
                r"اقرار (?:\w+ ){0,5}(?:اخر السنه|نهايه السنه))\b"),
     ReviewedForm("20", 254, "نموذج 20 للإقرار الضريبي السنوي للمشروعات الخاضعة للنظام المبسط",
                  "Form 20, the annual tax return for businesses under the simplified tax regime",
                  "الإقرار الضريبي للمشروعات الخاضعة للقانون رقم 6 لسنة 2025")),
)


def reviewed_form_request(key: str) -> ReviewedForm | None:
    """Identify an unambiguous request for one of the three reviewed ETA documents."""
    if not (_SIMPLIFIED_FORM_SCOPE.search(key) and _FORM_LOOKUP.search(key)) or _OTHER_FORM_CONTEXT.search(key):
        return None
    matches = [form for purpose, form in _FORM_PURPOSES if purpose.search(key)]
    return matches[0] if len(matches) == 1 else None
