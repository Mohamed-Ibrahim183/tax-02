"""P0 tax answers checked against individual official provisions.

Each entry couples fixed answer text with the questions it can answer and the
provision that supports it. Indexed documents and sample data are search leads
and do not grant permission to publish a tax claim.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date

from .models import FacilitationPackage
from .official import reviewed_corpus_package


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
    "I want to know all the details about the Egyptian tax on property",
    "قوللي كل تفاصيل مشروع قانون الضريبة العقارية",
)))

_GENERAL_PROPERTY_REQUEST = re.compile(
    r"(?:(?:(?:قولي|قول لي|ممكن اعرف|عايز اعرف|ايه|ما هي) )?(?:تفاصيل|معلومات|نبذه)(?: عن)? "
    r"|(?:اشرح(?:لي| لي)?|فهمني|كلمني عن) )(?:قانون )?(?:الضريبه العقاريه|ضريبه العقارات)(?: في مصر)?"
    r"|(?:(?:could you |can you )?(?:tell me about|explain|give me an overview of)|"
    r"what can you tell me about) (?:egypt s |the )?(?:property|real estate) tax(?: law)?(?: in egypt)?"
)


def is_ambiguous_property(key: str) -> bool:
    return key in AMBIGUOUS_PROPERTY or bool(_GENERAL_PROPERTY_REQUEST.fullmatch(key))


ANNUAL_PROPERTY = re.compile(
    r"\b(?:العوايد|العوائد العقاريه|الضريبه السنويه علي العقار(?:ات)?|الضريبه علي العقارات المبنيه|"
    r"ضريبه العقارات المبنيه|الضريبه العقاريه السنويه|annual (?:property|real estate) tax|"
    r"annual tax on (?:buildings|built property))\b"
)
ANNUAL_CHOICE = frozenset(map(question_key, ("الأولى", "الأول", "السنوية", "الضريبة السنوية", "first", "the first one", "annual")))
ANNUAL_PROPERTY_OVERVIEWS = frozenset(map(question_key, (
    "الضريبة على العقارات المبنية", "الضريبة السنوية على العقارات المبنية",
    "ما هي الضريبة السنوية على العقارات المبنية؟", "Annual tax on buildings",
    "Annual property tax", "What is the annual property tax?", "What is the annual tax on buildings?",
)))
TRANSFER_CHOICE = frozenset(map(question_key, ("التانية", "الثانية", "التاني", "الثاني", "التصرفات", "second", "the second one", "transfer")))


def review_applies(effective: date | None, through: date | None, today: date) -> bool:
    return (effective is None or effective <= today) and (through is None or today <= through)


@dataclass(frozen=True)
class ReviewedAnswer:
    topic_id: str
    source_id: str
    url: str
    reference_ar: str
    reference_en: str
    effective: date | None
    answer_ar: str
    answer_en: str
    excerpts: tuple[str, ...]
    questions: tuple[str, ...]
    through: date | None = None
    covers_eligibility: bool = False
    supporting_sources: tuple[ReviewedAnswer, ...] = ()
    plain_ar: str = ""
    plain_en: str = ""

    def applies(self, today: date) -> bool:
        return review_applies(self.effective, self.through, today)

    def text(self, lang: str) -> str:
        return self.answer_ar if lang == "ar" else self.answer_en

    def plain_text(self, lang: str) -> str:
        plain = self.plain_ar if lang == "ar" else self.plain_en
        return plain or re.sub(r"(?<!\bno\.)(?<=[.!؟?])[ \t]+(?=[^\s\[])", "\n", self.text(lang), flags=re.I)

    def citation(self, lang: str) -> dict:
        reference = self.reference_ar if lang == "ar" else self.reference_en
        return {"id": self.source_id, "title": reference, "reference": reference,
                "reference_ar": self.reference_ar, "reference_en": self.reference_en, "source_url": self.url,
                "effective_date": self.effective.isoformat() if self.effective else None,
                "expiry_date": self.through.isoformat() if self.through else None,
                "is_expired": False, "source": "official"}


_RETURN_CORRECTION = ReviewedAnswer(
    "annual-return-correction", "eta-law-no-206-of-2020",
    "https://eta.gov.eg/sites/default/files/2024-03/law_no.206-2020.pdf#page=19",
    "المادة ٣٣ من قانون الإجراءات الضريبية الموحد", "Article 33 of the Unified Tax Procedures Law",
    date(2020, 10, 20),
    "لو بتصحح سهو أو خطأ في إقرار ضريبة الدخل السنوي، قدّم إقرارًا معدلًا بالبيانات الصحيحة. المادة ٣٣ تتناول اكتشاف الخطأ خلال السنة التالية لانتهاء ميعاد تقديم الإقرار. يسقط حق التعديل إذا تم إخطارك ببدء الفحص أو اكتُشفت حالة تهرب ضريبي [1].",
    "To correct an error or omission in an annual income tax return, submit an amended return with the corrected information. Article 33 covers errors found within the year following the filing deadline. The right to amend lapses if you are notified that an examination is starting or if tax evasion is discovered [1].",
    ("خلال السنة التالية لتازيخ انتهاء الميعاد'المحدد لتقديم الإقرار السنوى", "إقرار معدل فى:الحالتين الآتيتين",
     "الإخطار بالبدء فى إجراءات الفحص"),
    ("كيف أعدّل إقراري الضريبي؟", "إزاي أعدل إقراري الضريبي؟", "How do I amend my tax return?"),
)
_LATE_PAYMENT_RELIEF = ReviewedAnswer(
    "late-payment-charge-relief", "eta-instructions-no-17-of-2025",
    "https://www.eta.gov.eg/sites/default/files/2025-05/instructions.no_.17.of_.2025.pdf#page=3",
    "تعليمات مصلحة الضرائب التنفيذية رقم ١٧ لسنة ٢٠٢٥", "ETA Executive Instructions No. 17 of 2025",
    None,
    "لو قصدك مقابل التأخير أو الضريبة الإضافية، توضح تعليمات المصلحة تطبيق سقف في حدود أصل الضريبة المستحقة، وتعدّ الوحدة المختصة تسوية لكل فترة ضريبية [1]. لو بتسأل عن إعفاء كامل، قلّي نوع الضريبة والفترة أو نوع المعاملة عشان نحدد الحكم المناسب.",
    "If you mean late-payment charges or additional tax, the ETA instructions describe a cap at the underlying tax due. The responsible ETA unit recalculates the amount for each tax period [1]. For a full waiver, tell me the tax type and period or transaction so I can identify the applicable rule.",
    ("في حدود أصل الضريبة اللممستحقة", "بإعداد تسويات جديدة تتضمن احتساب مقابل التأخير"),
    ("كيف أستفيد من الإعفاء من غرامات التأخير؟", "إزاي أستفيد من الإعفاء من غرامات التأخير؟",
     "How do I request late-payment relief?"),
)
REVIEWED_FILING_GUIDANCE = (_RETURN_CORRECTION, _LATE_PAYMENT_RELIEF)
_FILING_QUESTIONS = {question_key(question): entry for entry in REVIEWED_FILING_GUIDANCE for question in entry.questions}


def reviewed_filing_guidance(key: str) -> ReviewedAnswer | None:
    return _FILING_QUESTIONS.get(key)


_CORRECTION_ID = "eta-gazette-correction-149-150-151-of-2026"
_CORRECTION_URL = "https://eta.gov.eg/sites/default/files/2026-08/law.no_.149.150.151.of_.2026.retractation.pdf"
_CORRECTION_DATE = date(2026, 8, 8)

_VAT_CORRECTION = ReviewedAnswer(
    "vat-gazette-correction-149-2026", _CORRECTION_ID, f"{_CORRECTION_URL}#page=1",
    "استدراك القانون 149 لسنة 2026، المادة 28 مكررًا", "Law 149 of 2026 corrigendum, Article 28 bis",
    _CORRECTION_DATE,
    "استدراك المادة 28 مكررًا يوضح أن الأجهزة المستخدمة في الأغراض الطبية تُعامل معاملة الأجهزة الطبية. "
    "كما يصحح صياغة مد مدة تعليق أداء الضريبة وسداد الضريبة المستحقة [1].",
    "The Article 28 bis correction clarifies that devices used for medical purposes are treated as medical equipment. "
    "It also corrects the wording on extending the suspension period and paying the tax due [1].",
    ("وتعد الأجهزة التي تستخدم في الأغراض الطبية في حكم الأجهزة الطبية",
     "ويجوز لأسباب مبررة تقبلها المصلحة مد هذه المدة", "وسداد الضريبة المستحقة"),
    ("ما تصحيح المادة 28 مكررا في القانون 149 لسنة 2026",
     "ماذا صحح استدراك القانون 149 لسنة 2026",
     "What did the Law 149 of 2026 corrigendum change in Article 28 bis",
     "What did the Gazette correct in Law 149 of 2026"),
)

_PROCEDURES_CORRECTION = ReviewedAnswer(
    "procedures-gazette-correction-150-2026", _CORRECTION_ID, f"{_CORRECTION_URL}#page=1",
    "استدراك القانون 150 لسنة 2026، المادة 27 مكررًا", "Law 150 of 2026 corrigendum, Article 27 bis",
    _CORRECTION_DATE,
    "استدراك المادة 27 مكررًا يصحح نص البطاقة الضريبية المؤقتة ليشير إلى إجراءات حوكمتها بما لا يتعارض مع المنظومات الإلكترونية للمصلحة [1].",
    "The Article 27 bis correction says that governance procedures for the temporary tax card must be compatible with the Egyptian Tax Authority's electronic systems [1].",
    ("وإجراءات حوكمتها بما لا يتعارض مع",),
    ("ما تصحيح المادة 27 مكررا في القانون 150 لسنة 2026",
     "ماذا صحح استدراك القانون 150 لسنة 2026",
     "What did the Law 150 of 2026 corrigendum change in Article 27 bis",
     "What did the Gazette correct in Law 150 of 2026"),
)

_INCOME_CORRECTION = ReviewedAnswer(
    "income-gazette-correction-151-2026", _CORRECTION_ID, f"{_CORRECTION_URL}#page=2",
    "استدراك القانون 151 لسنة 2026، المادتان الأولى والرابعة", "Law 151 of 2026 corrigendum, Articles 1 and 4",
    _CORRECTION_DATE,
    "وفق استدراك الجريدة الرسمية، تبدأ الفترات الضريبية المعنية بالمادة الرابعة في 1 يناير 2023. "
    "وصحّح الاستدراك رقم مادة ضريبة التصرفات العقارية إلى المادة 42 [1].",
    "The Gazette correction gives 1 January 2023 as the start date for the tax periods covered by Article 4. "
    "It also identifies Article 42 as the property transfer tax provision [1].",
    ("عن الفترات الضريبية التي تبدأ في الأول من يناير عام ٢٠٢٣", "المادة المشار إليها هي (٤٢)"),
    ("ما تاريخ بداية الفترات الضريبية في المادة الرابعة من القانون 151 لسنة 2026",
     "ماذا صحح استدراك القانون 151 لسنة 2026",
     "When do the tax periods under Article 4 of Law 151 of 2026 start",
     "What did the Gazette correct in Law 151 of 2026"),
)

_TRANSFER = ReviewedAnswer(
    "eta-law-no-151-of-2026", "eta-law-no-151-of-2026",
    "https://eta.gov.eg/sites/default/files/2026-08/law.no_.151.of_.2026.pdf#page=2",
    "قانون الضريبة على الدخل بتعديل القانون رقم 151 لسنة 2026",
    "Income Tax Law as amended by Law No. 151 of 2026", date(2026, 7, 29),
    "الضريبة على التصرفات العقارية الخاضعة للمادة 42 [2] هي 2.5% من إجمالي قيمة التصرف [1]. "
    "وعلى المتصرف سدادها خلال 60 يومًا من تاريخ التصرف. المادة بتحدد حالات الاستثناء [1].",
    "For property transfers covered by Article 42 [2], the tax is 2.5% of the total transfer value [1]. "
    "The transferor must pay within 60 days of the transfer. The article specifies exceptions [1].",
    ("تفرض ضريبة بسعر ٢,٥٪ وبغير أى تخفيض على إجمالى قيمة التصرف", "ويلتزم المتصرف بسداد الضريبة خلال ستين يومًا من تاريخ التصرف"),
    ("ضريبة التصرفات العقارية", "الضريبة على التصرفات العقارية", "ما هي ضريبة التصرفات العقارية",
     "كام ضريبة التصرفات العقارية", "نسبة ضريبة التصرفات العقارية", "ما نسبة ضريبة التصرفات العقارية",
     "كم نسبة ضريبة التصرفات العقارية", "مهلة سداد ضريبة التصرفات العقارية", "الضريبة عند بيع عقار",
     "property transfer tax", "real estate transfer tax", "what is the property transfer tax",
     "property transfer tax rate", "what is the property transfer tax rate", "property transfer tax payment deadline"),
    supporting_sources=(_INCOME_CORRECTION,),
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
    "آخر موعد لتقديم الطلبات الجديدة لإنهاء المنازعات بموجب القانون رقم 152 لسنة 2026 هو 31 ديسمبر 2026. "
    "وتستمر اللجان في نظر الطلبات التي لم يُفصل فيها [1].",
    "The deadline for new dispute settlement applications under Law 152 of 2026 is 31 December 2026. "
    "The committees continue to consider applications that are still pending [1].",
    ("يُجدد العمل بالأحكام والإجراءات المنصوص عليها في القانون رقم ٧٩ لسنة ٢٠١٦ في شأن إنهاء المنازعات الضريبية", "حتى ٣١ ديسمبر ٢٠٢٦"),
    ("قانون إنهاء المنازعات الضريبية رقم 79 لسنة 2016 تجديد العمل", "موعد انتهاء مهلة إنهاء المنازعات الضريبية",
     "مهلة إنهاء المنازعات الضريبية", "tax dispute settlement deadline", "what is the tax dispute settlement deadline"),
    through=date(2026, 12, 31),
)

_DISPUTE_DECREE_URL = "https://eta.gov.eg/sites/default/files/2026-08/mof.qarar_.no_.450.of_.2026.pdf"
_DISPUTE_DECREE = ReviewedAnswer(
    "eta-decree-no-450-of-2026", "eta-decree-no-450-of-2026", f"{_DISPUTE_DECREE_URL}#page=2",
    "قرار وزير المالية رقم 450 لسنة 2026، المادة الأولى", "Minister of Finance Decree 450 of 2026, Article 1",
    None, "", "",
    ("يقدم طلب إنهاء المنازعات الضريبية من الممول أو المكلف إلى مصلحة الضرائب المصرية أو مصلحة الضرائب العقارية، بحسب الأحوال",
     "ويقدم طلب إنهاء المنازعات الجمركية من المتعامل إلى مصلحة الجمارك على النموذج الخاص بالمنازعات الجمركية المرفق"),
    (),
)
_DISPUTE_FORMS = {
    "tax": ReviewedAnswer(
        "eta-decree-450-2026-tax-dispute-form", "eta-decree-450-2026-tax-dispute-form", f"{_DISPUTE_DECREE_URL}#page=4",
        "طلب إنهاء منازعة ضريبية", "Tax dispute settlement application form", None,
        "استخدم طلب إنهاء منازعة ضريبية في الصفحة 4 من قرار وزير المالية رقم 450 لسنة 2026 [1]. "
        "يُقدم لمصلحة الضرائب المصرية أو مصلحة الضرائب العقارية، بحسب نوع النزاع [2]. "
        "آخر موعد للطلبات الجديدة بموجب القانون رقم 152 لسنة 2026 هو 31 ديسمبر 2026 [3].",
        "Use the tax dispute settlement application form on PDF page 4 of Decree 450 of 2026 [1]. "
        "Submit it to the Egyptian Tax Authority or the Real Estate Tax Authority, as applicable [2]. "
        "The deadline for new applications under Law 152 of 2026 is 31 December 2026 [3].",
        ("طلب إنهاء منازعة ضريبية طبقًا للقانون رقم ١٥٢ لسنة ٢٠٢٦",), (),
        through=_DISPUTES.through, supporting_sources=(_DISPUTE_DECREE, _DISPUTES),
    ),
    "customs": ReviewedAnswer(
        "eta-decree-450-2026-customs-dispute-form", "eta-decree-450-2026-customs-dispute-form",
        f"{_DISPUTE_DECREE_URL}#page=3", "طلب إنهاء منازعة جمركية", "Customs dispute settlement application form",
        None,
        "استخدم طلب إنهاء منازعة جمركية في الصفحة 3 من قرار وزير المالية رقم 450 لسنة 2026 [1]. "
        "يُقدم لمصلحة الجمارك [2]. آخر موعد للطلبات الجديدة في إطار التجديد بالقانون رقم 152 لسنة 2026 هو 31 ديسمبر 2026 [3].",
        "Use the customs dispute settlement application form on PDF page 3 of Decree 450 of 2026 [1]. "
        "Submit it to the Egyptian Customs Authority [2]. The renewed application window under Law 152 of 2026 "
        "runs through 31 December 2026 for new requests [3].",
        ("طلب إنهاء منازعة جمركية طبقًا للقانون رقم ١٥٢ لسنة ٢٠٢٦",), (),
        through=_DISPUTES.through, supporting_sources=(_DISPUTE_DECREE, _DISPUTES),
    ),
}

DISPUTE_FORM_QUESTION = {
    "ar": "تقصد نموذج إنهاء منازعة ضريبية ولا نموذج إنهاء منازعة جمركية؟",
    "en": "Do you need the tax dispute settlement form or the customs dispute settlement form?",
}
DISPUTE_INSTRUMENTS = frozenset({("law", 79, 2016), ("law", 152, 2026), ("decree", 450, 2026)})
_DISPUTE_SCOPE = re.compile(
    r"\b(?:dispute settlement|settl\w* (?:a |an |my |the )?(?:(?:tax|customs) )?disputes?|"
    r"(?:انهاء|تسويه|اسوي) (?:ال)?(?:منازع(?:ه|ات)|نزاع(?:ات)?|خلاف ضريبي)|"
    r"(?:اخلص|اتصالح في|تسويه) (?:ال)?خلاف مع (?:مصلحه )?(?:الضرايب|الضرائب|الجمارك)|"
    r"450 (?:of |لسنه )?2026|152 (?:of |لسنه )?2026)\b"
)
_DISPUTE_FORM = re.compile(
    r"\b(?:forms?|application template|(?:ال)?نموذج|(?:ال)?نماذج|(?:ال)?استماره|الورقه الرسميه)\b"
)
_DISPUTE_APPLICATION = re.compile(
    r"\b(?:(?:download|get|find|where|send|show)\b.{0,90}\bapplication|طلب (?:انهاء|تسويه) (?:ال)?منازع(?:ه|ات))\b"
)
_DISPUTE_TAX = re.compile(r"\b(?:tax|vat|(?:ال|لل|بال)?ضريب(?:ه|ي(?:ه)?)|(?:ال)?(?:ضرائب|ضرايب)|القيمه المضافه)\b")
_DISPUTE_CUSTOMS = re.compile(r"\b(?:customs|(?:ال)?جمركي(?:ه)?|(?:ال)?جمارك)\b")
_DISPUTE_DEADLINE = re.compile(r"\b(?:deadline|cut ?off|last (?:date|day)|"
                               r"(?:when|how long) .* (?:file|submit|apply|close|end|shut|expire)|"
                               r"اخر (?:موعد|ميعاد|يوم)|ميعاد|موعد|مهله|امتي|متي|لحد (?:اي|انهي) يوم|حتي اي تاريخ)\b")
_TAX_DISPUTE_START = frozenset(map(question_key, ("كيف أنهي نزاعًا ضريبيًا؟", "How do I settle a tax dispute?")))


def dispute_form_request(key: str, *, following_choice: bool = False) -> tuple[ReviewedAnswer | None, bool]:
    """Return the requested form or ask the user to identify the authority."""
    if key in _TAX_DISPUTE_START:
        return _DISPUTE_FORMS["tax"], False
    form_requested = _DISPUTE_FORM.search(key) or (_DISPUTE_APPLICATION.search(key) and not _DISPUTE_DEADLINE.search(key))
    if not (following_choice or (_DISPUTE_SCOPE.search(key) and form_requested)):
        return None, False
    tax, customs = bool(_DISPUTE_TAX.search(key)), bool(_DISPUTE_CUSTOMS.search(key))
    if tax == customs:
        return None, not following_choice
    return _DISPUTE_FORMS["tax" if tax else "customs"], False


def matches_dispute_form(entry: ReviewedAnswer, package: FacilitationPackage | None) -> bool:
    return bool(package and package.id == entry.source_id and package.source == "official"
                and package.document_type == "form" and package.source_url == entry.url
                and all(excerpt in package.extracted_text for excerpt in entry.excerpts))


def is_dispute_deadline_request(key: str) -> bool:
    return bool(_DISPUTE_SCOPE.search(key) and _DISPUTE_DEADLINE.search(key)
                and not re.search(r"\b(?:original|historical|(?:ال)?اصلي(?:ه)?|في 2016)\b", key))


_REVIEWED_TOPICS = {"transfer_rate": _TRANSFER, "simplified_eligibility": _SME, "dispute_deadline": _DISPUTES}
_ANSWERS_BY_QUESTION = {
    question_key(q): entry
    for entry in (*_REVIEWED_TOPICS.values(), _VAT_CORRECTION, _PROCEDURES_CORRECTION, _INCOME_CORRECTION)
    for q in entry.questions
}


def reviewed_answer(key: str, today: date, *, topic: str | None = None) -> ReviewedAnswer | None:
    entry = _REVIEWED_TOPICS.get(topic) if topic else _ANSWERS_BY_QUESTION.get(key)
    return entry if entry and entry.applies(today) else None


_CORRECTIONS_BY_LAW = {
    ("law", 149, 2026): (_VAT_CORRECTION, {"28"}, "bis"),
    ("law", 150, 2026): (_PROCEDURES_CORRECTION, {"27"}, "bis"),
    ("law", 151, 2026): (_INCOME_CORRECTION, {"1", "4", "one", "four", "الاولي", "الرابعه"}, ""),
}
_CORRECTION_CUE = re.compile(
    r"\b(?:corrigendum|erratum|errata|correct(?:ed|ion|ions)?|(?:ال|لل)?(?:استدراك|تصويب)|تصحيح|صححت?)\b",
)
_CORRECTION_ARTICLE = re.compile(
    r"\b(?:article|(?:ال|لل|بال)?ماده) (?:رقم )?(\w+)(?: (bis|ter|مكرر\w*))?\b",
)


def gazette_correction(key: str, instruments: frozenset[tuple[str, int, int]]) -> ReviewedAnswer | None:
    """Resolve a correction to one known law and the reviewed article numbers."""
    if len(instruments) != 1 or not _CORRECTION_CUE.search(key):
        return None
    match = _CORRECTIONS_BY_LAW.get(next(iter(instruments)))
    if match:
        entry, articles, expected_suffix = match
        if all(article in articles and ("bis" if suffix.startswith("مكرر") else suffix) == expected_suffix
               for article, suffix in _CORRECTION_ARTICLE.findall(key)):
            return entry
    return None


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
    r"\b(?:simplified (?:small business )?(?:(?:tax|taxation) )?(?:regime|scheme|system|treatment)|simplified taxation|"
    r"و?(?:ب?ال|لل|ل|ب)?نظام (?:الضريبي |الضرايب |الضرائب |المحاسبه (?:الضريبيه )?)?المبسط|"
    r"(?:ال|لل)?محاسبه (?:الضريبيه )?المبسطه|(?:ال|لل)?معامله (?:الضريبيه )?المبسطه|"
    r"(?:ال|لل)?حساب (?:الضريبي )?المبسط)\b"
)
_FORM_LOOKUP = re.compile(
    r"\b(?:where|which (?:tax |annual |income )*(?:form|application|return)|"
    r"what (?:tax |annual |income )*(?:form|application|return)|(?:send|show|share|give) (?:me|us)|"
    r"download|link to|point me to|(?:i need|looking for) (?:a |the )?(?:tax |annual |income )*(?:form|application|return)|"
    r"how (?:do|can) (?:i|we) (?:apply|join|opt|sign up|register|leave|withdraw|file|submit)|"
    r"(?:which|what) (?:document|paperwork)|"
    r"فين|اين|منين|(?:انهي|اي|ما) (?:ال)?(?:نموذج|استماره|طلب|اقرار|ورقه)|"
    r"(?:ممكن )?(?:تبعتلي|ابعتلي|توريني|وريني)|"
    r"(?:عايز|عاوز|محتاج|ممكن|اريد|ارغب في الحصول علي) (?:نسخه )?(?:ال)?(?:نموذج|استماره|طلب|اقرار|ورقه)|"
    r"(?:ازاي|كيف) (?:اقدم|اتقدم|انضم|اشترك|اسجل|اطلع|انسحب|الغي|اقدم الاقرار))\b"
)
_OTHER_FORM_CONTEXT = re.compile(
    r"\b(?:vat|value added tax|(?:ال)?قيمه المضافه|quarterly (?:tax )?return|"
    r"irs|hmrc|united states|united kingdom|france|canada|australia|"
    r"امريكا|فرنسا|كندا|بريطانيا|السعوديه|الامارات)\b"
)
_FORM_PURPOSES = (
    (re.compile(r"\b(?:join(?:ing)?|apply (?:for|to join)|applying (?:for|to join)|opt(?:ing)? in(?:to)?|"
                r"enroll?(?:ment)?|sign up|(?:ال)?انضمام|انضم|اشترك|الاشتراك|(?:ال|لل)تسجيل|اسجل|"
                r"اقدم (?:بيها )?علي (?:ال)?نظام|اتحاسب بالنظام (?:الضريبي )?المبسط|طلب الاستفاده|"
                r"elect simplified tax treatment|اول مره (?:اختار|اتحاسب)|اختيار الخضوع)\b"),
     ReviewedForm("1/10", 253, "نموذج 1/10 لطلب الانضمام للنظام الضريبي المبسط",
                  "Form 1/10, the application to join the simplified tax regime",
                  "طلب المحاسبة الضريبية وفقًا لنظام المحاسبة المبسط")),
    (re.compile(r"\b(?:withdraw(?:al|ing)?|opt(?:ing)? out|leav(?:e|ing)|exit(?:ing)?|"
                r"(?:go|switch|return) back to the (?:regular|standard) tax (?:system|regime)|"
                r"back to (?:the )?(?:ordinary|regular|standard) tax treatment|"
                r"(?:ال)?عدول|انسحب|الانسحاب|(?:ال)?خروج|اطلع من|"
                r"(?:ارجع|الرجوع|العوده) (?:\w+ ){0,5}(?:العاديه?|الاصليه?)|"
                r"يعيد المنشاه (?:\w+ ){1,6}المعامله الضريبيه العاديه)\b"),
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


def reviewed_form_by_number(number: str) -> ReviewedForm | None:
    return next((form for _, form in _FORM_PURPOSES if form.number == number), None)


_ETA_FORM_QUESTIONS = {
    "1/10": ("فين طلب الانضمام للنظام الضريبي المبسط؟", "Where can I find the application to join Egypt's simplified tax regime for small businesses?"),
    "1/11": ("فين نموذج الخروج من النظام الضريبي المبسط؟", "Where can I find the form to leave the simplified tax regime?"),
    "20": ("فين الإقرار السنوي للنظام الضريبي المبسط؟", "Where can I download the annual income tax return for a business in the simplified tax regime?"),
}


def simplified_form_answer(form: ReviewedForm) -> ReviewedAnswer:
    return ReviewedAnswer(
        form.source_id, form.source_id, form.url, form.title_ar, form.title_en, None,
        f"ده {form.title_ar} من دليل مصلحة الضرائب المصرية [1].",
        f"The Egyptian Tax Authority’s guide has {form.title_en} [1].",
        (form.excerpt,), _ETA_FORM_QUESTIONS[form.number],
    )


_SMALL_PROJECT_FORMS = {
    "25": r"\b(?:form 25|نموذج 25|(?:annual |income |tax |small business )+return|(?:ال)?اقرار)\b",
    "waiver": r"\b(?:waiv(?:er|e)|prior.years? relief|التجاوز|تجاوز|(?:ال|لل)?اعفاء من المحاسبه"
              r"(?: الضريبيه)? عن (?:السنوات|الفترات) السابقه)\b",
    "income-assessment": r"\b(?:income tax (?:law|assessment)|(?:standard|regular|ordinary) (?:income )?tax|"
                         r"(?:ال)?ضريبه (?:علي )?الدخل|قانون 91)\b",
    "msme-assessment": r"\b(?:assessment|محاسبه|المحاسبه)\b",
    "capital-gains": r"\b(?:capital gains?|الارباح الراسماليه|الربح الراسمالي)\b",
    "dividends": r"\b(?:dividends?|profit distributions?|توزيعات (?:ال)?ارباح)\b",
}
_SMALL_PROJECT_REPEALED = {
    "25": ("المادة 95", "Article 95"),
    "msme-assessment": ("المادتين 93 و94", "Articles 93 and 94"),
    "income-assessment": ("المواد 93 و94 و98", "Articles 93, 94 and 98"),
}
SMALL_PROJECT_FORM_IDS = tuple(f"eta-law152-2020-form-{key}" for key in _SMALL_PROJECT_FORMS)


def small_project_form_id(key: str, *, scoped: bool) -> str | None:
    """Resolve a form lookup in the ETA's Law 152/2020 series."""
    number = re.search(r"\b(?:form|(?:ال)?نموذج) (?:(?:no|number|رقم) )?(\d+)\b", key)
    if number:
        return "eta-law152-2020-form-25" if number[1] == "25" else None
    if not scoped or not (
        _FORM_LOOKUP.search(key) or re.search(
            r"\b(?:forms?|returns?|application|نموذج|النموذج|استماره|طلب المحاسبه)\b", key,
        )
    ):
        return None
    matches = [form for form, pattern in _SMALL_PROJECT_FORMS.items() if re.search(pattern, key)]
    if len(matches) > 1 and "msme-assessment" in matches:
        matches.remove("msme-assessment")
    return f"eta-law152-2020-form-{matches[0]}" if len(matches) == 1 else None


def small_project_form_answer(package: FacilitationPackage | None) -> ReviewedAnswer | None:
    if not package or package.source != "official" or package.document_type != "form":
        return None
    package = reviewed_corpus_package(package.id)
    if not package or package.document_type != "form":
        return None
    excerpts = tuple(passage for passage in package.details_ar.splitlines() if package.title_ar in passage)[:1]
    if not excerpts:
        return None
    form = package.id.removeprefix("eta-law152-2020-form-")
    reply_ar = f"ده «{package.title_ar}» من مجموعة مصلحة الضرائب لقانون تنمية المشروعات رقم 152 لسنة 2020 [1]."
    reply_en = f"The Egyptian Tax Authority’s Law 152/2020 collection has the “{package.title_en}” [1]."
    references = ()
    if form in _SMALL_PROJECT_REPEALED:
        articles_ar, articles_en = _SMALL_PROJECT_REPEALED[form]
        reply_ar += f" النموذج مرجع للفترات السابقة. المادة 15 من القانون رقم 6 لسنة 2025 ألغت {articles_ar} المشار إليها في النموذج [2]."
        reply_en += f" This is a historical reference. Article 15 of Law 6/2025 repealed {articles_en} of Law 152/2020, cited in the form [2]."
        references = (ReviewedAnswer(
            "eta-law-no-6-of-2025", "eta-law-no-6-of-2025",
            "https://www.eta.gov.eg/sites/default/files/2025-02/law_no.6.of_.2025.pdf#page=5",
            "المادة 15 من القانون رقم 6 لسنة 2025", "Article 15 of Law 6/2025", None,
            "", "", ("تلغى المواد أرقام (٨٥، ٨٦، ٨٧، ٩٣، ٩٤، ٩٥، ٩٦، ٩٧، ٩٨، ٩٩)",), (),
        ),)
    return ReviewedAnswer(
        package.id, package.id, package.source_url, package.title_ar, package.title_en, None,
        reply_ar, reply_en, excerpts, (), supporting_sources=references,
    )


ETA_REVIEWED_ANSWERS = (
    _SME, _DISPUTES, _VAT_CORRECTION, _PROCEDURES_CORRECTION, _INCOME_CORRECTION,
    replace(_DISPUTE_FORMS["tax"], questions=("فين نموذج إنهاء منازعة ضريبية؟", "Where can I download the tax dispute settlement form?")),
    replace(_DISPUTE_FORMS["customs"], questions=("فين نموذج إنهاء منازعة جمركية؟", "Where can I download the customs dispute settlement form?")),
    *(simplified_form_answer(form) for _, form in _FORM_PURPOSES),
)
_ETA_TOPIC_BY_QUESTION = {question_key(question): item.topic_id for item in ETA_REVIEWED_ANSWERS for question in item.questions}


def managed_eta_topic(key: str, inferred: str | None) -> str | None:
    return _ETA_TOPIC_BY_QUESTION.get(key) or inferred


def eta_topic_for_route(inferred: str | None) -> str | None:
    entry = _REVIEWED_TOPICS.get(inferred)
    return entry.topic_id if entry and entry is not _TRANSFER else None
