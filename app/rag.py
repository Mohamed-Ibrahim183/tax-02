"""Bilingual tax answers from reviewed provisions, plus a separate hybrid search index."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from functools import cached_property
from statistics import median
from threading import RLock
from typing import Literal

from .embeddings import EmbeddingProvider, Qwen3Embedder, cosine_many, get_provider
from .income_tax import INCOME_LAW, INCOME_LAW_ID, INCOME_REGULATIONS, INCOME_REGULATIONS_ID, income_provision
from .investment import investment_answer
from .language import ARABIC_LETTER, LATIN_LETTER, detect_lang
from .llm_adapter import FollowupIntent, LLMAdapter, NullAdapter, model_of
from .models import DocumentChunk, FacilitationPackage
from .property_answers import (managed_property_topic, matches_reviewed_property_source, reviewed_property_answer,
                               reviewed_property_scope)
from .property_search import matches_property_source, property_source
from .reviewed_answers import MANAGED_ETA_PREFIX, MANAGED_PROPERTY_PREFIX, build_reply, cites_reviewed_sources
from .semantic_answers import (ReviewedQuestionRanker, builtin_reference, is_property_assessment_reference, match_reviewed_answer,
                               restate_reviewed_answer, select_reviewed_answer)
from .session_context import CHOICES, Choice, SessionMemory, subject_for, topic_request
from .store import Store
from .stamp_levy import stamp_levy_answer
from .tax_dialogue import (SEMANTIC_TOPICS, TaxDialogue, clarification, has_transfer_exception, is_broad_overview,
                           semantic_topics, tax_actions, tax_dialogue)
from .vat_amendments import vat_amendment_answer
from .treasury import treasury_answer, treasury_citation, treasury_period_needs_date
from .tax_answers import (ANNUAL_CHOICE, ANNUAL_PROPERTY, ANNUAL_PROPERTY_OVERVIEWS, ANNUAL_PROPERTY_REPLY,
                          DISPUTE_FORM_QUESTION, DISPUTE_INSTRUMENTS, PROPERTY_QUESTION, TRANSFER_CHOICE,
                          ReviewedAnswer, ReviewedForm, dispute_form_request, eta_topic_for_route, gazette_correction,
                          is_ambiguous_property, is_dispute_deadline_request,
                          managed_eta_topic, matches_dispute_form, question_key, reviewed_answer,
                          reviewed_filing_guidance, reviewed_form_by_number, reviewed_form_request, simplified_form_answer,
                          small_project_form_answer, small_project_form_id)

# --------------------------------------------------------------------------
# Normalization
# --------------------------------------------------------------------------
_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_WORD = re.compile(r"\w+", re.UNICODE)
_HAS_AR = re.compile(r"[\u0600-\u06FF]")

_AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
_AR_SUFFIXES = ("ات", "ون", "ين")


def _ar_chars(s: str) -> str:
    s = _DIACRITICS.sub("", s)
    s = re.sub("[إأآٱ]", "ا", s)
    return s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")


def _stem_ar(tok: str) -> str:
    t = _ar_chars(tok)
    for p in _AR_PREFIXES:
        if t.startswith(p) and len(t) - len(p) >= 3:
            t = t[len(p):]
            break
    for s in _AR_SUFFIXES:
        if t.endswith(s) and len(t) - len(s) >= 3:
            t = t[: -len(s)]
            break
    if t.endswith("ه") and len(t) >= 4:
        t = t[:-1]
    if t.endswith("ي") and len(t) >= 5:
        t = t[:-1]
    return t


# Egyptian colloquial / verb forms -> MSA noun stems used in the knowledge base.
_COLLOQUIAL_RAW = {
    "ضرايب": "ضريبة", "الضرايب": "ضريبة", "ضريبه": "ضريبة", "مشاريع": "مشروعات", "مشروعي": "مشروع",
    "ازاي": "كيف", "إزاي": "كيف", "ايه": "ماذا", "إيه": "ماذا", "فين": "اين", "ليه": "لماذا",
    "عايز": "اريد", "عاوز": "اريد", "عايزه": "اريد", "عاوزه": "اريد", "نفسي": "اريد", "دلوقتي": "الان",
    "اسجل": "تسجيل", "سجل": "تسجيل", "اسجله": "تسجيل", "اسجلها": "تسجيل", "اتسجل": "تسجيل", "سجلت": "تسجيل",
    "اقدم": "تقديم", "اقدّم": "تقديم", "قدم": "تقديم", "اعدل": "تعديل", "عدل": "تعديل", "عدلت": "تعديل",
    "اصحح": "تصحيح", "صحح": "تصحيح", "اسدد": "سداد", "ادفع": "سداد", "دفع": "سداد", "ادفعها": "سداد",
    "اتاخرت": "تاخير", "اتأخرت": "تاخير", "اتاخر": "تاخير", "متاخر": "تاخير", "متأخرة": "تاخير",
    "استرد": "استرداد", "ارجع": "استرداد", "انهي": "انهاء", "انهى": "انهاء", "اسوي": "تسويه", "اسوّي": "تسويه",
    "خلصت": "انتهاء", "خلصت": "انتهاء", "انتهت": "انتهاء", "منتهي": "انتهاء", "منتهيه": "انتهاء",
    "استفيد": "استفاده", "استفاد": "استفاده", "اشترك": "استفاده",
    "مستثمرين": "مستثمر", "ممول": "ممول", "ممولين": "ممول", "الممولين": "ممول",
}
_COLLOQUIAL = {_stem_ar(k): _stem_ar(v) for k, v in _COLLOQUIAL_RAW.items()}

_STOP_AR_RAW = """في من الي الى على عن ما ماذا هل كيف هو هي هذا هذه ذلك تلك التي الذي او و ان انه انها كان يكون لا لم لن كل
بعد قبل مع عند اذا لو انا نحن انت انتم ازاي ايه فين ليه مين عايز عاوز اريد دلوقتي بتاع بتاعه لي لدي عندي يمكن ممكن اي
بس كده كدا دي ده دا تم قد حتي حتى ثم بين يتم هناك ايضا جدا اعرف اعمل احتاج يجب ينبغي لماذا اين متي امتي متى اللي اللى
لكن لكنه عليه عليها منه منها فيه فيها به بها له لها هم هن يا شكرا مرحبا اهلا السلام عليكم اسف اتكلم عن حول بشان بخصوص
خاص خاصه الخاص الخاصه المتاحه المتاح هي هما كام كم قول قولي وضح اشرح اشرحلي""".split()
_STOP_AR = {_stem_ar(w) for w in _STOP_AR_RAW}

_STOP_EN = set("""a an the and or but if of to in on at by for with about as is are was were be been being am do does did doing
have has had having i me my we our you your he she it its they them their this that these those what which who whom how
when where why can could should would may might will shall not no yes any some than then so too very just also into out
up down from over under again there here all each both more most other such only own same please thanks thank hello hi
tell know need want get got give let us explain describe regarding concerning information info details""".split())

_SYN_EN = {
    "register": "registration", "registered": "registration", "registering": "registration", "registrations": "registration",
    "pay": "payment", "paid": "payment", "paying": "payment", "payments": "payment", "pays": "payment",
    "settle": "settlement", "settled": "settlement", "settling": "settlement", "settlements": "settlement",
    "expire": "expiry", "expired": "expiry", "expires": "expiry", "expiring": "expiry", "expiration": "expiry",
    "eligible": "eligibility", "qualify": "eligibility", "qualifies": "eligibility",
    "offsetting": "offset", "offsets": "offset", "clear": "clearing", "cleared": "clearing",
    "amended": "amend", "amending": "amend", "amendment": "amend", "amendments": "amend", "correct": "amend",
    "disputed": "dispute", "disputes": "dispute", "penalise": "penalty", "penalize": "penalty",
    "invest": "investor", "investors": "investor", "investment": "investor", "investing": "investor",
    "businesses": "business", "enterprises": "enterprise", "startups": "startup", "smes": "sme",
    "returns": "return", "refunds": "refund", "refunded": "refund", "waived": "waiver", "waive": "waiver",
    "waives": "waiver", "late": "late", "overdue": "late", "delayed": "late", "delay": "late",
}


def _stem_en(w: str) -> str:
    w = _SYN_EN.get(w, w)
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def tokenize(text: str) -> list[str]:
    """Normalized, stemmed, stopword-free tokens (Arabic and English mixed)."""
    text = (text or "").translate(_AR_DIGITS).lower()
    out: list[str] = []
    for raw in _WORD.findall(text):
        if _HAS_AR.search(raw):
            t = _stem_ar(raw)
            t = _COLLOQUIAL.get(t, t)
            if t and t not in _STOP_AR and len(t) > 1:
                out.append(t)
        else:
            if raw in _STOP_EN or (len(raw) < 2 and not raw.isdigit()):
                continue
            out.append(_stem_en(raw))
    return out


def resolve_voice_language(text: str, preference: str, detected: str | None, previous: str | None) -> str:
    """Honor an explicit call language and let clear speech switch an automatic call."""
    if preference in ("ar", "en"):
        return preference
    ar, en = len(ARABIC_LETTER.findall(text)), len(LATIN_LETTER.findall(text))
    if ar > en * 2:
        return "ar"
    if en > ar * 2:
        return "en"
    if ar or en:
        return next((lang for lang in (detected, previous) if lang in ("ar", "en")), detect_lang(text))
    return next((lang for lang in (previous, detected) if lang in ("ar", "en")), "ar")


# --------------------------------------------------------------------------
# Static bilingual texts
# --------------------------------------------------------------------------
DISCLAIMER = {
    "ar": "تنبيه: هذه الإجابة استرشادية فقط ولا تُعد فتوى ضريبية أو رأيًا قانونيًا ملزمًا. للحصول على قرار نهائي يرجى الرجوع إلى النص الرسمي أو التواصل مع مصلحة الضرائب المصرية.",
    "en": "Disclaimer: this answer is advisory only and is not a legally binding tax ruling (fatwa) or legal opinion. For a final decision please refer to the official text or contact the Egyptian Tax Authority.",
}
# Match conversational phrases independently of the search tokenizer and its stopwords.
_SOCIAL_PATTERNS = {
    "salam": r"(?:و?عليكم السلام|(?:السلام|سلامو?) (?:عليكم|عليكو|عليكوا)(?: ورحمه الله(?: وبركاته)?)?|سلامو?عليكو(?:ا|م)?|سلامعليكم|ساماريكو|سلام|(?:as )?sala+m (?:a|3)la[yi](?:k|c)[ou]m)",
    "greeting": r"hi+|hey+|hello+|hiya|yo|مرحبا?|اهلا|اهلين|هاي|هلا",
    "wellbeing": r"how are you(?: doing)?|how s it going|ازيك(?:م)?|عامل(?:ه|ين)? ايه|اخبارك ايه|كيف حالك(?:م)?",
    "audio_check": (r"(?:(?:ازيك|ازايك|اذيك|ازيكم|اهلا|الو) )?(?:انت )?"
                    r"(?:سامعني|سمعني|سامع صوتي)(?: (?:كويس|كويز|واضح|بوضوح))?"
                    r"|(?:can you|do you) hear me(?: (?:clearly|okay|ok))?"),
    "morning": r"good morning|صباح (?:الخير|النور|الفل|الياسمين)",
    "evening": r"good (?:afternoon|evening)|مساء (?:الخير|النور|الفل|الياسمين)",
    "thanks": r"thanks|thank you(?: very much)?|شكرا(?: ليك| كتير| جزيلا)?|متشكر(?:ه)?|تسلم(?:ي)?",
    "goodbye": r"bye|goodbye|good night|مع السلامه|تصبح علي خير|اشوفك بعدين|باي",
    "acknowledgment": r"ok(?:ay)?|تمام|ماشي|اوك",
    "identity": r"who are you|مين انت|انت مين",
    "capabilities": r"what can you do|بتعمل ايه|ممكن تساعدني في ايه",
}
_SOCIAL_RULES = {kind: re.compile(pattern) for kind, pattern in _SOCIAL_PATTERNS.items()}
_GREETING_KINDS = {"greeting", "salam", "morning", "evening"}

SMALLTALK_FALLBACK = {"ar": "أهلًا بيك! أقدر أساعدك في إيه؟", "en": "Hey! How can I help?"}
_SOCIAL_REPLIES = {
    "greeting": SMALLTALK_FALLBACK,
    "salam": {"ar": "وعليكم السلام! أهلًا بيك. أقدر أساعدك في إيه؟", "en": "Peace be upon you too! How can I help?"},
    "wellbeing": {"ar": "تمام، شكرًا إنك سألت! أقدر أساعدك في إيه؟", "en": "I'm doing well, thanks for asking! How can I help?"},
    "audio_check": {"ar": "أيوه، سامعك كويس. اتفضل!", "en": "Yes, I can hear you. Go ahead!"},
    "morning": {"ar": "صباح النور! أقدر أساعدك في إيه؟", "en": "Good morning! How can I help?"},
    "evening": {"ar": "مساء النور! أقدر أساعدك في إيه؟", "en": "Hello! How can I help?"},
    "thanks": {"ar": "العفو! تحت أمرك.", "en": "You're welcome!"},
    "goodbye": {"ar": "مع السلامة، ويومك سعيد!", "en": "Take care!"},
    "acknowledgment": {"ar": "تمام، معاك لو احتجت حاجة تانية.", "en": "Got it. I'm here if you need anything else."},
    "identity": {"ar": "أنا يُسْر، مساعدك في التيسيرات الضريبية.", "en": "I'm Yousr, your tax facilitation assistant."},
    "capabilities": {"ar": "أقدر أساعدك تفهم التيسيرات الضريبية وشروطها وخطواتها.", "en": "I can explain tax relief options, eligibility, and next steps."},
}
_GREETING_ACK = {
    "ar": {"greeting": "أهلًا بيك!", "salam": "وعليكم السلام!", "morning": "صباح النور!", "evening": "مساء النور!"},
    "en": {"greeting": "Hey!", "salam": "Peace be upon you too!", "morning": "Good morning!", "evening": "Hello!"},
}


def _social_phrase(message: str) -> str:
    return " ".join(_WORD.findall(_ar_chars(message.casefold())))


def smalltalk_intent(message: str) -> str | None:
    phrase = _social_phrase(message)
    return next((kind for kind, rule in _SOCIAL_RULES.items() if rule.fullmatch(phrase)), None)


def is_smalltalk(message: str) -> bool:
    return smalltalk_intent(message) is not None


def split_greeting(message: str) -> tuple[str | None, str]:
    """Strip a recognized greeting prefix for search without rewriting the user's question."""
    words = list(re.finditer(r"[\w\u064B-\u065F\u0670]+", message))
    for word in reversed(words[:8]):
        kind = smalltalk_intent(message[:word.end()])
        rest = message[word.end():].lstrip(" \t\n\r،,!.؟?؛:—–")
        if kind in _GREETING_KINDS and rest:
            return kind, rest
    return None, message


def llm_meta(adapter: LLMAdapter, reply) -> dict:
    """Which model wrote this answer, for the API (model / answered_by) and the UI label."""
    if reply:
        model = model_of(reply, adapter)
        provider = getattr(reply, "provider", None) or adapter.provider
        label = "%s via %s" % (model, {"groq": "Groq", "openai": "OpenAI-compatible API"}.get(provider, provider))
        return {"llm_used": True, "model": model, "llm_provider": provider, "answered_by": label, "llm_fallback_reason": None,
                "llm_notice": getattr(adapter, "notice", None)}
    configured = adapter.status().get("configured", False)
    reason = (getattr(adapter, "last_error", None) or "llm_unavailable") if configured else "llm_not_configured"
    return {"llm_used": False, "model": None, "llm_provider": adapter.provider, "answered_by": "template-fallback",
            "llm_fallback_reason": reason, "llm_notice": None}


_RECOVERY_REPLIES = {
    "needs_clarification": {
        "ar": "أقدر أساعدك. ممكن تقولّي سؤالك عن إيه؟",
        "en": "I can help. What would you like to ask about?",
    },
    "out_of_scope": {
        "ar": "أنا بساعد في التيسيرات الضريبية في مصر. لو عندك سؤال عنها، قولّي.",
        "en": "I can help with tax relief in Egypt. If you have a question about that, just ask.",
    },
    "unsupported_tax": {
        "ar": "المصادر اللي معايا مش كفاية للإجابة عن النقطة دي. تقدر تتأكد من مصلحة الضرائب.",
        "en": "The sources I have don't cover that detail. You can check with the Egyptian Tax Authority.",
    },
}
VOICE_REPEAT = {
    "ar": "معلش، ما سمعتكش كويس. ممكن تقولها تاني؟",
    "en": "I didn't catch that. Could you say it again?",
}
_TAX_WORD = re.compile(
    r"\b(?:tax(?:es|ation|payer|payers)?|vat|withholding|levy|decree|ضريب\w*|الضريب\w*|ضرايب|الضرايب|"
    r"ضريبه|اقرار\w*|الاقرار\w*|تيسير\w*|التيسير\w*|ممول\w*|الممول\w*|"
    r"late payment penalt\w*|غرامات التاخير|مقابل التاخير)\b", re.I)
_PASSPORT = re.compile(r"\b(?:passports?|(?:ال)?باسبور|(?:ال)?جواز(?:ات)? (?:ال)?سفر|جواز سفري)\b")
_PASSPORT_SERVICE = re.compile(
    r"\b(?:renew|renewal|renewing|apply|application|replace|replacement|issue|issuance|"
    r"تجديد|اجدد|تجدد|نجدد|استخراج|استخرج|اطلع|اصدار|بدل فاقد)\b")
_VAGUE_QUESTION = re.compile(
    r"help|help me|can you help(?: me)?|i (?:have|got) a (?:tax )?question|tax (?:help|question)"
    r"|مساعده|ممكن تساعدني|ممكن اسال|عندي سوال(?: ضريبي| عن الضرايب)?|استفسار(?: ضريبي)?|الضرايب")


HUMAN_REQUEST = {
    "ar": "أكيد. تقدر تكلم مختص في مصلحة الضرائب المصرية على ١٦٣٩٥.",
    "en": "Of course. You can reach a specialist at the Egyptian Tax Authority on 16395.",
}
DEFAULT_FOLLOW_UPS = {
    "ar": ["ما شروط النظام الضريبي المبسط للمشروعات الصغيرة؟", "ما هي ضريبة التصرفات العقارية؟", "ما هي الضريبة العقارية؟"],
    "en": ["What are the conditions of the simplified tax regime for small businesses?", "What is the property transfer tax?", "What is property tax?"],
}
_HUMAN_RE = re.compile(
    r"(talk|speak|chat|connect)\s+(to|with)\s+(a\s+|an\s+|the\s+)?(human|person|agent|representative|someone|officer|specialist)"
    r"|human agent|real person|live agent|customer service|escalate"
    r"|(?:اريد|عايز|عاوزه|ممكن|حابب|محتاج)\s+(?:التحدث|الكلام|اتحدث)\s+(?:مع|الي)\s+(?:موظف|احد|حد|مختص|شخص)"
    r"|اتكلم\s+(مع|الي|الى)\s+(موظف|حد|شخص|مختص)|اكلم\s+(موظف|حد|شخص|مختص)|كلمني\s+(موظف|حد)"
    r"|موظف\s+بشري|ممثل\s+(خدمه|خدمة)|شخص\s+حقيقي|موظف\s+(خدمه|خدمة)\s+العملاء|حولني\s+(ل|الي|إلى)",
    re.IGNORECASE)
MIN_SCORE = 1.0
MIN_COVERAGE = 0.2
OFFICIAL_MIN_COVERAGE = 0.34  # long official documents match stray words more easily -> stricter lexical gate
K1, B_ = 1.5, 0.75
DENSE_WEIGHT = 4.0  # hybrid score = BM25 + phrase bonus + DENSE_WEIGHT * best passage cosine
RETRIEVAL_BACKEND = "hybrid: dense-vector cosine + BM25 + keyword-phrase bonus"
NORMALIZED_RETRIEVAL_BACKEND = "hybrid: dense-vector cosine + normalized BM25 + keyword-phrase bonus"
# Ranking weight per category: the ITIDA track brief/Q&A are competition clarifications that quote law numbers a lot,
# so they are ranked below the ETA laws/decrees/guides they point to (they still answer when nothing else matches).
CATEGORY_WEIGHT = {"itida_track": 0.7}
SUPPLEMENTARY_CATEGORIES = frozenset({"eta_media", "eta_public_resource", "eta_public_hub"})
SUPPLEMENTARY_MIN_DENSE = {"ar": 0.67, "en": 0.62}
SUPPLEMENTARY_BODY_WEIGHT = 0.80

# Qwen3 similarities between English queries and Arabic passages run lower than same-language scores.
ENGLISH_CROSS_LANGUAGE_WEIGHT = 0.95
ENGLISH_CROSS_LANGUAGE_PEAK = 0.52
ENGLISH_CROSS_LANGUAGE_GAP = 0.10
ENGLISH_CROSS_LANGUAGE_FLOOR = 0.49

_OFFICIAL_INSTRUMENT_ID = re.compile(r"eta-(law|decree|decision|qarar|instructions|news-mof-decree)(?:-no)?-(\d+)-of-(\d{4})")
_ENGLISH_INSTRUMENT = re.compile(
    r"\b(law|decree|decision|(?:executive\s+)?instructions?)\s+(?:(?:no\.?|number)\s*)?"
    r"(\d{1,6})\s*(?:of\s+|[/\-]\s*)(\d{4})\b", re.IGNORECASE
)
_AR_POLITE = r"(?:هل يمكنك|هل يمكن ان|من فضلك|لو سمحت|ممكن)"
_AR_PLAIN = (
    r"(?:(?:بطري(?:ق)?ه|باسلوب|بشكل|بصياغه) (?:ابسط|اسهل|اوضح|مبسط(?:ه)?|بسيط(?:ه)?|سهل(?:ه)?)|"
    r"ببساطه|بكلام (?:ابسط|اسهل|بسيط|سهل)|بكلمات (?:ابسط|اسهل|بسيطه|سهله))(?: (?:اكتر|اكثر))?"
)
_EN_REFERENCE = r"(?:that|this|it|the (?:answer|explanation)|your (?:answer|explanation))"
_EN_PLAIN = (
    r"(?:more simply|more clearly|in (?:simpler|simple|plain|easy|easier|everyday|layman s) "
    r"(?:terms|words|language|english)|in (?:a |an )?(?:simpler|easier|clearer) way)"
)
# Match complete restatement requests. A new tax question or condition still needs its own review.
_SIMPLIFY_REQUEST = re.compile(
    rf"(?:(?:can|could|would) you (?:please )?|please )?"
    rf"(?:simplify(?: {_EN_REFERENCE})?|make {_EN_REFERENCE} (?:simpler|easier)(?: to understand)?|"
    rf"(?:explain|say|put|rephrase|break down)(?: {_EN_REFERENCE})? {_EN_PLAIN}|{_EN_PLAIN})(?: please)?"
    rf"|(?:(?:طب|طيب) )?(?:{_AR_POLITE} )?"
    rf"(?:(?:بسط|تبسط)(?:ها(?:لي)?|هالي|هولي|لي| (?:الكلام|الشرح|الاجابه|الرد))?(?: شويه| اكتر)?|"
    rf"(?:(?:اشرح|تشرح|فسر|تفسر|وضح|توضح|قول|تقول)(?:هالي|هولي|لي|ها|ه| لي)?"
    rf"|شرح|توضيح|تبسيط|(?:اعد|تعيد) (?:الشرح|الصياغه)|(?:اعد|تعيد) صياغه)"
    rf"(?: (?:الكلام(?: ده)?|ده|دا|دي|الموضوع|الشرح|الرد|الاجابه(?: دي)?))? {_AR_PLAIN}|"
    rf"{_AR_PLAIN})(?: لو سمحت| من فضلك)?"
)
_SOURCE_REQUEST = re.compile(
    r"(?:what(?: is| s) (?:the|your) source|(?:can you )?(?:show|cite|share) (?:me )?(?:the |your )?sources?|"
    r"فين المصدر|ايه المصدر|ما (?:هو )?المصدر|اذكر المصدر|ممكن المصدر)"
)


def previous_answer_request(message: str) -> Literal["simplify", "source"] | None:
    key = question_key(split_greeting(message)[1])
    if _SIMPLIFY_REQUEST.fullmatch(key):
        return "simplify"
    if _SOURCE_REQUEST.fullmatch(key):
        return "source"
    return None


def _previous_explanation(history: list[dict]) -> dict | None:
    """Use the last reviewed turn, including after an unsuccessful simplification request."""
    for index in range(len(history) - 1, 0, -2):
        user, assistant = history[index - 1:index + 1]
        if user["role"] != "user" or assistant["role"] != "assistant":
            return None
        if len(assistant.get("matched_ids", ())) == 1:
            return assistant
        if not previous_answer_request(user["content"]):
            return None
    return None
_ARABIC_INSTRUMENT = re.compile(
    r"\bو?(?:ب?ال|لل|ب|ل)?(قانون|قرار(?:\s+(?:وزير\s+المالية|الوزاري|رئيس\s+مجلس\s+الوزراء))?)\s+"
    r"(?:(?:(?:الضريبة\s+عل[ىي]|ضريبة)\s+(?:الدخل|القيمة\s+المضافة)|(?:ضريبة\s+)?القيمة\s+المضافة|ضريبة\s+الدمغة|"
    r"الاستثمار|(?:فرض\s+)?رسم\s+تنمية\s+الموارد\s+المالية(?:\s+للدولة)?)\s+)?(?:رقم\s+)?"
    r"(\d{1,6})\s*(?:لسنة\s+|لعام\s+|[/\-]\s*)(\d{4})\b"
)
_OFFICIAL_FORM_ID = re.compile(r"eta-law(\d+)-(\d{4})-form-(\d+(?:-\d+)?)")
_FORM_REFERENCE = re.compile(
    r"\b(?:form|(?:ال)?نموذج)\b\s*(?:(?:no\.?|number|رقم)\s*)?[#(\[]?\s*"
    r"(\d+(?:\s*[/\-]\s*\d+)?)(?![\w/\-]|[.,]\d)", re.IGNORECASE
)
_SMALL_PROJECT_INSTRUMENTS = frozenset({("law", 152, 2020), ("decree", 654, 2021)})
_SIMPLIFIED_INSTRUMENTS = frozenset({("law", 6, 2025), ("decree", 420, 2025)})


def _instrument_key(kind: str, number: str, year: str) -> tuple[str, int, int]:
    kind = kind.casefold()
    family = "instructions" if "instruction" in kind else ("law" if kind in {"law", "قانون"} else "decree")
    return family, int(number), int(year)


def _instrument_references(text: str) -> frozenset[tuple[str, int, int]]:
    text = _DIACRITICS.sub("", text.translate(_AR_DIGITS))
    return frozenset(_instrument_key(*match.groups())
                     for pattern in (_ENGLISH_INSTRUMENT, _ARABIC_INSTRUMENT) for match in pattern.finditer(text))


def _form_number(text: str) -> str:
    return re.sub(r"\s+", "", text).replace("/", "-")


def _natural_form_reference(query: str, instruments: frozenset[tuple[str, int, int]]) -> ReviewedForm | None:
    if instruments - _SIMPLIFIED_INSTRUMENTS or _FORM_REFERENCE.search(query):
        return None
    return reviewed_form_request(question_key(query))


def _small_project_form_reference(query: str, instruments: frozenset[tuple[str, int, int]]) -> str | None:
    if instruments & _SIMPLIFIED_INSTRUMENTS or instruments - _SMALL_PROJECT_INSTRUMENTS - {INCOME_LAW}:
        return None
    scoped = bool(instruments & _SMALL_PROJECT_INSTRUMENTS)
    key = question_key(query)
    if scoped or not instruments:
        return small_project_form_id(key, scoped=scoped)
    if instruments == {INCOME_LAW} and re.search(
        r"\b(?:small (?:business(?:es)?|enterprises?)|microenterprises?|msmes?|"
        r"(?:ال|لل)(?:مشروعات|مشاريع|منشات) الصغيره|(?:ال|لل)(?:مشروع|منشاه) الصغير(?:ه)?|متناهيه الصغر)\b", key,
    ):
        form = small_project_form_id(key, scoped=True)
        if form == "eta-law152-2020-form-income-assessment":
            return form
    return None


def is_document(p: FacilitationPackage) -> bool:
    """Long free-text sources (official PDFs, admin uploads / links): shown as closest passages, stricter gate."""
    return p.source == "official" or (p.category or "").startswith("admin_")


class Hit:
    __slots__ = ("pkg", "score", "coverage", "lexical", "dense", "title_matches")

    def __init__(self, pkg: FacilitationPackage, score: float, coverage: float,
                 lexical: float = 0.0, dense: float = 0.0, title_matches: int = 0) -> None:
        self.pkg, self.score, self.coverage = pkg, score, coverage
        self.lexical, self.dense = lexical, dense
        self.title_matches = title_matches


class SearchVerificationError(RuntimeError):
    pass


@dataclass(frozen=True)
class _LexicalStats:
    count: int
    frequencies: Counter
    average_length: float

    def idf(self, term: str) -> float:
        df = self.frequencies.get(term, 0)
        return math.log(1 + (self.count - df + 0.5) / (df + 0.5))


@dataclass(frozen=True)
class _SearchIndex:
    version: int
    packages: list[FacilitationPackage]
    docs: list[Counter]
    phrases: list[set[str]]
    lexical_stats: dict[bool, _LexicalStats]
    vectors: list[list[float]]
    owners: list[str]
    readiness: dict[str, dict]
    arabic_only: frozenset[str]
    instruments: dict[tuple[str, int, int], list[str]]
    forms: dict[str, list[tuple[str, frozenset[tuple[str, int, int]]]]]
    vector_ids: list[str]


class Assistant:
    def __init__(self, store: Store, adapter: LLMAdapter | None = None,
                 embedder: EmbeddingProvider | None = None) -> None:
        self.store = store
        self.adapter = adapter or NullAdapter()
        self.embedder = embedder or get_provider(tokenizer=tokenize)
        self._reviewed_ranker = ReviewedQuestionRanker(self.embedder)
        self._index_lock = RLock()
        self.reload()

    @property
    def retrieval_backend(self) -> str:
        if self.embedder.hybrid_semantic_weight is not None:
            return NORMALIZED_RETRIEVAL_BACKEND
        return RETRIEVAL_BACKEND

    def retrieval_info(self) -> dict:
        stats = self.store.embedding_stats()
        semantic_weight = self.embedder.hybrid_semantic_weight
        info = {"retrieval_backend": self.retrieval_backend, "embedding_provider": self.embedder.name,
                "embedding_dim": self.embedder.dim,
                "dense_weight": semantic_weight if semantic_weight is not None else DENSE_WEIGHT,
                "dense_threshold": self.embedder.dense_threshold, "dense_floor": self.embedder.dense_floor,
                "indexed_vectors": len(self._index.owners),
                "cosine_engine": "pgvector" if self.store.backend == "postgresql" else "python",
                "embedded_chunks": stats["embedded_chunks"], "total_chunks": stats["chunks"]}
        if isinstance(self.embedder, Qwen3Embedder):
            info["english_cross_language"] = {"dense_weight": ENGLISH_CROSS_LANGUAGE_WEIGHT,
                "peak_threshold": ENGLISH_CROSS_LANGUAGE_PEAK, "min_peak_gap": ENGLISH_CROSS_LANGUAGE_GAP,
                "candidate_floor": ENGLISH_CROSS_LANGUAGE_FLOOR}
        return info

    def _valid_vector(self, vector: list[float] | None) -> bool:
        return vector is not None and len(vector) == self.embedder.dim and all(math.isfinite(x) for x in vector)

    def _embed_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        todo = [c for c in chunks if c.embedding_model != self.embedder.name or not self._valid_vector(c.embedding)]
        if not todo:
            return todo
        try:
            vectors = self.embedder.embed([c.text for c in todo])
            valid = len(vectors) == len(todo) and all(self._valid_vector(vector) for vector in vectors)
        except Exception as exc:
            raise SearchVerificationError("The embedding provider could not index this content") from exc
        if not valid:
            raise SearchVerificationError("The embedding provider returned incomplete or invalid vectors")
        for chunk, vector in zip(todo, vectors):
            chunk.embedding, chunk.embedding_model = vector, self.embedder.name
        return todo

    def _build_index(self, version: int, packages: list[FacilitationPackage], chunks: list[DocumentChunk]) -> _SearchIndex:
        # Starter examples are available for demo-only installs. Keep them out of both BM25
        # and vector search once the library has official tax material. The track brief alone
        # does not make a starter installation a tax knowledge base.
        readiness: dict[str, dict] = {}
        if any(pkg.source == "official" and pkg.category != "itida_track" for pkg in packages):
            readiness = {pkg.id: {"status": "inactive"} for pkg in packages if pkg.source == "builtin"}
            packages = [pkg for pkg in packages if pkg.id not in readiness]

        docs = []
        phrases = []
        frequencies = {False: Counter(), True: Counter()}
        doc_counts: Counter = Counter()
        total_lengths: Counter = Counter()
        extracted_ids = set()
        for pkg in packages:
            tf: Counter = Counter()
            if pkg.uses_extracted_passages:
                extracted_ids.add(pkg.id)
                fields = ((pkg.extracted_text, 1),)
                keywords = []
            else:
                fields = ((pkg.title_ar, 3), (pkg.title_en, 3), (pkg.summary_ar, 1.5), (pkg.summary_en, 1.5),
                          (pkg.details_ar, 1), (pkg.details_en, 1), (" ".join(pkg.keywords_ar), 2), (" ".join(pkg.keywords_en), 2))
                keywords = pkg.keywords_ar + pkg.keywords_en
            for text, weight in fields:
                for token in tokenize(text):
                    tf[token] += weight
            docs.append(tf)
            phrases.append({" ".join(tokens) for kw in keywords
                            if len(tokens := tokenize(kw)) >= 2})
            supplementary = pkg.category in SUPPLEMENTARY_CATEGORIES
            frequencies[supplementary].update(tf.keys())
            doc_counts[supplementary] += 1
            total_lengths[supplementary] += sum(tf.values())

        owners = []
        vectors = []
        vector_ids = []
        missing: set[str] = set()
        body_counts: Counter = Counter()
        searchable_counts: Counter = Counter()
        arabic_body = set()
        english_body = set()
        for chunk in chunks:
            if chunk.package_id in readiness:
                continue
            if chunk.package_id in extracted_ids and (chunk.position < 0 or chunk.lang != detect_lang(chunk.text)):
                # Older uploads also stored generated headers and mirrored their body into both language fields.
                continue
            if chunk.position >= 0:
                body_counts[chunk.package_id] += 1
            if chunk.embedding_model != self.embedder.name or not self._valid_vector(chunk.embedding):
                missing.add(chunk.package_id)
            elif any(chunk.embedding):
                owners.append(chunk.package_id)
                vectors.append(chunk.embedding)
                vector_ids.append(chunk.id)
                if chunk.position >= 0:
                    searchable_counts[chunk.package_id] += 1
                    if chunk.package_id in extracted_ids:
                        (arabic_body if chunk.lang == "ar" else english_body).add(chunk.package_id)

        readiness.update({
            pkg.id: {"status": "ready" if searchable_counts[pkg.id] and pkg.id not in missing else "unverified",
                     "passages": body_counts[pkg.id], "indexed_passages": searchable_counts[pkg.id],
                     "provider": self.embedder.name}
            for pkg in packages
        })
        instruments: dict[tuple[str, int, int], list[str]] = {}
        forms: dict[str, list[tuple[str, frozenset[tuple[str, int, int]]]]] = {}
        for pkg in packages:
            if pkg.source == "official" and readiness[pkg.id]["status"] == "ready":
                match = _OFFICIAL_INSTRUMENT_ID.fullmatch(pkg.id)
                if pkg.id == INCOME_LAW_ID:
                    instruments.setdefault(INCOME_LAW, []).append(pkg.id)
                elif pkg.id == INCOME_REGULATIONS_ID:
                    instruments.setdefault(INCOME_REGULATIONS, []).append(pkg.id)
                elif match:
                    instruments.setdefault(_instrument_key(*match.groups()), []).append(pkg.id)
                if pkg.document_type == "form" and (form := _OFFICIAL_FORM_ID.fullmatch(pkg.id)):
                    number, year, form_number = form.groups()
                    scope = _instrument_references(" ".join(pkg.keywords_ar + pkg.keywords_en))
                    scope = scope | {_instrument_key("law", number, year)}
                    forms.setdefault(form_number, []).append((pkg.id, scope))
        lexical_stats = {group: _LexicalStats(doc_counts[group], frequencies[group],
                                             total_lengths[group] / max(1, doc_counts[group]) or 1.0)
                         for group in frequencies}
        return _SearchIndex(version, packages, docs, phrases, lexical_stats, vectors, owners, readiness,
                            frozenset(arabic_body - english_body), instruments, forms, vector_ids)

    def reload(self) -> None:
        with self._index_lock:
            version, packages, chunks = self.store.search_snapshot()
            embedded = self._embed_chunks(chunks)
            if embedded:
                self.store.set_chunk_embeddings([(c.id, c.embedding) for c in embedded], self.embedder.name)
            self._index = self._build_index(version, packages, chunks)

    def _current_index(self) -> _SearchIndex:
        with self._index_lock:
            if self._index.version != self.store.version:
                self.reload()
            return self._index

    def search_readiness(self) -> tuple[int, dict[str, dict]]:
        index = self._current_index()
        return index.version, index.readiness

    def indexed_source_passages(self, package_id: str) -> list[dict] | None:
        index = self._current_index()
        if index.readiness.get(package_id, {}).get("status") != "ready":
            return None
        version, rows = self.store.source_passages(package_id)
        if version != index.version:
            raise SearchVerificationError("The source index changed. Please retry.")
        active = {chunk_id for chunk_id, owner in zip(index.vector_ids, index.owners) if owner == package_id}
        return [row for row in rows if row["id"] in active]

    def publish(self, package_id: str) -> tuple[str, dict | None, str | None]:
        status, pkg, replaces = self.store.draft_source(package_id)
        if status != "review" or pkg is None:
            if status == "published":
                readiness = self._current_index().readiness.get(package_id)
                if readiness and readiness["status"] == "ready":
                    return status, readiness, None
                raise SearchVerificationError("The published source could not be verified in the active index")
            return status, None, None

        chunks = self.store.package_chunks(pkg)
        # The current version can keep serving while the candidate's passages are embedded.
        self._embed_chunks(chunks)

        def verify(version: int, packages: list[FacilitationPackage], active_chunks: list[DocumentChunk]) -> _SearchIndex:
            index = self._build_index(version, packages, active_chunks)
            if index.readiness[pkg.id]["status"] != "ready" or replaces in index.readiness:
                raise SearchVerificationError("The source could not be verified in the search index")
            return index

        with self._index_lock:
            self._index = self.store.publish_knowledge(pkg, chunks, replaces, verify)
            return "published", self._index.readiness[pkg.id], replaces

    # ---- retrieval -----------------------------------------------------
    def retrieve(self, query: str) -> tuple[list[Hit], float]:
        return self._retrieve(self._current_index(), query)

    def preview_draft(self, pkg: FacilitationPackage, replaces: str | None, query: str, lang: str) -> dict:
        query_terms = set(tokenize(query))
        if not query_terms:
            return {"language": lang, "draft_rank": None, "matches": []}
        # Build a private view of the same corpus the live retriever ranks. Its chunks and
        # embeddings never enter SQLite or the shared index.
        removed = {pkg.id, replaces}
        version, packages, chunks = self.store.search_snapshot()
        packages = [source for source in packages if source.id not in removed] + [pkg]
        chunks = [chunk for chunk in chunks if chunk.package_id not in removed] + self.store.package_chunks(pkg)
        self._embed_chunks(chunks)
        index = self._build_index(version, packages, chunks)
        try:
            hits, _ = self._retrieve(index, query, private=True)
        except Exception as exc:
            raise SearchVerificationError("The draft query could not be searched") from exc
        draft_rank = next((rank for rank, hit in enumerate(hits, 1) if hit.pkg.id == pkg.id), None)
        matches = []
        for rank, hit in enumerate(hits, 1):
            if rank > 5 and hit.pkg.id != pkg.id:
                continue
            candidates = [chunk for chunk in chunks if chunk.package_id == hit.pkg.id and chunk.position >= 0]
            # Show the closest passages and prefer the chosen language in a tie.
            evidence = sorted(candidates, key=lambda chunk: (len(query_terms & set(tokenize(chunk.text))), chunk.lang == lang), reverse=True)
            passages = list(dict.fromkeys(chunk.text for chunk in evidence))[:3]
            matches.append({"id": hit.pkg.id, "title": hit.pkg.title(lang) or hit.pkg.title_ar or hit.pkg.title_en,
                            "rank": rank, "draft": hit.pkg.id == pkg.id, "score": round(hit.score, 3),
                            "passages": [text[:850] for text in passages]})
        return {"language": lang, "draft_rank": draft_rank, "matches": matches}

    def _retrieve(self, index: _SearchIndex, query: str, *, private: bool = False) -> tuple[list[Hit], float]:
        key = question_key(query)
        # Tax documents mention passports as ID. A passport service request is a different intent.
        if _PASSPORT.search(key) and _PASSPORT_SERVICE.search(key) and not _TAX_WORD.search(key):
            return [], 0.0
        hits = self._score_hits(index, query, private=True) if private else self._score_hits(index, query)
        language = detect_lang(query)
        qwen_search = isinstance(self.embedder, Qwen3Embedder)
        english_search = qwen_search and language == "en"
        references = frozenset()
        form_references = frozenset()
        explicit_instruments = _instrument_references(query) if qwen_search else frozenset()
        if english_search:
            references = frozenset(pkg_id for key in explicit_instruments for pkg_id in index.instruments.get(key, ()))
        if qwen_search:
            provision = income_provision(question_key(query), explicit_instruments)
            if provision and index.readiness.get(provision.source_id, {}).get("status") == "ready":
                references = (references - {INCOME_LAW_ID, INCOME_REGULATIONS_ID}) | {provision.source_id}
            stamp_levy = stamp_levy_answer(question_key(query), explicit_instruments, date.today())
            if stamp_levy and index.readiness.get(stamp_levy.source_id, {}).get("status") == "ready":
                references = frozenset({stamp_levy.source_id})
            vat_amendment = vat_amendment_answer(question_key(query), explicit_instruments, date.today())
            if vat_amendment and index.readiness.get(vat_amendment.source_id, {}).get("status") == "ready":
                references = frozenset({vat_amendment.source_id})
            investment = investment_answer(key, explicit_instruments, date.today())
            if investment and index.readiness.get(investment.source_id, {}).get("status") == "ready":
                references = frozenset({investment.source_id})
            treasury = treasury_answer(key, explicit_instruments, date.today())
            if treasury and index.readiness.get(treasury.source_id, {}).get("status") == "ready":
                references = frozenset({treasury.source_id})
        if qwen_search and not explicit_instruments and (source := property_source(query, language)):
            references |= frozenset(hit.pkg.id for hit in hits
                                    if matches_property_source(hit.pkg, source)
                                    and index.readiness.get(hit.pkg.id, {}).get("status") == "ready")
        if qwen_search and not explicit_instruments and tax_dialogue(key, []).answer == "rental_notification":
            rental = reviewed_property_answer(key, date.today(), language, topic="rental_notification")
            if (rental and index.readiness.get(rental.source_id, {}).get("status") == "ready"
                    and any(matches_reviewed_property_source(rental, hit.pkg) for hit in hits)):
                references |= {rental.source_id}
        if qwen_search and index.forms:
            normalized_query = _DIACRITICS.sub("", query.translate(_AR_DIGITS))
            form_references = frozenset(
                pkg_id for match in _FORM_REFERENCE.finditer(normalized_query)
                for pkg_id, scope in index.forms.get(_form_number(match[1]), ())
                if not explicit_instruments or not scope.isdisjoint(explicit_instruments)
            )
            if not form_references and (form := _natural_form_reference(normalized_query, explicit_instruments)):
                if (index.readiness.get(form.source_id, {}).get("status") == "ready"
                        and any(form.matches(hit.pkg) for hit in hits)):
                    form_references = frozenset({form.source_id})
        if qwen_search:
            small_project_form = _small_project_form_reference(query, explicit_instruments)
            if index.readiness.get(small_project_form, {}).get("status") == "ready":
                form_references |= {small_project_form}
            # Keep similarly named forms from the other regime out of scoped results.
            if explicit_instruments & _SMALL_PROJECT_INSTRUMENTS and not explicit_instruments & _SIMPLIFIED_INSTRUMENTS:
                hits = [hit for hit in hits if not hit.pkg.id.startswith("eta-law6-2025-form-")]
            if explicit_instruments & _SIMPLIFIED_INSTRUMENTS and not explicit_instruments & _SMALL_PROJECT_INSTRUMENTS:
                hits = [hit for hit in hits if not hit.pkg.id.startswith("eta-law152-2020-form-")]
        if qwen_search and not explicit_instruments - DISPUTE_INSTRUMENTS:
            dispute_form, _ = dispute_form_request(key)
            if (dispute_form and index.readiness.get(dispute_form.source_id, {}).get("status") == "ready"
                    and any(matches_dispute_form(dispute_form, hit.pkg) for hit in hits)):
                form_references |= {dispute_form.source_id}
            if (is_dispute_deadline_request(key)
                    and index.readiness.get("eta-law-no-152-of-2026", {}).get("status") == "ready"):
                references |= {"eta-law-no-152-of-2026"}
        supplementary = [hit for hit in hits if hit.pkg.category in SUPPLEMENTARY_CATEGORIES]
        primary = [hit for hit in hits if hit.pkg.category not in SUPPLEMENTARY_CATEGORIES]
        ranked, coverage = self._rank_hits(primary, self.embedder.dense_threshold,
                               self.embedder.dense_floor if index.vectors else 0.0,
                               self.embedder.hybrid_semantic_weight,
                               cross_language=index.arabic_only if english_search else frozenset(),
                               references=references)
        if not supplementary:
            return ranked, coverage
        supporting = self._rank_supplementary(supplementary, language, references=form_references)
        return sorted(ranked + supporting, key=lambda hit: hit.score, reverse=True), coverage

    def _score_hits(self, index: _SearchIndex, query: str, *, private: bool = False) -> list[Hit]:
        tokens = tokenize(query)
        terms = list(dict.fromkeys(tokens))
        if not terms or not index.docs:
            return []
        qjoined = " " + " ".join(tokens) + " "
        idf_by_group = {group: {term: stat.idf(term) for term in terms} for group, stat in index.lexical_stats.items()}
        total_idf = {group: sum(values.values()) or 1.0 for group, values in idf_by_group.items()}
        dense_by_pkg: dict[str, float] = {}
        if index.vectors:
            try:
                query_vector = self.embedder.embed_one(query)
            except Exception as exc:
                raise SearchVerificationError("The embedding provider could not search the knowledge base") from exc
            sims = self._similarities(index, query_vector, private=private)
            for pid, sim in zip(index.owners, sims):
                if sim > dense_by_pkg.get(pid, -1.0):
                    dense_by_pkg[pid] = sim
        hits: list[Hit] = []
        for p, tf, phrases in zip(index.packages, index.docs, index.phrases):
            supplementary = p.category in SUPPLEMENTARY_CATEGORIES
            stats = index.lexical_stats[supplementary]
            idf_by_term = idf_by_group[supplementary]
            dl = sum(tf.values())
            score = 0.0
            matched_idf = 0.0
            for t in terms:
                f = tf.get(t, 0)
                if not f:
                    continue
                idf = idf_by_term[t]
                matched_idf += idf
                score += idf * f * (K1 + 1) / (f + K1 * (1 - B_ + B_ * dl / stats.average_length))
            bonus = sum(1.5 for ph in phrases if (" " + ph + " ") in qjoined)
            if score > 0:
                score += min(bonus, 3.0)
            coverage = min(1.0, matched_idf / total_idf[supplementary])
            dense = max(0.0, dense_by_pkg.get(p.id, 0.0))
            title_matches = len(set(terms).intersection(tokenize(p.title_ar + " " + p.title_en))) if supplementary else 0
            hits.append(Hit(p, 0.0, coverage, lexical=score, dense=dense, title_matches=title_matches))
        return hits

    def _rank_supplementary(self, hits: list[Hit], language: str, *,
                            references: frozenset[str] = frozenset()) -> list[Hit]:
        """Keep longer guides and media searchable without letting their vocabulary skew the core collection."""
        if not isinstance(self.embedder, Qwen3Embedder):
            return self._rank_hits(hits, self.embedder.dense_threshold, self.embedder.dense_floor,
                                   self.embedder.hybrid_semantic_weight)[0]
        lexical_peak = max((hit.lexical for hit in hits), default=0.0) or 1.0
        supporting = []
        for hit in hits:
            matched_title = hit.title_matches >= 3 and hit.coverage >= OFFICIAL_MIN_COVERAGE
            exact_form = hit.pkg.id in references
            if exact_form or hit.dense >= SUPPLEMENTARY_MIN_DENSE[language] or (matched_title and hit.dense >= ENGLISH_CROSS_LANGUAGE_FLOOR):
                weight = 1.0 if matched_title else SUPPLEMENTARY_BODY_WEIGHT
                hit.score = weight * (0.95 * hit.dense + 0.05 * hit.lexical / lexical_peak)
                if exact_form:
                    # The requested form takes priority over the instruments that describe it.
                    hit.score += 2.0
                supporting.append(hit)
        return supporting

    def _similarities(self, index: _SearchIndex, query_vector: list[float], *, private: bool) -> list[float]:
        if self.store.backend == "postgresql" and not private:
            try:
                scores = self.store.pgvector_similarities(index.vector_ids, query_vector)
            except Exception as exc:
                raise SearchVerificationError("PostgreSQL could not score the indexed passages") from exc
            if len(scores) == len(index.vector_ids):
                return [scores[chunk_id] for chunk_id in index.vector_ids]
            # A concurrent publication can replace chunks after this request took its snapshot.
            # Finish against that coherent snapshot. The next request will see the new revision.
        return cosine_many(query_vector, index.vectors)

    @staticmethod
    def _rank_hits(hits: list[Hit], dense_min: float, floor: float,
                   semantic_weight: float | None, *, cross_language: frozenset[str] = frozenset(),
                   references: frozenset[str] = frozenset()) -> tuple[list[Hit], float]:
        lexical_peak = max((hit.lexical for hit in hits), default=0.0) or 1.0
        cross_scores = [hit.dense for hit in hits if hit.pkg.id in cross_language]
        if len(cross_scores) < 3:
            cross_language = frozenset()
        cross_floor = math.inf
        if cross_language:
            peak = max(cross_scores)
            if peak >= ENGLISH_CROSS_LANGUAGE_PEAK and peak - median(cross_scores) >= ENGLISH_CROSS_LANGUAGE_GAP:
                cross_floor = ENGLISH_CROSS_LANGUAGE_FLOOR

        confident = []
        for hit in hits:
            source_id = hit.pkg.id
            weight = ENGLISH_CROSS_LANGUAGE_WEIGHT if source_id in cross_language else semantic_weight
            if weight is None:
                score = hit.lexical + DENSE_WEIGHT * hit.dense
            else:
                # BM25 is unbounded and varies with query length. Put both signals on the same scale.
                score = (1 - weight) * hit.lexical / lexical_peak + weight * hit.dense
            hit.score = score * CATEGORY_WEIGHT.get(hit.pkg.category, 1.0)
            if source_id in references:
                # Match the instrument's own number and year. A mention in another document is insufficient.
                hit.score += 1.0
                confident.append(hit)
            elif source_id in cross_language:
                if hit.dense >= cross_floor:
                    confident.append(hit)
            elif hit.dense >= dense_min or (hit.lexical >= MIN_SCORE and hit.dense >= floor
                    and hit.coverage >= (OFFICIAL_MIN_COVERAGE if is_document(hit.pkg) else MIN_COVERAGE)):
                confident.append(hit)
        confident.sort(key=lambda h: h.score, reverse=True)
        best = max(hits, key=lambda h: h.score, default=None)
        return confident, (best.coverage if best else 0.0)

    def answer(self, message: str, *, mode: str = "external", lang: str = "auto",
               history: list[dict] | None = None, today: date | None = None,
               session_id: str = "-", voice: bool = False, allow_context: bool = True,
               memory: SessionMemory | None = None, remembered: dict | None = None,
               choice_reference: str = "") -> dict:
        """Publish reviewed guidance or ask for clarification without making a tax claim."""
        today = today or date.today()
        mode = mode if mode in ("external", "internal") else "external"
        history = (history or []) if allow_context else []
        lang = lang if lang in ("ar", "en") else detect_lang(message)

        social = smalltalk_intent(message)
        if social:
            return self._smalltalk(social, lang, mode)
        greeting, message = split_greeting(message)
        remainder_social = smalltalk_intent(message) if greeting else None
        if remainder_social:
            return self._smalltalk(remainder_social, lang, mode)
        opening = _GREETING_ACK[lang].get(greeting, "")

        if _HUMAN_RE.search(_ar_chars(message)):
            return self._escalation(message, history, lang, mode, opening)
        key = question_key(message)
        if choice_reference:
            match = select_reviewed_answer(self.store, choice_reference, today, lang)
            if match.entry:
                return self._publish_reviewed(match.entry, match.citations, lang, mode, opening, today,
                                              memory, reference=match.reference)
            return self._recovery("unsupported_tax", lang, mode, opening)
        fallback_followup = previous_answer_request(message)
        has_followup_context = bool(memory and (remembered or memory.pending or memory.awaiting_date))
        if fallback_followup and not has_followup_context:
            previous = remembered if memory is not None else _previous_explanation(history)
            response = self._answer_followup(fallback_followup, previous, memory, lang, mode, opening, today)
            return {**response, "_references_previous_answer": True}
        if is_ambiguous_property(key):
            return self._recovery("needs_clarification", lang, mode, opening, reply=PROPERTY_QUESTION[lang],
                                  choices=CHOICES["property-tax"])
        if memory and memory.awaiting_property_choice(key):
            prompt = (PROPERTY_QUESTION[lang] if memory.pending == CHOICES["property-tax"]
                      else clarification("property", lang))
            return self._recovery("needs_clarification", lang, mode, opening, reply=prompt, choices=memory.pending)
        if remembered and is_property_assessment_reference(remembered.get("reference", "")):
            followup = self._assessment_figures(message, remembered, memory, lang, mode, opening, today)
            if followup:
                return followup

        last_turn = history[-1] if history else {}
        asked_which_tax = last_turn.get("role") == "assistant" and any(
            last_turn.get("content", "").endswith(question) for question in PROPERTY_QUESTION.values()
        )
        if asked_which_tax and key in TRANSFER_CHOICE:
            key = question_key("property transfer tax")
        elif asked_which_tax and key in ANNUAL_CHOICE:
            key = question_key("annual tax on buildings")

        instruments = _instrument_references(message)
        subject = subject_for(key) or (memory.subject if memory else None)
        if subject == "transfer" and not instruments and has_transfer_exception(key):
            return self._recovery("unsupported_tax", lang, mode, opening)
        correction = gazette_correction(key, instruments)
        dispute_entry = None
        eta_route = correction.topic_id if correction else None
        if not instruments - DISPUTE_INSTRUMENTS:
            following_dispute_choice = (last_turn.get("role") == "assistant" and len(key.split()) <= 3
                                        and last_turn.get("content", "").endswith(tuple(DISPUTE_FORM_QUESTION.values())))
            dispute_form, choose_dispute = dispute_form_request(key, following_choice=following_dispute_choice)
            if choose_dispute:
                return self._recovery("needs_clarification", lang, mode, opening, reply=DISPUTE_FORM_QUESTION[lang],
                                      choices=CHOICES["dispute-form"])
            if dispute_form:
                eta_route = dispute_form.topic_id
                if dispute_form.applies(today):
                    dispute_entry = dispute_form
            elif is_dispute_deadline_request(key):
                eta_route = eta_topic_for_route("dispute_deadline")
                dispute_entry = reviewed_answer(key, today, topic="dispute_deadline")
        typed_facts = {name: fact.value for name, fact in memory.facts.items()
                       if name in {"property_type", "rental_type"}} if memory else {}
        dialogue = tax_dialogue(key, history, following_property_question=asked_which_tax, **typed_facts) if allow_context else TaxDialogue()
        resumed_base = (memory.facts.get("taxable_base")
                        if memory and memory.subject == "built" and topic_request(key) == "resume"
                        and subject_for(key) == "built" and not instruments and not tax_actions(key) - {"amount"} else None)
        if resumed_base:
            dialogue = TaxDialogue(answer="assessment")
        if ((dialogue.clarification == "unit" and not instruments)
                or (dialogue.clarification == "rental_type" and "" in typed_facts.values())):
            topic = dialogue.clarification
            return self._recovery("needs_clarification", lang, mode, opening, reply=clarification(topic, lang),
                                  choices=CHOICES[topic])
        if instruments and (
            (dialogue.answer, instruments) not in (
                ("gazette", {("law", 3, 2026)}), ("dispute_deadline", {("law", 152, 2026)}),
                ("transfer_rate", {("law", 151, 2026)}), ("simplified_eligibility", {("law", 6, 2025)}),
            )
        ):
            # An explicit reference must fit the reviewed provision, including its year.
            dialogue = TaxDialogue()
        form = _natural_form_reference(message.translate(_AR_DIGITS), instruments)
        if not form and dialogue.form_number and not instruments and not _FORM_REFERENCE.search(key):
            form = reviewed_form_by_number(dialogue.form_number)
        eta_route = eta_route or (form.source_id if form else eta_topic_for_route(dialogue.answer))
        eta_topic = managed_eta_topic(key, eta_route)
        property_topic = managed_property_topic(key, dialogue.answer)
        managed_id = route_id = None
        if eta_topic:
            managed_id = MANAGED_ETA_PREFIX + eta_topic
            if eta_route == eta_topic:
                route_id = managed_id
        elif property_topic:
            managed_id = MANAGED_PROPERTY_PREFIX + property_topic
            if dialogue.answer == property_topic:
                route_id = managed_id
        owned, published = self.store.select_reviewed_record(
            key, today, route_id=route_id, lang=lang,
        ) if allow_context or managed_id else (False, None)
        citations = None
        reference = ""
        if published:
            entry, citations = build_reply(*published, lang)
            reference = f"{published[0]['id']}:{published[0]['revision']}"
        elif owned or (managed_id and self.store.reviewed_answer_is_managed(managed_id)):
            return self._recovery("unsupported_tax", lang, mode, opening)
        else:
            entry = reviewed_property_answer(key, today, lang) or (
                reviewed_property_answer(key, today, lang, topic=dialogue.answer) if dialogue.answer else None
            )
            entry = dispute_entry or entry or reviewed_answer(key, today) or (
                reviewed_answer(key, today, topic=dialogue.answer) if dialogue.answer else None
            )
            if not entry and correction and correction.applies(today):
                entry = correction
            if not entry and form:
                entry = simplified_form_answer(form)
        if not entry and (small_project_id := _small_project_form_reference(message, instruments)):
            if small_project_entry := small_project_form_answer(self.store.get_package(small_project_id)):
                entry, citations = small_project_entry, None
                reference = ""
        if not entry and (provision := income_provision(key, instruments)):
            entry = provision.answer(self.store.get_package(provision.source_id))
        if not entry and not instruments:
            entry = reviewed_filing_guidance(key)
        treasury_date = memory and memory.subject == "treasury" and "transaction_date" in memory.facts
        treasury_period = memory.period() if treasury_date else None
        if not entry and treasury_date:
            if treasury_period and (candidate := treasury_answer(key, instruments, today, transaction_window=treasury_period)):
                entry = treasury_citation(candidate, self.store.get_package(candidate.source_id))
        elif not entry and (candidate := treasury_answer(key, instruments, today)):
            entry = treasury_citation(candidate, self.store.get_package(candidate.source_id))
        if not entry and not treasury_date and treasury_period_needs_date(key, instruments, today):
            prompt = ("ما تاريخ المعاملة؟ تختلف الأحكام قبل 29 يوليو 2026 وبعده."
                      if lang == "ar" else "What was the transaction date? The rules changed on 29 July 2026.")
            return self._recovery("needs_clarification", lang, mode, opening, reply=prompt)
        if not entry and not treasury_date:
            entry = (stamp_levy_answer(key, instruments, today) or vat_amendment_answer(key, instruments, today)
                     or investment_answer(key, instruments, today))
        if (not entry and not managed_id and allow_context and memory and has_followup_context
                and not instruments and not re.search(r"\d", key) and len(message) <= 1200
                and subject_for(key) in (None, memory.subject)):
            followup = self.adapter.classify_followup(message) or fallback_followup
            if followup in ("simplify", "source", "clarify"):
                response = self._answer_followup(followup, remembered, memory, lang, mode, opening, today)
                return {**response, "_references_previous_answer": True}
        if not entry and treasury_date:
            needs_date = not treasury_period or treasury_period[0] != treasury_period[1]
            return self._period_recovery(lang, mode, opening, needs_date=needs_date)
        broad = allow_context and is_broad_overview(key)
        if ((broad or not entry) and not managed_id and allow_context
                and not _VAGUE_QUESTION.fullmatch(_social_phrase(message))):
            semantic = match_reviewed_answer(
                self.store, self.adapter, self._reviewed_ranker, message, today, lang,
                instrument_references=_instrument_references, context_subject=memory.subject if memory else None,
            )
            subject = subject_for(key)
            aspect = semantic.aspect
            if broad and (entry or semantic.entry or subject or _TAX_WORD.search(key)):
                aspect = aspect or "scope"
            if aspect:
                if semantic.choices:
                    prompt = ("سؤالك ممكن يقصد أكتر من حاجة. تقصد أنهي واحدة؟" if lang == "ar"
                              else "Your question could mean more than one thing. Which did you mean?")
                else:
                    prompt = {
                        "date": ("تقصد الفترة الضريبية أو تاريخ المعاملة إمتى؟", "Which tax period or transaction date do you mean?"),
                        "transaction": ("تقصد معاملة من أي نوع؟", "Which type of transaction do you mean?"),
                        "document": ("تقصد أنهي قانون أو نموذج؟", "Which law or form do you mean?"),
                        "action": ("إيه الإجراء أو الشرط اللي عايز تعرفه؟", "Which requirement or step do you want to know about?"),
                        "scope": ("عايز تعرف أنهي نقطة بالتحديد؟", "What would you like to know about it specifically?"),
                    }[aspect][0 if lang == "ar" else 1]
                    if subject in {"built", "transfer", "simplified", "vat", "payroll", "income", "invoicing", "rental"} and aspect in {"scope", "action"}:
                        return self._recovery("needs_clarification", lang, mode, opening, reply=clarification(subject, lang),
                                              choices=CHOICES.get(subject, ()))
                form_questions = {scope: option.question for scope, option in
                                  zip(("residential_form", "commercial_form"), CHOICES["unit"], strict=True)}
                return self._recovery("needs_clarification", lang, mode, opening,
                                      reply="\n".join((prompt, *semantic.choices[:4])),
                                      choices=tuple(Choice(ar, en, form_questions.get(scope, ""), reference=ref)
                                                    for ar, en, ref, scope in semantic.choice_refs))
            if not entry:
                entry, citations = semantic.entry, semantic.citations
                reference = semantic.reference
        if entry:
            response = self._publish_reviewed(entry, citations, lang, mode, opening, today, memory, reference=reference)
            if resumed_base and response["intent"] == "tax_query":
                rent = memory.facts.get("assessed_rent")
                return self._assessment_estimate(resumed_base.value, rent.value if rent else "", {}, lang, mode, opening,
                                                 today, memory, reference=response["_review_reference"])
            if key not in ANNUAL_PROPERTY_OVERVIEWS or response["intent"] != "unsupported_tax":
                return response

        if dialogue.clarification:
            return self._recovery("needs_clarification", lang, mode, opening,
                                  reply=clarification(dialogue.clarification, lang),
                                  choices=CHOICES.get(dialogue.clarification, ()))
        if ANNUAL_PROPERTY.search(key) or key in ANNUAL_PROPERTY_OVERVIEWS:
            response = self._recovery("unsupported_tax", lang, mode, opening, reply=ANNUAL_PROPERTY_REPLY[lang])
            response["offer_support"] = False  # The generic support card links to ETA, not the Real Estate Tax Authority.
            return response
        if _VAGUE_QUESTION.fullmatch(_social_phrase(message)):
            return self._recovery("needs_clarification", lang, mode, opening)
        if allow_context and (topic := self._clarification_topic(message, key)):
            return self._recovery("needs_clarification", lang, mode, opening, reply=clarification(topic, lang))
        word_count = len(key.split())
        if _TAX_WORD.search(key):
            intent = "unsupported_tax" if word_count >= 3 else "needs_clarification"
        elif voice and word_count <= 3:
            intent = "unclear_audio"
        else:
            intent = "needs_clarification" if word_count <= 2 else "out_of_scope"
        return self._recovery(intent, lang, mode, opening)

    def _assessment_figures(self, message: str, previous: dict, memory: SessionMemory | None,
                            lang: str, mode: str, opening: str, today: date) -> dict | None:
        if not memory or memory.subject != "built":
            return None
        fields = {
            "assessed_rent": Choice("القيمة الإيجارية السنوية المقدّرة", "Assessed annual rental value",
                                    "assessed annual rental value", aliases=("القيمة الإيجارية السنوية", "القيمة الإيجارية", "annual rental value")),
            "taxable_base": Choice("وعاء الضريبة", "Taxable amount", "taxable amount",
                                   aliases=("الوعاء الضريبي", "وعاء الضريبة السنوي", "tax base", "taxable base")),
            "annual_tax_due": Choice("مبلغ الضريبة السنوية", "Annual tax due", "annual tax due",
                                      aliases=("الضريبة السنوية المستحقة", "annual tax amount")),
        }
        normalized = re.sub(r"(?<=\d)[,٬](?=\d{3}(?:\D|$))", "", message.translate(_AR_DIGITS)).replace("٫", ".")
        numbers = list(re.finditer(r"(?<![\w+.\-])\d{1,12}(?:\.\d{1,2})?(?!\w|\.\d)", normalized))
        if len(numbers) > 1:
            return None
        amount = numbers[0].group() if numbers else ""
        label = question_key(normalized if not amount else normalized[:numbers[0].start()] + " " + normalized[numbers[0].end():])
        if amount:
            label = re.sub(r"\b(?:جنيها?(?: مصري)?|egp|(?:egyptian )?pounds|سنويا|في السنه|per year|annually|a year)\b", "", label)
            label = " ".join(label.split())
        field = next((name for name, option in fields.items()
                      if label in map(question_key, (option.ar, option.en, *option.aliases))), "")
        if not field and (label or not amount):
            return None

        match = select_reviewed_answer(self.store, previous["reference"], today, lang)
        if not match.entry:
            return self._recovery("unsupported_tax", lang, mode, opening)
        facts = {name: fact.value for name, fact in memory.facts.items()}
        if not field:
            field = facts.get("assessment_expected", "")
        if not field:
            prompt = ("الرقم ده مكتوب جنب أنهي خانة في الإخطار: القيمة الإيجارية السنوية المقدّرة، وعاء الضريبة، ولا مبلغ الضريبة السنوية؟"
                      if lang == "ar" else "Which label is next to that figure: assessed annual rental value, taxable amount, or annual tax due?")
            return {**self._recovery("needs_clarification", lang, mode, opening, reply=prompt, choices=tuple(fields.values())),
                    "_references_previous_answer": True, "_assessment_updates": {"assessment_unlabeled": amount}}

        amount = amount or facts.get("assessment_unlabeled", "")
        updates = {"assessment_unlabeled": "", "assessment_expected": "" if amount else field}
        if not amount:
            field_label = fields[field].label(lang)
            prompt = (f"كام الرقم المكتوب في خانة «{field_label}» في الإخطار؟" if lang == "ar"
                      else f"What figure does the notice show under ‘{field_label}’?")
            return {**self._recovery("needs_clarification", lang, mode, opening, reply=prompt),
                    "_references_previous_answer": True, "_assessment_updates": updates}

        updates[field] = amount
        if field == "taxable_base":
            return self._assessment_estimate(amount, facts.get("assessed_rent", ""), updates, lang, mode, opening, today, memory)
        if field == "assessed_rent":
            prompt = ("تمام، ده رقم القيمة الإيجارية المقدّرة. هل الإخطار كاتب كمان وعاء الضريبة أو مبلغ الضريبة المستحقة؟"
                      if lang == "ar" else "Got it. Does the notice also show the taxable amount or the annual tax due?")
            choices = (fields["taxable_base"], fields["annual_tax_due"])
        else:
            prompt = ("تمام، ده مبلغ الضريبة السنوية حسب الخانة اللي ذكرتها. تحب أشرح لك الإخطار أو طريقة الحساب؟"
                      if lang == "ar" else "Got it. That’s the annual tax figure under the label you gave. Would you like help reading the notice or understanding the calculation?")
            choices = ()
        return {**self._recovery("needs_clarification", lang, mode, opening, reply=prompt, choices=choices),
                "_references_previous_answer": True, "_assessment_updates": updates}

    def _assessment_estimate(self, base: str, rent: str, updates: dict[str, str], lang: str, mode: str,
                             opening: str, today: date, memory: SessionMemory, *, reference: str = "") -> dict:
        entry = reviewed_property_answer("", today, lang, topic="assessment")
        if not entry:
            return self._recovery("unsupported_tax", lang, mode, opening)
        formatted_base = format(Decimal(base), ",f")
        formatted_rent = format(Decimal(rent), ",f") if rent else ""
        estimate = format((Decimal(base) * Decimal("0.10")).quantize(Decimal("0.01"), ROUND_HALF_UP), ",.2f").rstrip("0").rstrip(".")
        rent_ar = f"القيمة الإيجارية السنوية المقدّرة: {formatted_rent} جنيه. " if rent else ""
        rent_en = f"Assessed annual rental value: EGP {formatted_rent}. " if rent else ""
        entry = replace(entry,
                        answer_ar=f"{rent_ar}وعاء الضريبة: {formatted_base} جنيه. تقدير الضريبة السنوية قبل حوافز السداد أو تقديم الإقرار: {estimate} جنيه، بحساب ١٠٪ من وعاء الضريبة [1].",
                        answer_en=f"{rent_en}Taxable amount: EGP {formatted_base}. Estimated annual tax before filing or payment incentives: EGP {estimate}, calculated at 10% of the taxable amount [1].")
        response = self._publish_reviewed(entry, None, lang, mode, opening, today, memory, reference=reference)
        if response["intent"] == "tax_query":
            response.update(_assessment_updates=updates, _references_previous_answer=True, follow_ups=[])
        return response

    def _answer_followup(
        self, intent: FollowupIntent, previous: dict | None, memory: SessionMemory | None,
        lang: str, mode: str, opening: str, today: date,
    ) -> dict:
        if memory and memory.pending:
            prompt = ("تقصد أنهي اختيار؟" if lang == "ar" else "Which option do you mean?")
            choices = tuple(choice.label(lang) for choice in memory.pending)
            return self._recovery("needs_clarification", lang, mode, opening,
                                  reply="\n".join((prompt, *choices)), choices=memory.pending)
        if memory and memory.awaiting_date:
            return self._period_recovery(lang, mode, opening, needs_date=True)
        if intent == "clarify":
            prompt = ("تحب أبسّط الرد، أو أقول لك مصدره، أو عندك سؤال تاني؟" if lang == "ar" else
                      "Would you like a simpler explanation, the source, or help with a new question?")
            return self._recovery("needs_clarification", lang, mode, opening, reply=prompt)
        plain = intent == "simplify"
        if previous:
            if previous["matched_ids"][0].startswith("treasury-"):
                return self._restate_treasury(previous, lang, mode, opening, today, memory, plain=plain)
            match = restate_reviewed_answer(
                self.store, previous["matched_ids"][0], previous["content"], previous["lang"], today, lang,
                reference=previous.get("reference", ""),
            )
            if match.entry:
                return self._publish_reviewed(match.entry, match.citations, lang, mode, opening, today,
                                              memory, reference=match.reference, plain=plain)
            return self._recovery("unsupported_tax", lang, mode, opening)
        prompt = ("تحب أبسّط لك إيه؟ اكتب اسم الضريبة أو السؤال اللي تقصده."
                  if lang == "ar" else "What would you like me to simplify? Tell me the tax topic or question.")
        return self._recovery("needs_clarification", lang, mode, opening, reply=prompt if plain else None)

    def _restate_treasury(
        self, previous: dict, lang: str, mode: str, opening: str, today: date, memory: SessionMemory | None,
        *, plain: bool,
    ) -> dict:
        question = previous.get("origin", "")
        if memory and "transaction_date" in memory.facts and not memory.period():
            return self._period_recovery(lang, mode, opening, needs_date=True)
        candidate = treasury_answer(question_key(question), _instrument_references(question), today,
                                    transaction_window=memory.period() if memory else None)
        if candidate and (entry := treasury_citation(candidate, self.store.get_package(candidate.source_id))):
            if (entry.topic_id == previous["matched_ids"][0] and builtin_reference(entry) == previous.get("reference")
                    and previous["content"].endswith((entry.text(previous["lang"]), entry.plain_text(previous["lang"])))):
                return self._publish_reviewed(entry, None, lang, mode, opening, today, memory, plain=plain)
        return self._recovery("unsupported_tax", lang, mode, opening)

    def _period_recovery(self, lang: str, mode: str, opening: str, *, needs_date: bool) -> dict:
        if needs_date:
            prompt = ("ممكن تحدد تاريخ المعاملة باليوم والشهر والسنة؟"
                      if lang == "ar" else "What was the exact transaction date, including the day, month, and year?")
            return {**self._recovery("needs_clarification", lang, mode, opening, reply=prompt),
                    "_awaiting_date": True}
        prompt = ("المصادر المعتمدة اللي معايا مش كفاية لتحديد الحكم في تاريخ المعاملة ده."
                  if lang == "ar" else "I don't have verified guidance for that transaction date.")
        return self._recovery("unsupported_tax", lang, mode, opening, reply=prompt)

    def _publish_reviewed(
        self, entry: ReviewedAnswer, citations: list[dict] | None, lang: str, mode: str, opening: str,
        today: date, memory: SessionMemory | None, *, reference: str = "", plain: bool = False,
    ) -> dict:
        if not entry.applies(today):
            return self._recovery("unsupported_tax", lang, mode, opening)
        scope = reviewed_property_scope(entry)
        required_type = {"residential_form": "residential", "commercial_form": "standalone"}.get(scope)
        if memory and required_type:
            fact = memory.facts.get("property_type") if memory.subject == "built" else None
            if not fact or fact.value != required_type:
                return self._recovery("needs_clarification", lang, mode, opening, reply=clarification("unit", lang),
                                      choices=CHOICES["unit"])
        if (memory and memory.subject == "transfer" and scope == "transfer_rate"
                and "transaction_date" in memory.facts):
            period = memory.period()
            if (not period or (entry.effective and period[0] < entry.effective <= period[1])
                    or (entry.through and period[0] <= entry.through < period[1])):
                return self._period_recovery(lang, mode, opening, needs_date=True)
            if period[0] > today or not entry.applies(period[0]):
                return self._period_recovery(lang, mode, opening, needs_date=False)
        if citations is None:
            verified = self.store.verified_builtin_answer(entry, today, lang)
            if not verified:
                return self._recovery("unsupported_tax", lang, mode, opening)
            entry, citations = verified
        text = entry.plain_text(lang) if plain else entry.text(lang)
        if not cites_reviewed_sources(text, len(citations)):
            return self._recovery("unsupported_tax", lang, mode, opening)
        return self._verified_reply(entry, citations, lang, mode, opening, plain=plain,
                                    contextual=memory is not None, reference=reference)

    def _verified_reply(
        self, entry: ReviewedAnswer, citations: list[dict], lang: str, mode: str, opening: str,
        *, plain: bool = False, contextual: bool = False, reference: str = "",
    ) -> dict:
        title = entry.reference_ar if lang == "ar" else entry.reference_en
        script = entry.plain_text(lang) if plain else entry.text(lang)
        answer = f"{opening} {script}".strip()
        structured = None
        simple_form = _OFFICIAL_FORM_ID.fullmatch(entry.topic_id) or entry.topic_id.startswith("eta-law152-2020-form-")
        if mode == "internal" and not simple_form:
            effective = "تاريخ السريان" if lang == "ar" else "Effective"
            script_label = "نص مقترح للرد على الممول" if lang == "ar" else "Suggested script for the taxpayer"
            summary = f"{title} ({effective} {entry.effective.isoformat()})" if entry.effective else title
            answer = f"{opening} **{summary}**\n\n**{script_label}**\n\n{script}".strip()
            structured = {"decree_summary": summary, "eligibility": [script] if entry.covers_eligibility else [],
                          "key_points": [script], "suggested_script": script}
        follow_ups = DEFAULT_FOLLOW_UPS[lang]
        if contextual:
            follow_ups = ["اشرحلي بطريقة أبسط" if lang == "ar" else "Explain that in simpler terms"]
        return {
            **self._conversation_reply(lang, mode, answer, "tax_query"),
            "greeting_ack": opening or None,
            "topic_id": entry.topic_id,
            "matched": [{"id": entry.topic_id, "source": "official", "title_ar": entry.reference_ar, "title_en": entry.reference_en}],
            "citations": citations,
            "evidence": list(entry.excerpts),
            "follow_ups": [] if simple_form or plain else follow_ups,
            "structured": structured,
            "answered_by": "verified-source",
            "_review_reference": reference or builtin_reference(entry),
        }

    @cached_property
    def _dialogue_topic_vectors(self) -> list[list[float]]:
        return self.embedder.embed(list(SEMANTIC_TOPICS.values()))

    def _clarification_topic(self, message: str, key: str) -> str | None:
        """Qwen3 can suggest a clarification, but it cannot authorize an answer."""
        topics = semantic_topics(key)
        if not topics or not isinstance(self.embedder, Qwen3Embedder):
            return None
        try:
            scores = cosine_many(self.embedder.embed_one(message), self._dialogue_topic_vectors)
        except Exception:
            # The existing unsupported-answer path remains usable if Ollama is unavailable.
            return None
        ranked = sorted(zip(scores, topics), reverse=True)
        best, topic = ranked[0]
        return topic if best >= 0.56 and best - ranked[1][0] >= 0.07 else None

    def _smalltalk(self, kind: str, lang: str, mode: str) -> dict:
        intent = "greeting" if kind in _GREETING_KINDS else "smalltalk"
        return self._conversation_reply(lang, mode, _SOCIAL_REPLIES[kind][lang], intent)

    def _recovery(self, intent: str, lang: str, mode: str, opening: str = "", *, reply: str = "",
                  choices: tuple[Choice, ...] = ()) -> dict:
        reply = reply or (VOICE_REPEAT[lang] if intent == "unclear_audio" else _RECOVERY_REPLIES[intent][lang])
        response = self._conversation_reply(lang, mode, (opening + " " + reply).strip(), intent)
        response["offer_support"] = intent == "unsupported_tax"
        if intent in ("needs_clarification", "unclear_audio"):
            response["clarifying_question"] = reply
        if choices:
            response["_pending_choices"] = choices
            response["follow_ups"] = [choice.label(lang) for choice in choices]
        return response

    def clarify_topic_resume(self, lang: str, mode: str) -> dict:
        question = ("تقصد أنهي حالة من اللي اتكلمنا عنها؟ اذكر موضوع السؤال وتاريخ المعاملة أو نوع العقار لو مهم."
                    if lang == "ar" else
                    "Which earlier case do you mean? Name the topic and include the transaction date or property type if relevant.")
        return self._recovery("needs_clarification", lang, mode, reply=question)

    def _conversation_reply(self, lang: str, mode: str, answer: str, intent: str) -> dict:
        return {"lang": lang, "mode": mode, "disclaimer": DISCLAIMER[lang], "disclaimer_i18n": DISCLAIMER,
                "sample_data_note": "", "answer": answer, "confidence": 0.0, "topic_id": None,
                "matched": [], "citations": [], "evidence": [], "is_expired": False, "is_expiring_soon": False,
                "expiry_warning": None, "expiry_warning_i18n": None, "follow_ups": [],
                "escalate": False, "escalation_reason": None, "escalation_summary": None, "clarifying_question": None,
                "structured": None, "smalltalk": intent in ("greeting", "smalltalk"), "intent": intent,
                "llm_used": False, "model": None, "llm_provider": None, "answered_by": "conversation",
                "llm_fallback_reason": None, "llm_notice": None,
                "retrieval": {"backend": self.retrieval_backend, "embedding_provider": self.embedder.name,
                              "embedding_dim": self.embedder.dim}}

    def _escalation(self, message: str, history: list[dict], lang: str, mode: str, opening: str) -> dict:
        reason = "user_requested_human"
        answer = (opening + " " + HUMAN_REQUEST[lang]).strip()
        summary = self.build_summary(message, history, lang, mode, reason)
        return {**self._conversation_reply(lang, mode, answer, "human_request"),
                "escalate": True, "escalation_message": answer,
                "escalation_reason": reason, "escalation_summary": summary}

    @staticmethod
    def build_summary(message: str, history: list[dict], lang: str, mode: str, reason: str) -> str:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        reasons = {
            "out_of_scope": ("لا يوجد تيسير مطابق في قاعدة المعرفة", "No matching facilitation in the knowledge base"),
            "low_confidence": ("درجة الثقة أقل من الحد المطلوب", "Retrieval confidence below threshold"),
            "user_requested_human": ("طلب المستخدم التحدث إلى موظف", "User asked to speak to a human"),
        }
        r_ar, r_en = reasons.get(reason, (reason, reason))
        turns = [h for h in history if h.get("content")][-6:]
        if lang == "ar":
            out = ["ملخص طلب التحدث إلى موظف", "الوقت: %s" % now,
                   "القناة: %s" % ("داخلي (موظفو خدمات المستثمرين)" if mode == "internal" else "خارجي (ممول/مستثمر)"),
                   "سبب التحويل: %s" % r_ar, "", "آخر سؤال للمستخدم: %s" % message, "", "سياق المحادثة:"]
            who = {"user": "المستخدم", "assistant": "المساعد"}
            tail = ["", "الإجراء المقترح: راجع السؤال وسجّل خطوات المعالجة في التذكرة."]
        else:
            out = ["Support request summary", "Time: %s" % now,
                   "Channel: %s" % ("internal (Investor Services staff)" if mode == "internal" else "external (taxpayer/investor)"),
                   "Escalation reason: %s" % r_en, "", "User's last question: %s" % message, "", "Conversation context:"]
            who = {"user": "User", "assistant": "Assistant"}
            tail = ["", "Suggested action: review the question and record the next steps on the ticket."]
        if turns:
            for i, t in enumerate(turns, 1):
                content = re.sub(r"\s+", " ", str(t.get("content", "")))[:300]
                out.append("%d. %s: %s" % (i, who.get(t.get("role"), t.get("role", "?")), content))
        else:
            out.append("-" if lang == "en" else "- (لا يوجد سياق سابق)")
        return "\n".join(out + tail)
