"""Server-owned context for following up on a tax conversation."""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import asdict, dataclass, field, replace
from datetime import date

from .models import ChatTurn
from .tax_answers import question_key
from .tax_dialogue import _subject as dialogue_subject
from .treasury import MONTH_NAMES_PATTERN, transaction_period


CONTEXT_MESSAGES = 8
_RESET = re.compile(r"^(?:new (?:topic|question)|(?:a )?different (?:topic|question)|سوال تاني|موضوع (?:تاني|جديد)|سوال جديد)\b")
_RESET_PREFIX = re.compile(r"^\s*(?:new (?:topic|question)|(?:a )?different (?:topic|question)|"
                           r"س[ؤو]ال (?:تاني|جديد)|موضوع (?:تاني|جديد))\b", re.I)
_EXTRA_SUBJECTS = {
    "treasury": r"treasury (?:bills?|bonds?)|t bills?|(?:اذون|سندات) الخزانه",
    "stamp": r"stamp (?:tax|dut(?:y|ies))|(?:ضريبه )?الدمغه",
    "investment": r"investment (?:law|tax|incentives?)|حوافز الاستثمار|الحوافز الاستثماريه|قانون الاستثمار",
    "levy": r"development levy|development fee|رسم (?:التنميه|تنميه الموارد)",
    "dispute": r"customs dispute|dispute settlement|(?:نزاع|منازعه) جمركيه",
}
_TRANSACTION = re.compile(r"\b(?:sold|sale|transfer|transaction|trade|بيع|بعت|معامله|تصرف|اتعملت|تمت)\b")
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_RELATIVE_DATE = r"yesterday|last (?:week|month|year)|(?:امبارح|امس)|(?:السنه|الشهر|الاسبوع) (?:اللي فات|الماضيه?|السابقه?)"
_RANGE = re.compile(r"\b(?:before|after|prior to|قبل|بعد)\b")
_DATE_FOLLOWUP = re.compile(
    r"^(?:(?:actually|sorry|correction|instead|i mean|what (?:if|about)|and|if|no|"
    r"طب|طيب|ولو|ولو كانت|لو|لا|قصدي|اقصد|تصحيح|في الحقيقه|بل)(?:\s|$))*"
    r"(?:(?:it|that|the (?:sale|transfer|transaction)|البيع|التصرف|المعامله|هي|هو|"
    r"was|happened|took place|تم|تمت|كان|كانت|حصل|حصلت|in|on|during|في|عام|سنه|بتاريخ|يوم) ){0,6}"
    rf"(?:(?:\d{{1,2}} (?:{MONTH_NAMES_PATTERN})|(?:{MONTH_NAMES_PATTERN})(?: \d{{1,2}})?) )?"
    r"(?:19|20)\d{2}(?: \d{1,2} \d{1,2})?$",
)
_RELATED = re.compile(
    r"^(?:(?:and |so |then |what about |what if |ولو |طب |طيب |وماذا عن )?"
    r"(?:when (?:do|must|should) (?:i|we) pay|(?:what s|what is) the (?:rate|payment deadline)|"
    r"(?:ادفع|اسدد) امتي|متي (?:ادفع|اسدد|يجب السداد)|ميعاد السداد ايه|النسبه كام|ما (?:هي )?النسبه))$",
)
_ORDINALS = (
    ("1", "1st", "first", "the first", "the first one", "option one", "option 1", "الاول", "الاولي", "الخيار الاول"),
    ("2", "2nd", "second", "the second", "the second one", "option two", "option 2", "الثاني", "الثانيه",
     "التاني", "التانيه", "الخيار الثاني", "الخيار التاني"),
    ("3", "3rd", "third", "the third", "the third one", "option three", "option 3", "الثالث", "الثالثه", "التالته"),
    ("4", "4th", "fourth", "the fourth", "the fourth one", "option four", "option 4", "الرابع", "الرابعه"),
)


@dataclass(frozen=True)
class Choice:
    ar: str
    en: str
    question: str = ""
    reference: str = ""
    aliases: tuple[str, ...] = ()

    def label(self, language: str) -> str:
        return self.ar if language == "ar" else self.en


CHOICES = {
    "property-tax": (
        Choice("الضريبة السنوية على العقارات المبنية", "Annual tax on buildings", "الضريبة على العقارات المبنية"),
        Choice("ضريبة التصرفات العقارية", "Property transfer tax", "property transfer tax"),
    ),
    "property": (
        Choice("الضريبة السنوية على العقارات المبنية", "Annual tax on buildings", "الضريبة على العقارات المبنية"),
        Choice("ضريبة التصرفات العقارية", "Property transfer tax", "property transfer tax"),
        Choice("ضريبة دخل الإيجار", "Tax on rental income", "rental income tax"),
    ),
    "built": (
        Choice("تقدير الضريبة السنوية", "Annual assessment", "How do I calculate the annual tax on buildings?"),
        Choice("إعفاء السكن الرئيسي", "Principal-home exemption", "Where can I check whether my main home is exempt from annual property tax?"),
        Choice("إقرار الضريبة العقارية", "Property declaration", "Where is the annual property tax declaration form?"),
    ),
    "dispute-form": (
        Choice("منازعة ضريبية", "Tax dispute", "Where can I download the tax dispute settlement form?",
               aliases=("tax", "ضريبية", "ضرائب")),
        Choice("منازعة جمركية", "Customs dispute", "Where can I download the customs dispute settlement form?",
               aliases=("customs", "جمركية", "جمارك")),
    ),
    "unit": (
        Choice("شقة في مبنى سكني", "Unit in a residential building", "Where is the declaration form for a residential flat?"),
        Choice("وحدة تجارية أو إدارية في مبنى مستقل", "Standalone commercial or administrative unit",
               "Where can I download the property tax form for a standalone commercial building?"),
    ),
    "rental_type": (
        Choice("إيجار مفروش", "Furnished rental", "How do I notify the tax office that I rent out a furnished apartment?"),
        Choice("إيجار محدد المدة", "Fixed-term rental", "How do I notify the tax office about my fixed-term rental income?"),
    ),
    "transfer": (
        Choice("نسبة الضريبة وميعاد السداد", "Rate and payment deadline", "property transfer tax rate"),
        Choice("حصة الملكية في منظومة التصرفات", "Ownership share in the transfer app",
               "How do I enter my ownership share in the property sale tax app?"),
    ),
    "simplified": (
        Choice("شروط النظام المبسط", "Eligibility", "What are the conditions of the simplified tax regime?"),
        Choice("نموذج الانضمام", "Form to join", "Where can I find the application to join the simplified tax regime?"),
        Choice("نموذج الخروج", "Form to leave", "Where can I find the form to leave the simplified tax regime?"),
        Choice("الإقرار السنوي", "Annual return", "Where can I download the annual income tax return for the simplified tax regime?"),
    ),
}


@dataclass(frozen=True)
class Fact:
    value: str
    turn_id: str


@dataclass(frozen=True)
class AnswerHandle:
    turn_id: str
    topic_id: str
    sources: tuple[str, ...]
    reference: str = ""


@dataclass(frozen=True)
class SessionMemory:
    subject: str | None = None
    anchor: str = ""
    facts: dict[str, Fact] = field(default_factory=dict)
    pending: tuple[Choice, ...] = ()
    last_answer: AnswerHandle | None = None
    awaiting_date: bool = False

    @classmethod
    def load(cls, row: dict) -> SessionMemory:
        answer = row.get("last_answer")
        return cls(
            row.get("subject"), row.get("anchor", ""),
            {key: Fact(**value) for key, value in row.get("facts", {}).items()},
            tuple(Choice(**{**value, "aliases": tuple(value.get("aliases", ()))}) for value in row.get("pending", ())),
            AnswerHandle(answer["turn_id"], answer["topic_id"], tuple(answer["sources"]),
                         answer.get("reference", "")) if answer else None,
            row.get("awaiting_date", False),
        )

    def dump(self) -> dict:
        return asdict(self)

    def choice(self, key: str) -> Choice | None:
        for i, aliases in enumerate(_ORDINALS[:len(self.pending)]):
            if key in aliases:
                return self.pending[i]
        # A label match has the same authority as selecting its ordinal.
        matching = [choice for choice in self.pending
                    if key in map(question_key, (choice.ar, choice.en, *choice.aliases))]
        return matching[0] if len(matching) == 1 else None

    def period(self) -> tuple[date, date] | None:
        fact = self.facts.get("transaction_date")
        if not fact or not fact.value:
            return None
        parts = tuple(map(int, fact.value.split("-")))
        if len(parts) == 1:
            return date(parts[0], 1, 1), date(parts[0], 12, 31)
        if len(parts) == 2:
            year, month = parts
            return date(year, month, 1), date(year, month, monthrange(year, month)[1])
        day = date(*parts)
        return day, day


def subject_for(key: str) -> str | None:
    for subject, pattern in _EXTRA_SUBJECTS.items():
        if re.search(r"\b(?:" + pattern + r")\b", key):
            return subject
    subject = dialogue_subject(key)
    return subject if subject != "mixed" else None


def subject_for_answer(topic_id: str) -> str | None:
    prefixes = (
        ("stamp-tax-", "stamp"), ("development-levy-", "levy"), ("treasury-", "treasury"),
        ("investment-", "investment"), ("vat-", "vat"), ("eta-law6-2025-", "simplified"),
        ("eta-decree-450-2026-", "dispute"), ("real-estate-rental-", "rental"),
        ("real-estate-transfer-", "transfer"), ("real-estate-", "built"),
    )
    if topic_id in {"simplified-regime-sme", "eta-law-no-152-of-2026", "eta-law-no-151-of-2026"}:
        return {"simplified-regime-sme": "simplified", "eta-law-no-152-of-2026": "dispute",
                "eta-law-no-151-of-2026": "transfer"}[topic_id]
    return next((subject for prefix, subject in prefixes if topic_id.startswith(prefix)), None)


def context_start(memory: SessionMemory, question: str, turn_id: str, today: date) -> tuple[SessionMemory, bool, bool]:
    """Start a topic and accept only bounded, attributable facts from the current user message."""
    key = question_key(question)
    subject = subject_for(key)
    reset = bool(_RESET.search(key) or (subject and memory.subject and subject != memory.subject
                                       and (subject != "property" or not memory.pending)))
    if reset:
        memory = SessionMemory()
    if subject and not memory.subject:
        memory = replace(memory, subject=subject, anchor=turn_id)
    fact_patterns = {
        "built": ("property_type", {
            "residential": r"residential|apartment building|(?:ال)?سكني(?:ه)?",
            "standalone": r"(?:standalone|stand alone|independent|مستقل(?:ه)?).*(?:commercial|administrative|تجاري|اداري)|"
                          r"(?:commercial|administrative|تجاري(?:ه)?|اداري(?:ه)?).*(?:standalone|stand alone|independent|مستقل(?:ه)?)",
        }),
        "rental": ("rental_type", {"furnished": r"furnished|مفروش(?:ه|ا)?",
                                   "fixed_term": r"fixed term|محدد(?:ه)? المده"}),
    }
    if memory.subject in fact_patterns and not re.search(r"\b(?:not|neither|مش|ليست?|غير)\b", key):
        name, patterns = fact_patterns[memory.subject]
        values = [value for value, pattern in patterns.items() if re.search(r"\b(?:" + pattern + r")\b", key)]
        if len(values) == 1:
            memory = replace(memory, facts={**memory.facts, name: Fact(values[0], turn_id)})
    if memory.subject not in {"transfer", "treasury"}:
        return memory, reset, False

    relative = re.search(rf"\b(?:{_RELATIVE_DATE})\b", key)
    is_followup = bool(not reset and (_DATE_FOLLOWUP.fullmatch(key) or (relative and len(key.split()) <= 7))
                       and not re.search(r"\b(?:law|decree|article|قانون|قرار|ماده)\b", key))
    explicit_date = (is_followup or (_TRANSACTION.search(key) and (relative or
                     re.search(r"\b(?:in|on|during|في|بتاريخ|عام|سنه|قبل|بعد|before|after) "
                               r"[^0-9]{0,16}(?:19|20)\d{2}\b", key))))
    if explicit_date:
        period = None if relative or _RANGE.search(key) else transaction_period(key, frozenset(), today)
        value = ""
        if period:
            start, end = period
            # Keep a normalized date range, never the user's unbounded message.
            value = (start.isoformat() if start == end else
                     str(start.year) if start.month == 1 and end.month == 12 else start.strftime("%Y-%m"))
        memory = replace(memory, facts={**memory.facts, "transaction_date": Fact(value, turn_id)})
    return memory, reset, is_followup


def related_payment(question: str) -> bool:
    return bool(_RELATED.fullmatch(question_key(question)))


def strip_topic_request(question: str) -> str:
    prefix = _RESET_PREFIX.match(question)
    if not prefix:
        return question
    remaining = question[prefix.end():].lstrip(" .:,،!-")
    sections = re.split(r"[,،:.]\s*", remaining, maxsplit=1)
    if (len(sections) == 2 and re.match(r"^(?:عن|about)\b", sections[0], re.I)
            and len(sections[0].split()) <= 5 and not _YEAR.search(question_key(sections[0]))
            and subject_for(question_key(sections[0])) == subject_for(question_key(sections[1]))
            and subject_for(question_key(sections[1])) is not None):
        return sections[1]
    return remaining


def turn_context(turn: ChatTurn) -> dict:
    return {"role": turn.role, "content": turn.content, "lang": turn.lang, "matched_ids": turn.matched_ids}
