"""Resolve a tax topic, requested action and missing facts from recent user turns."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .tax_answers import ANNUAL_PROPERTY, ANNUAL_PROPERTY_OVERVIEWS, is_ambiguous_property, question_key


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + pattern + r")\b")


_SUBJECTS = {
    "rental": _words(r"rental income|rent income|income from rent(?:ing)?|furnished letting|دخل الايجار|"
                     r"ايراد(?:ات)? (?:الايجار|التاجير)|(?:ال)?ثروه العقاريه|"
                     r"تاجير (?:العقار|الشقه) مفروش\w*|(?:با?جر|موجر|ماجر) (?:الشقه|شقتي|العقار) مفروش\w*"),
    "transfer": _words(r"(?:property|real estate) (?:sale|transfer)|sale of (?:a |the )?(?:flat|property|apartment|house)|"
                       r"(?:sold|selling|sell) (?:\w+ ){0,4}(?:flat|property|apartment|house)|"
                       r"(?:ال)?تصرفات العقاريه|(?:بيع|بعت|بعنا) (?:ال)?(?:عقار(?:ات)?|شقه|شقق)"),
    "built": _words(r"built propert(?:y|ies)|tax on buildings|(?:annual |yearly )?(?:real estate|property) tax|"
                    r"real estate tax authority (?:forms?|declarations?)|"
                    r"(?:ال|لل)?عوايد|العوائد|(?:ال)?ضرايب العقاريه|(?:ال)?ضرائب العقاريه|"
                    r"(?:(?:[وب]?ال)|لل)ضريبه العقاريه|العقارات المبنيه|"
                    r"annual tax declaration (?:for|applies to) (?:a )?standalone (?:commercial|administrative) property"),
    "simplified": _words(r"simplified (?:small business )?(?:tax |taxation )?(?:regime|scheme|system|treatment)|simplified taxation|"
                          r"(?:[وبل]?ال|لل)?نظام (?:(?:الضريبي|الضرايب|المحاسبه(?: الضريبيه)?) )?المبسط(?:ه)?|"
                          r"(?:ال|لل)(?:محاسبه|معامله) (?:الضريبيه )?المبسطه|(?:ال|لل)حساب (?:الضريبي )?المبسط"),
    "dispute": _words(r"tax dispute(?:s| settlement)?|(?:ال)?منازعات الضريبيه|انهاء المنازعات"),
    "vat": _words(r"vat|value added tax|القيمه المضافه"),
    "payroll": _words(r"payroll|salary tax|(?:ضريبه )?المرتبات|ضريبه الاجور"),
    "invoicing": _words(r"e invoic(?:e|ing)|electronic invoice|e receipt|(?:ال)?فاتوره الالكترونيه|(?:ال)?ايصال الالكتروني"),
    "income": _words(r"income tax|(?:ال)?ضريبه علي الدخل|ضريبه الدخل"),
}
_ACTIONS = {
    "form": _words(r"forms?|declarations?|which return|(?:ال)?نموذج|(?:ال)?استماره|(?:ال)?اقرار(?:ات)?"),
    "deadline": _words(r"deadlines?|extensions?|extended|due date|last day|when (?:do|is|must|can)|"
                       r"end of (?:the )?(?:extra time|filing period)|"
                       r"ميعاد|موعد|امتي|متي|مهله|المد|(?:ال)?تمديد"),
    "amount": _words(r"how much|what rate|(?:tax |annual )?rates?|how (?:is|do i calculate)|how to calculate|"
                     r"work out (?:the )?annual assessment|annual assessment|"
                     r"كام|قد ايه|نسبه|سعر الضريبه|احسب|(?:ال)?احتساب|بيتحسب|بتتحسب"),
    "exemption": _words(r"exempt(?:ion|ions)?|tax free|معف(?:ي(?:ين|ون)?|اه|يه|يين|يون)|"
                        r"(?:ال)?اعفاء(?:ات)?|تتعفي"),
    "share": _words(r"ownership share|seller s share|ownership percentage|my share|نصيبي|"
                    r"(?:نصيب(?:ين|نا)?|حصتي|حصتنا) من الملكيه|حصه المتصرف|نسبه ملكيتي|"
                    r"(?:حصه|نسبه) ملكيه (?:ال)?(?:بايع|بائع|متصرف)"),
    "report": _words(r"report(?:ing)?|notif(?:y|ication)|declare|ابلغ|اخطر|اخطار|الابلاغ|ابلاغ"),
    "legal_text": _words(r"official gazette|gazette issue|text of (?:the )?law|الجريده الرسميه|نص القانون"),
    "eligibility": _words(r"eligib(?:le|ility)|qualif(?:y|ies|ication)|requirements?|conditions|"
                          r"شروط|مؤهل|ينطبق|مين ينفع|(?:الحد الاقصي|سقف) (?:لحجم|رقم|حجم) الاعمال|"
                          r"(?:annual )?turnover (?:ceiling|cap|limit)"),
    "join": _words(r"join|enrol|enroll|sign up|opt in|apply to join|الانضمام|انضم|اشترك|انضمام"),
    "leave": _words(r"leave|withdraw|opt out|exit|العدول|انسحب|الخروج|اطلع|ارجع"),
    "annual_return": _words(r"(?:annual|yearly) (?:income )?(?:tax )?(?:return|declaration)|الاقرار (?:الضريبي )?السنوي|اقرار اخر السنه"),
}
_UNIT = _words(r"flat|apartment|condo|house|(?:[وبل]?ال)?شقه|شقتي|منزل")
_LANDLORD = _words(r"rent(?:ing)? (?:it |(?:my|the|our) (?:flat|apartment) )?out|"
                   r"(?:i|we) (?:let|lease) it out|ماجر(?:ها|ه)?|باجر(?:ها|ه)?|اؤجر(?:ها)?|موجر(?:ها|ه)?")
_ANNUAL = _words(r"per year|a year|each year|annually|annual|(?:في|كل) السنه|سنويا|السنويه|العوايد|العوائد")
_ASSESSMENT_VALUE = _words(r"assessed (?:annual )?rental value|ب?القيمه الايجاريه (?:السنويه )?المقدره")
_FURNISHED = _words(r"furnished|fixed term|مفروش(?:ه|ا)?|محدد(?:ه)? المده")
_HOME = _words(r"(?:main|primary|principal) (?:home|residence)|live in|سكن (?:رئيسي|خاص)|"
               r"(?:ال)?مسكن الرئيسي|السكن الرئيسي|ساكن")
RESIDENTIAL_PROPERTY = r"residential|apartment building|(?:ال)?سكني(?:ه)?|عماره شقق"
_RESIDENTIAL = _words(RESIDENTIAL_PROPERTY)
STANDALONE_PROPERTY = r"standalone|stand alone|independent|separate(?: \w+){0,4} building|مستقل(?:ه)?|لوحده"
_STANDALONE = _words(STANDALONE_PROPERTY)
_COMMERCIAL = _words(r"commercial|administrative|تجاري(?:ه)?|اداري(?:ه)?")
_LOOKUP = _words(r"where|which|download|link|send me|i need|فين|منين|انهي|انزل|هات|محتاج")
_EDGE_CASE = _words(r"inherit(?:ed|ance)?|gift|siblings?|sister|brother|exceptions?|nonresident|"
                    r"ميراث|ورث(?:ت)?|هبه|اختي|اخويا|اخواتي|الاقارب|استثناء|غير مقيم")
_FOREIGN = _words(r"france|canada|united states|uk|irs|hmrc|saudi arabia|uae|"
                  r"فرنسا|كندا|امريكا|بريطانيا|السعوديه|الامارات")
_TOPIC_RESET = _words(r"different question|new topic|switch topics?|سؤال تاني|موضوع تاني")
_FORM_SPECIAL_CASE = _words(r"factory|industrial|hotel|tourism|petroleum|mixed use|multiple (?:units|properties)|"
                            r"مصنع|صناعي(?:ه)?|فندق|سياحي(?:ه)?|بترولي(?:ه)?|اكتر من وحده")

QUESTIONS = {
    "property": ("بتسأل عن الضريبة السنوية على العقار، ولا عن البيع والتصرف فيه، ولا عن دخل الإيجار؟",
                 "Is this about annual tax on the property, tax on a sale or transfer, or tax on rental income?"),
    "built": ("محتاج تعرف إزاي بيتحسب المبلغ السنوي، ولا بتدور على الإعفاء أو الإقرار؟",
              "Do you need the annual assessment, the principal-home exemption, or help with the declaration?"),
    "unit": ("الوحدة في عمارة سكنية، ولا هي وحدة تجارية أو إدارية في مبنى مستقل؟",
             "Is the unit in a residential building or in a standalone commercial or administrative building?"),
    "rental": ("الإيجار مفروش ولا لمدة محددة؟ وهل سؤالك عن إخطار المأمورية ولا عن حساب الضريبة على الدخل؟",
               "Is the rental furnished or for a fixed term? Are you asking how to notify the tax office or how to calculate income tax?"),
    "rental_type": ("الإيجار مفروش ولا لمدة محددة؟", "Is the rental furnished or for a fixed term?"),
    "transfer": ("بتسأل عن نسبة الضريبة وميعاد السداد، ولا عن تسجيل نصيبك في تطبيق التصرفات العقارية؟",
                 "Are you asking about the tax rate and payment deadline, or your ownership share in the transfer app?"),
    "simplified": ("بتسأل عن شروط النظام المبسط، ولا نموذج الانضمام أو الخروج أو الإقرار السنوي؟",
                   "Do you need the simplified regime’s eligibility rules, or the form to join, leave, or file the annual return?"),
    "dispute": ("بتسأل عن آخر ميعاد لإنهاء المنازعات وفق القانون ١٥٢ لسنة ٢٠٢٦؟ لو تقصد إجراء مختلف، قلّي نوع النزاع.",
                "Are you asking about the deadline under Law 152 of 2026? If you mean a different procedure, tell me the type of dispute."),
    "vat": ("سؤالك عن تسجيل القيمة المضافة، ولا الإقرار، ولا رد الضريبة؟",
            "Is your VAT question about registration, filing a return, or a refund?"),
    "payroll": ("سؤالك عن احتساب ضريبة المرتبات، ولا الإقرار، ولا التسوية السنوية؟",
                "Is your payroll-tax question about calculating tax, filing a return, or the annual reconciliation?"),
    "invoicing": ("بتسأل عن الفاتورة الإلكترونية بين الشركات، ولا الإيصال الإلكتروني للمستهلك؟",
                 "Are you asking about electronic invoices for business transactions or electronic receipts for consumers?"),
    "income": ("سؤالك عن إقرار ضريبة الدخل، ولا التسجيل، ولا معاملة نوع دخل معيّن؟",
               "Is your income-tax question about filing, registration, or a particular type of income?"),
}

SEMANTIC_TOPICS = {
    "built": "Annual tax on owning Egyptian buildings, home assessment and property declaration / الضريبة السنوية على العقارات المبنية والعوايد",
    "rental": "Egyptian income tax on renting out a property and notifying the tax office / إيرادات تأجير العقارات وإخطار مأمورية الضرائب",
    "transfer": "Egyptian tax on selling or transferring a property / ضريبة التصرفات العقارية عند البيع",
    "simplified": "Egyptian simplified tax regime for small businesses / المحاسبة الضريبية المبسطة للمشروعات الصغيرة",
    "dispute": "Egyptian tax dispute settlement or tax appeal / تسوية المنازعات والطعون الضريبية",
    "vat": "Egyptian VAT registration, VAT return and refunds / تسجيل وإقرار ورد ضريبة القيمة المضافة",
    "payroll": "Egyptian salary tax, withholding from employees and payroll returns / ضرائب المرتبات والأجور والتسوية السنوية",
    "invoicing": "Egyptian electronic invoices and receipts / منظومة الفاتورة والإيصال الإلكتروني",
    "income": "Egyptian personal and business income tax / ضريبة الدخل للأفراد والشركات",
}
_TAX_CUE = _words(r"tax(?:es|ation)?|levy|(?:ال)?ضريب(?:ه|يه)|(?:ال)?ضرائب|(?:ال)?ضرايب|جبايه")


@dataclass(frozen=True)
class TaxDialogue:
    answer: str | None = None
    form_number: str | None = None
    clarification: str | None = None


def _subject(key: str) -> str | None:
    if is_ambiguous_property(key):
        return "property"
    hits = [topic for topic, pattern in _SUBJECTS.items() if pattern.search(key)]
    if "rental" in hits or "simplified" in hits or "payroll" in hits:
        hits = [topic for topic in hits if topic != "income"]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return "property" if set(hits) <= {"built", "rental", "transfer"} else "mixed"
    return "built" if ANNUAL_PROPERTY.search(key) else None


def tax_actions(key: str) -> set[str]:
    return {name for name, pattern in _ACTIONS.items() if pattern.search(key)}


_OVERVIEW = _words(r"in general|general overview|big picture|from the beginning|"
                   r"walk me through (?:my|the) options|what are (?:my|the) options|"
                   r"بشكل عام|بصفه عامه|من الاول|الخطوط العريضه|ايه الخيارات|ما (?:هي )?الخيارات")
_GEOGRAPHIC_SCOPE = _words(r"geograph\w*|governorates?|locations?|المحافظات|محافظات|النطاق (?:المكاني|الجغرافي)")


def is_broad_overview(key: str) -> bool:
    return bool(_OVERVIEW.search(key) and not _GEOGRAPHIC_SCOPE.search(key) and not tax_actions(key))


def has_transfer_exception(key: str) -> bool:
    return bool(_EDGE_CASE.search(key))


def _recent_context(history: list[dict], topic: str | None) -> tuple[str | None, list[str]]:
    """Read recent user facts without carrying them across an explicit topic change."""
    earlier = []
    for turn in reversed(history[-12:]):
        if turn.get("role") != "user":
            continue
        key = question_key(turn.get("content", "").split(" [attached:", 1)[0])
        prior = _subject(key)
        if prior and topic and prior not in (topic, "property"):
            break
        if _TOPIC_RESET.search(key) or _FOREIGN.search(key):
            break
        if prior and not topic:
            topic = prior
        earlier.append(key)
    return topic, earlier


def tax_dialogue(key: str, history: list[dict], *, following_property_question: bool = False,
                 property_type: str | None = None, rental_type: str | None = None) -> TaxDialogue:
    if key in ANNUAL_PROPERTY_OVERVIEWS:
        return TaxDialogue(answer="assessment")
    if _FOREIGN.search(key):
        return TaxDialogue()
    current = _subject(key)
    actions = tax_actions(key)
    fresh = _TOPIC_RESET.search(key)
    last = history[-1] if history else {}
    asked = next((topic for topic, texts in QUESTIONS.items()
                  if last.get("role") == "assistant" and any(last.get("content", "").endswith(text) for text in texts)), None)
    prompted_topic = {"unit": "built", "rental_type": "rental"}.get(asked, asked)
    if current == "income" and prompted_topic == "simplified" and "annual_return" in actions and not fresh:
        current = None
    topic, earlier = _recent_context([] if fresh else history, current or (None if fresh else prompted_topic))
    context = " ".join([key, *earlier])
    rented_unit = _UNIT.search(context) and _LANDLORD.search(context)
    if following_property_question and not current and topic is None:
        topic = "property"
    if not current and rented_unit and ((actions and _ANNUAL.search(key)) or following_property_question):
        if topic is None or topic == "property":
            topic = "built"
    if topic in (None, "mixed"):
        return TaxDialogue()
    if current is None and not actions and not (
        _UNIT.search(key) or _LANDLORD.search(key) or _FURNISHED.search(key) or _RESIDENTIAL.search(key)
        or _COMMERCIAL.search(key) or _HOME.search(key) or _ASSESSMENT_VALUE.search(key)
    ):
        return TaxDialogue()
    # Property details alone do not repeat an earlier request for the transfer rate.
    if current is None and not actions and topic != "transfer":
        actions = next((found for text in earlier if (found := tax_actions(text))), set())
    if topic == "property":
        return TaxDialogue(clarification="property")
    if topic == "built":
        if "legal_text" in actions and re.search(r"\b3 (?:of|لسنه) 2026\b", context):
            return TaxDialogue(answer="gazette")
        if {"form", "deadline"} <= actions:
            years = next((found for text in [key, *earlier] if (found := set(re.findall(r"\b20\d{2}\b", text)))), set())
            return TaxDialogue(answer="filing_extension") if not years or years == {"2026"} else TaxDialogue()
        if "form" in actions and "exemption" not in actions and not _FORM_SPECIAL_CASE.search(context):
            if property_type is not None:
                if not property_type:
                    return TaxDialogue(clarification="unit")
                return TaxDialogue(answer={"standalone": "commercial_form", "residential": "residential_form"}[property_type])
            unit = next((text for text in [key, *earlier] if _RESIDENTIAL.search(text) or _COMMERCIAL.search(text)), "")
            if _STANDALONE.search(unit) and _COMMERCIAL.search(unit):
                return TaxDialogue(answer="commercial_form")
            if _RESIDENTIAL.search(unit):
                return TaxDialogue(answer="residential_form")
            return TaxDialogue(clarification="unit")
        if "exemption" in actions and _HOME.search(context) and not _EDGE_CASE.search(context):
            return TaxDialogue(answer="principal_exemption")
        if "exemption" not in actions and ("amount" in actions or (rented_unit and following_property_question)
                                            or _ASSESSMENT_VALUE.search(key)) and not _EDGE_CASE.search(context):
            return TaxDialogue(answer="assessment_notice" if _ASSESSMENT_VALUE.search(context) else "assessment")
        return TaxDialogue(clarification="built") if actions else TaxDialogue()
    if topic == "rental":
        if "report" in actions:
            furnished = rental_type == "furnished" if rental_type is not None else _FURNISHED.search(context)
            return TaxDialogue(answer="rental_notification") if furnished else TaxDialogue(clarification="rental_type")
        return TaxDialogue(clarification="rental") if not actions else TaxDialogue()
    if topic == "transfer":
        if "share" in actions:
            return TaxDialogue(answer="ownership_share")
        if actions & {"amount", "deadline"} and not _EDGE_CASE.search(context) and "exemption" not in actions:
            return TaxDialogue(answer="transfer_rate")
        return TaxDialogue(clarification="transfer") if not actions else TaxDialogue()
    if topic == "simplified":
        form_actions = actions & {"join", "leave", "annual_return"}
        if (len(form_actions) == 1 and not actions & {"deadline", "exemption", "eligibility"}
                and ("form" in actions or _LOOKUP.search(key) or current is None)):
            return TaxDialogue(form_number={"join": "1/10", "leave": "1/11", "annual_return": "20"}[next(iter(form_actions))])
        if "eligibility" in actions:
            return TaxDialogue(answer="simplified_eligibility")
        return TaxDialogue(clarification="simplified") if not actions or "form" in actions else TaxDialogue()
    if topic == "dispute" and "deadline" in actions and re.search(r"\b152 (?:of|لسنه) 2026\b", context):
        return TaxDialogue(answer="dispute_deadline")
    return TaxDialogue(clarification=topic) if not actions else TaxDialogue()


def clarification(topic: str, language: str) -> str:
    ar, en = QUESTIONS[topic]
    return ar if language == "ar" else en


def semantic_topics(key: str) -> dict[str, str]:
    """Only propose a clarification for tax questions outside the lexical routes."""
    if _subject(key) or _FOREIGN.search(key) or not _TAX_CUE.search(key):
        return {}
    return SEMANTIC_TOPICS
