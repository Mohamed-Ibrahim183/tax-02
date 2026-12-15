"""Server-owned context for following up on a tax conversation."""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from typing import Literal

from .models import ChatTurn
from .tax_answers import question_key
from .tax_dialogue import RESIDENTIAL_PROPERTY, STANDALONE_PROPERTY, _subject as dialogue_subject
from .treasury import MONTH_NAMES_PATTERN, transaction_period


CONTEXT_MESSAGES = 8
ASSESSMENT_FIELDS = frozenset({"assessed_rent", "taxable_base", "annual_tax_due"})
_RESET = re.compile(r"^(?:new (?:topic|question)|(?:a )?different (?:topic|question)|سوال تاني|موضوع (?:تاني|جديد)|سوال جديد)\b")
_RESET_PREFIX = re.compile(r"^\s*(?:new (?:topic|question)|(?:a )?different (?:topic|question)|"
                           r"س[ؤو]ال (?:تاني|جديد)|موضوع (?:تاني|جديد))\b", re.I)
_RESUME = re.compile(r"^(?:back to|return to|going back to|نرجع|ارجع|بالرجوع)\b")
_NEGATION = re.compile(r"\b(?:not|neither|isn t|wasn t|isnt|wasnt|مش|ليست?|غير|موش)\b")
_NON_RESIDENTIAL = re.compile(r"\b(?:non residential|غير سكني(?:ه)?)\b")
_DATE_ALTERNATIVE = re.compile(r"\b(?:or|او|ام)\b")
_EXTRA_SUBJECTS = {
    "treasury": r"treasury (?:bills?|bonds?)|t bills?|(?:اذون|سندات) الخزانه",
    "stamp": r"stamp (?:tax|dut(?:y|ies))|(?:ضريبه )?الدمغه",
    "investment": r"investment (?:law|tax|incentives?)|حوافز الاستثمار|الحوافز الاستثماريه|قانون الاستثمار",
    "levy": r"development levy|development fee|رسم (?:التنميه|تنميه الموارد)",
    "dispute": r"customs dispute|dispute settlement|(?:نزاع|منازعه) جمركيه",
}
_TRANSACTION = re.compile(r"\b(?:sold|sale|transfer|transaction|trade|"
                          r"(?:[وف]?ال)?(?:بيع|معامله|تصرف)|بعت|اتعملت|تمت)\b")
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
_OPTION_PREFIX = re.compile(r"^(?:(?:the )?option|الخيار|الاختيار)\b")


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
class FactObservation:
    value: str
    status: Literal["confirmed", "withdrawn", "conflicting", "unknown"]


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
    prior_dates: dict[str, Fact] = field(default_factory=dict)
    prior_assessment: dict[str, Fact] = field(default_factory=dict)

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
            {key: Fact(**value) for key, value in row.get("prior_dates", {}).items()},
            {key: Fact(**value) for key, value in row.get("prior_assessment", {}).items() if key in ASSESSMENT_FIELDS},
        )

    def dump(self) -> dict:
        return asdict(self)

    def without_topic(self) -> SessionMemory:
        prior_dates = self.prior_dates
        if self.subject in {"transfer", "treasury"} and "transaction_date" in self.facts:
            prior_dates = {**prior_dates, self.subject: self.facts["transaction_date"]}
        prior_assessment = self.prior_assessment
        if self.subject == "built":
            prior_assessment = {name: fact for name, fact in self.facts.items() if name in ASSESSMENT_FIELDS}
        return SessionMemory(prior_dates=prior_dates, prior_assessment=prior_assessment)

    def choice(self, key: str) -> Choice | None:
        for i, aliases in enumerate(_ORDINALS[:len(self.pending)]):
            if key in aliases:
                return self.pending[i]
        # A label match has the same authority as selecting its ordinal.
        matching = [choice for choice in self.pending
                    if key in map(question_key, (choice.ar, choice.en, *choice.aliases))]
        return matching[0] if len(matching) == 1 else None

    def awaiting_property_choice(self, key: str) -> bool:
        """Keep an unresolved tax choice open across an unrecognized option or date correction."""
        return (self.pending in (CHOICES["property-tax"], CHOICES["property"])
                and topic_request(key) == "ordinary" and not subject_for(key)
                and bool(_OPTION_PREFIX.match(key) or _DATE_FOLLOWUP.fullmatch(key)))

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


def topic_request(key: str) -> Literal["new", "resume", "ordinary"]:
    if _RESET.search(key):
        return "new"
    if _RESUME.search(key):
        return "resume"
    return "ordinary"


def context_start(memory: SessionMemory, question: str, turn_id: str, today: date) -> tuple[SessionMemory, bool, bool]:
    """Start a topic and accept only bounded, attributable facts from the current user message."""
    key = question_key(question)
    subject = subject_for(key)
    request = topic_request(key)
    fresh = request == "new"
    reset = bool(fresh or (subject and memory.subject and subject != memory.subject
                                       and (subject != "property" or not memory.pending)))
    if reset:
        memory = memory.without_topic()
    if subject and not memory.subject:
        memory = replace(memory, subject=subject, anchor=turn_id)
        prior_date = memory.prior_dates.get(subject)
        if prior_date and fresh:
            memory = replace(memory, prior_dates={name: fact for name, fact in memory.prior_dates.items()
                                                  if name != subject})
        elif prior_date:
            # An explicit return resumes the earlier transaction. An implicit
            # return could concern a different one and needs a date.
            fact = prior_date if request == "resume" else Fact("", turn_id)
            memory = replace(memory, facts={"transaction_date": fact})
        if subject == "built" and request == "resume":
            memory = replace(memory, facts={**memory.facts, **memory.prior_assessment})
        elif subject == "built":
            memory = replace(memory, prior_assessment={})

    observations, date_followup = observe_user_facts(key, memory.subject, today, reset=reset)
    if observations:
        facts = {name: Fact(observation.value, turn_id) for name, observation in observations.items()}
        invalidated_type = any(not fact.value for name, fact in facts.items() if name != "transaction_date")
        memory = replace(memory, facts={**memory.facts, **facts},
                         last_answer=None if invalidated_type else memory.last_answer)
    return memory, reset, date_followup


def observe_user_facts(
    key: str, subject: str | None, today: date, *, reset: bool = False,
) -> tuple[dict[str, FactObservation], bool]:
    """Extract normalized updates from this turn alone, without consulting saved facts."""
    fact_patterns = {
        "built": ("property_type", {
            "residential": RESIDENTIAL_PROPERTY,
            "standalone": rf"(?:{STANDALONE_PROPERTY}).*(?:commercial|administrative|تجاري|اداري)|"
                          rf"(?:commercial|administrative|تجاري(?:ه)?|اداري(?:ه)?).*(?:{STANDALONE_PROPERTY})|"
                          r"separate(?: \w+){0,3} (?:commercial|administrative) building",
        }),
        "rental": ("rental_type", {"furnished": r"furnished|مفروش(?:ه|ا)?",
                                   "fixed_term": r"fixed term|محدد(?:ه)? المده"}),
    }
    if subject in fact_patterns:
        name, patterns = fact_patterns[subject]
        values = [value for value, pattern in patterns.items() if re.search(r"\b(?:" + pattern + r")\b", key)]
        if values:
            fact_key = _NON_RESIDENTIAL.sub(" ", key) if name == "property_type" else key
            if fact_key != key:
                values = [value for value in values if re.search(r"\b(?:" + patterns[value] + r")\b", fact_key)]
            if len(values) > 1:
                return {name: FactObservation("", "conflicting")}, False
            if not values or _NEGATION.search(fact_key):
                return {name: FactObservation("", "withdrawn")}, False
            return {name: FactObservation(values[0], "confirmed")}, False
    if subject not in {"transfer", "treasury"}:
        return {}, False

    relative = re.search(rf"\b(?:{_RELATIVE_DATE})\b", key)
    years = _YEAR.findall(key)
    instrument = re.search(r"\b(?:law|decree|article|قانون|قرار|ماده)\b", key)
    competing = bool(not instrument and years and (len(years) > 1 or _DATE_ALTERNATIVE.search(key)))
    withdrawn = bool(not instrument and years and _NEGATION.search(key))
    uncertain = competing or withdrawn
    is_followup = bool(not reset and not instrument and (
        _DATE_FOLLOWUP.fullmatch(key) or (relative and len(key.split()) <= 7) or uncertain
    ))
    explicit_date = (is_followup or (_TRANSACTION.search(key) and (relative or
                     re.search(r"\b(?:in|on|during|في|بتاريخ|عام|سنه|قبل|بعد|before|after) "
                               r"[^0-9]{0,16}(?:19|20)\d{2}\b", key))))
    if explicit_date:
        period = None if uncertain or relative or _RANGE.search(key) else transaction_period(key, frozenset(), today)
        value = ""
        if period:
            start, end = period
            # Keep a normalized date range, never the user's unbounded message.
            value = (start.isoformat() if start == end else
                     str(start.year) if start.month == 1 and end.month == 12 else start.strftime("%Y-%m"))
        status = "confirmed" if value else "conflicting" if competing else "withdrawn" if withdrawn else "unknown"
        return {"transaction_date": FactObservation(value, status)}, is_followup
    return {}, is_followup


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
