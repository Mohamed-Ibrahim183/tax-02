"""Bilingual (Arabic / Egyptian colloquial / English) grounded retrieval + answer engine.

Pipeline: PII-masked query -> normalize (AR/EN, colloquial map, stemming, stopwords)
-> hybrid scoring (dense vector cosine similarity over embedded passages [app/embeddings.py]
+ BM25 over weighted fields + keyword-phrase bonus + idf-weighted coverage confidence) -> strict grounded answer built ONLY from matched entries
(+ optional LLM rephrasing through app/llm_adapter.py) -> citations, expiry check,
disclaimer, 3 follow-ups, or apology + clarifying question + human escalation.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime, timezone

from .embeddings import EmbeddingProvider, cosine_many, get_provider
from .llm_adapter import LLMAdapter, NullAdapter, model_of
from .models import FacilitationPackage
from .store import Store, bullets

# --------------------------------------------------------------------------
# Normalization
# --------------------------------------------------------------------------
_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_WORD = re.compile(r"\w+", re.UNICODE)
_HAS_AR = re.compile(r"[\u0600-\u06FF]")
_AR_LETTER = re.compile(r"[\u0621-\u064A]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")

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


def detect_lang(text: str) -> str:
    ar = len(_AR_LETTER.findall(text or ""))
    en = len(_LATIN_LETTER.findall(text or ""))
    if ar == 0 and en == 0:
        return "en"
    return "ar" if ar >= en * 0.5 and ar > 0 else "en"


# --------------------------------------------------------------------------
# Static bilingual texts
# --------------------------------------------------------------------------
DISCLAIMER = {
    "ar": "تنبيه: هذه الإجابة استرشادية فقط ولا تُعد فتوى ضريبية أو رأيًا قانونيًا ملزمًا. للحصول على قرار نهائي يرجى الرجوع إلى النص الرسمي أو التواصل مع مصلحة الضرائب المصرية.",
    "en": "Disclaimer: this answer is advisory only and is not a legally binding tax ruling (fatwa) or legal opinion. For a final decision please refer to the official text or contact the Egyptian Tax Authority.",
}
OFFICIAL_NOTE = {
    "ar": "المقتطفات مأخوذة آليًا من وثيقة رسمية منشورة على بوابة مصلحة الضرائب المصرية (قد تحتوي على أخطاء استخراج/OCR)؛ راجع النص الأصلي.",
    "en": "Excerpts were extracted automatically from an official document published on the ETA portal (may contain extraction/OCR errors); check the original text.",
}
ITIDA_NOTE = {
    "ar": "المصدر: صفحة مسار TAX-02 الرسمية على موقع هاكاثون المالية العامة (ITIDA)، وهي توضيحات للمسابقة وليست نصًا تشريعيًا؛ راجع القوانين والقرارات المشار إليها.",
    "en": "Source: the official TAX-02 track page on the Public Finance Impact Hackathon site (ITIDA); these are competition clarifications, not legal text. Check the laws and decisions it points to.",
}
ADMIN_DOC_NOTE = {
    "ar": "المقتطفات مأخوذة من مستند أو رابط أضافه مسؤول النظام (قد يحتوي على أخطاء استخراج/OCR)؛ راجع المصدر الأصلي.",
    "en": "Excerpts come from a document or link added by an administrator (may contain extraction/OCR errors); check the original source.",
}
_GREETING_RE = re.compile(
    r"^\s*(hi+|hey+|hello+|hiya|yo|good\s+(morning|afternoon|evening|night)|how\s+are\s+you\S*|thanks?(\s+you)?|thank\s+you"
    r"|ok(ay)?|bye|goodbye|who\s+are\s+you|what\s+can\s+you\s+do"
    r"|مرحب[اًا]*|اهلا|أهلا|أهلًا|اهلًا|هاي|هلا|السلام\s+عليكم\S*|سلام|صباح\s+\S+|مساء\s+\S+|ازيك|إزيك|ازيكم|عامل\s+ايه|شكرا\S*|شكرًا|تمام|مين\s+انت|انت\s+مين)"
    r"[\s!?.؟،,]*$", re.I)
SMALLTALK_FALLBACK = {
    "ar": "أهلًا بك! أنا يوسر — الضرائب أصبحت أسهل. اسألني مثلًا عن النظام الضريبي المبسط للمشروعات الصغيرة، أو الإعفاء من غرامات التأخير، أو إنهاء النزاعات الضريبية.",
    "en": "Hello! I'm Yousr — taxes have become easier. Ask me, for example, about the simplified tax regime for small businesses, late-payment penalty waivers or settling tax disputes.",
}


def is_smalltalk(message: str) -> bool:
    """Greetings / thanks / "how are you" — answered by the LLM directly (no retrieval, no escalation)."""
    return bool(_GREETING_RE.match(message or ""))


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


SAMPLE_NOTE = {
    "ar": "المحتوى مستند إلى بيانات نموذجية منظمة وليس نصًا قانونيًا رسميًا أو شاملًا.",
    "en": "Content is based on structured starter sample data, not official or exhaustive legal text.",
}
INTRO = {
    "external": {"ar": "بحسب بيانات التيسيرات الضريبية المتاحة لدي:", "en": "Based on the tax facilitation data available to me:"},
}
RELATED = {"ar": "قد يهمك أيضًا:", "en": "You may also be interested in:"}
LABELS = {
    "ar": {"ref": "المرجع", "eff": "تاريخ السريان", "exp": "تاريخ الانتهاء", "none": "غير محدد", "key": "النقاط الرئيسية",
           "elig": "الأهلية والنطاق", "script": "نص مقترح للرد على الممول", "evidence": "أقرب فقرة مطابقة"},
    "en": {"ref": "Reference", "eff": "Effective", "exp": "Expiry", "none": "not specified", "key": "Key points",
           "elig": "Eligibility & scope", "script": "Suggested script for the taxpayer", "evidence": "Closest matching passage"},
}
OUT_OF_SCOPE = {
    "ar": ("عذرًا، لم أجد في بيانات التيسيرات الضريبية المتاحة لدي إجابة موثوقة عن سؤالك، ولن أخمّن حتى لا أضللك. "
           "هل يمكنك توضيح الموضوع المقصود؟ (مثل: النظام المبسط للمشروعات الصغيرة، إنهاء المنازعات، غرامات التأخير، الإقرار المعدّل، المقاصة، خدمات المستثمرين)."),
    "en": ("Sorry, I could not find a reliable answer to your question in the tax facilitation data available to me, and I will not guess. "
           "Could you clarify the topic you mean? (e.g. simplified regime for small businesses, dispute settlement, late fees, amended returns, offsetting, investor services)."),
}
CLARIFY = {
    "ar": "أي تيسير ضريبي تقصد تحديدًا، وهل أنت ممول فرد/منشأة أم مستثمر؟",
    "en": "Which tax facilitation do you mean exactly, and are you an individual/business taxpayer or an investor?",
}
ESCALATION_NOTE = {
    "ar": "تم تحويل محادثتك إلى موظف مختص بمصلحة الضرائب المصرية مع ملخص كامل للمحادثة حتى لا تضطر لإعادة الشرح (دون أي بيانات شخصية).",
    "en": "Your conversation has been referred to an Egyptian Tax Authority specialist together with a full conversation summary, so you will not need to repeat yourself (no personal data included).",
}
HUMAN_REQUEST = {
    "ar": "بالطبع، سأحوّلك إلى موظف مختص. ",
    "en": "Of course, I am referring you to a human specialist. ",
}
DEFAULT_FOLLOW_UPS = {
    "ar": ["ما شروط الاستفادة من النظام الضريبي المبسط للمشروعات الصغيرة؟", "كيف أنهي نزاعًا ضريبيًا عن سنوات سابقة؟", "كيف أُعفى من غرامات التأخير؟"],
    "en": ["What are the conditions of the simplified tax regime for small businesses?", "How can I settle a tax dispute for previous years?", "How can I get late-payment penalties waived?"],
}
_HUMAN_RE = re.compile(
    r"(talk|speak|chat|connect)\s+(to|with)\s+(a\s+|an\s+|the\s+)?(human|person|agent|representative|someone|officer|specialist)"
    r"|human agent|real person|live agent|customer service|escalate"
    r"|اتكلم\s+(مع|الي|الى)\s+(موظف|حد|شخص|مختص)|اكلم\s+(موظف|حد|شخص|مختص)|كلمني\s+(موظف|حد)"
    r"|موظف\s+بشري|ممثل\s+(خدمه|خدمة)|شخص\s+حقيقي|موظف\s+(خدمه|خدمة)\s+العملاء|حولني\s+(ل|الي|إلى)",
    re.IGNORECASE)
_ELIG_RE = re.compile(r"^(الأهلية|الاهلية|النطاق|المستفيدون|الشرط|لا يسري|Eligibility|Scope|Beneficiaries|Condition|Not applicable)", re.I)

MIN_SCORE = 1.0
MIN_COVERAGE = 0.2
OFFICIAL_MIN_COVERAGE = 0.34  # long official documents match stray words more easily -> stricter lexical gate
K1, B_ = 1.5, 0.75
DENSE_WEIGHT = 4.0  # hybrid score = BM25 + phrase bonus + DENSE_WEIGHT * best passage cosine
RETRIEVAL_BACKEND = "hybrid: dense-vector cosine + BM25 + keyword-phrase bonus"
# Ranking weight per category: the ITIDA track brief/Q&A are competition clarifications that quote law numbers a lot,
# so they are ranked below the ETA laws/decrees/guides they point to (they still answer when nothing else matches).
CATEGORY_WEIGHT = {"itida_track": 0.7}


def is_document(p: FacilitationPackage) -> bool:
    """Long free-text sources (official PDFs, admin uploads / links): shown as closest passages, stricter gate."""
    return p.source == "official" or (p.category or "").startswith("admin_")


class Hit:
    __slots__ = ("pkg", "score", "coverage", "lexical", "dense")

    def __init__(self, pkg: FacilitationPackage, score: float, coverage: float,
                 lexical: float = 0.0, dense: float = 0.0) -> None:
        self.pkg, self.score, self.coverage = pkg, score, coverage
        self.lexical, self.dense = lexical, dense


class Assistant:
    def __init__(self, store: Store, adapter: LLMAdapter | None = None,
                 embedder: EmbeddingProvider | None = None) -> None:
        self.store = store
        self.adapter = adapter or NullAdapter()
        self.embedder = embedder or get_provider(tokenizer=tokenize)
        self._loaded_version = -1
        self.reload()

    def retrieval_info(self) -> dict:
        stats = self.store.embedding_stats()
        return {"retrieval_backend": RETRIEVAL_BACKEND, "embedding_provider": self.embedder.name,
                "embedding_dim": self.embedder.dim, "dense_weight": DENSE_WEIGHT,
                "dense_threshold": self.embedder.dense_threshold, "dense_floor": self.embedder.dense_floor,
                "indexed_vectors": len(self._vec_owner),
                "embedded_chunks": stats["embedded_chunks"], "total_chunks": stats["chunks"]}

    def _index_vectors(self, chunks) -> None:
        """Embed every passage that has no vector for the current provider, persist, and build the matrix."""
        todo = [c for c in chunks if c.embedding is None or c.embedding_model != self.embedder.name]
        if todo:
            vecs = self.embedder.embed([c.text for c in todo])
            for c, v in zip(todo, vecs):
                c.embedding, c.embedding_model = v, self.embedder.name
            self.store.set_chunk_embeddings([(c.id, c.embedding) for c in todo], self.embedder.name)
        self._vec_matrix = [c.embedding for c in chunks if c.embedding]
        self._vec_owner = [c.package_id for c in chunks if c.embedding]

    # ---- index ---------------------------------------------------------
    def reload(self) -> None:
        self.packages = self.store.list_packages()
        self.by_id = {p.id: p for p in self.packages}
        self._docs: list[Counter] = []
        self._phrases: list[set[str]] = []
        for p in self.packages:
            tf: Counter = Counter()
            for text, w in ((p.title_ar, 3), (p.title_en, 3), (p.summary_ar, 1.5), (p.summary_en, 1.5),
                            (p.details_ar, 1), (p.details_en, 1), (" ".join(p.keywords_ar), 3), (" ".join(p.keywords_en), 3)):
                for tok in tokenize(text):
                    tf[tok] += w
            self._docs.append(tf)
            phrases = set()
            for kw in list(p.keywords_ar) + list(p.keywords_en):
                toks = tokenize(kw)
                if len(toks) >= 2:
                    phrases.add(" ".join(toks))
            self._phrases.append(phrases)
        n = max(len(self._docs), 1)
        self._avgdl = sum(sum(d.values()) for d in self._docs) / n if self._docs else 1.0
        self._df: Counter = Counter()
        for d in self._docs:
            for t in d:
                self._df[t] += 1
        self._n = len(self._docs)
        self._loaded_version = self.store.version
        chunks: dict[tuple[str, str], list[str]] = {}
        all_chunks = self.store.list_chunks()
        for c in all_chunks:
            if c.position >= 0:  # position -1 = header passage (vector index only)
                chunks.setdefault((c.package_id, c.lang), []).append(c.text)
        self._chunks = chunks
        self._index_vectors(all_chunks)

    def _ensure_fresh(self) -> None:
        if self._loaded_version != self.store.version:
            self.reload()

    def _idf(self, term: str) -> float:
        df = self._df.get(term, 0)
        return math.log(1 + (self._n - df + 0.5) / (df + 0.5))

    # ---- retrieval -----------------------------------------------------
    def retrieve(self, query: str) -> tuple[list[Hit], float]:
        terms = list(dict.fromkeys(tokenize(query)))
        if not terms or not self._docs:
            return [], 0.0
        qjoined = " " + " ".join(tokenize(query)) + " "
        total_idf = sum(self._idf(t) if t in self._df else math.log(1 + (self._n + 0.5) / 0.5) for t in terms) or 1.0
        dense_by_pkg: dict[str, float] = {}
        if self._vec_matrix:
            sims = cosine_many(self.embedder.embed_one(query), self._vec_matrix)
            for pid, sim in zip(self._vec_owner, sims):
                if sim > dense_by_pkg.get(pid, -1.0):
                    dense_by_pkg[pid] = sim
        dense_min = self.embedder.dense_threshold
        hits: list[Hit] = []
        for p, tf, phrases in zip(self.packages, self._docs, self._phrases):
            dl = sum(tf.values())
            score = 0.0
            matched_idf = 0.0
            for t in terms:
                f = tf.get(t, 0)
                if not f:
                    continue
                idf = self._idf(t)
                matched_idf += idf
                score += idf * f * (K1 + 1) / (f + K1 * (1 - B_ + B_ * dl / self._avgdl))
            bonus = sum(1.5 for ph in phrases if (" " + ph + " ") in qjoined)
            if score > 0:
                score += min(bonus, 3.0)
            coverage = min(1.0, matched_idf / total_idf)
            dense = max(0.0, dense_by_pkg.get(p.id, 0.0))
            weight = CATEGORY_WEIGHT.get(p.category, 1.0)
            hits.append(Hit(p, (score + DENSE_WEIGHT * dense) * weight, coverage, lexical=score, dense=dense))
        hits.sort(key=lambda h: h.score, reverse=True)
        # Gate: a lexical match with enough query coverage, OR a strong dense (semantic) match on its own.
        floor = self.embedder.dense_floor if self._vec_matrix else 0.0
        confident = [h for h in hits
                     if (h.lexical >= MIN_SCORE and h.dense >= floor
                         and h.coverage >= (OFFICIAL_MIN_COVERAGE if is_document(h.pkg) else MIN_COVERAGE))
                     or h.dense >= dense_min]
        return confident, (hits[0].coverage if hits else 0.0)

    def _evidence(self, pkg: FacilitationPackage, query: str, lang: str, k: int = 2) -> list[str]:
        qt = set(tokenize(query))
        scored = []
        for i, text in enumerate(self._chunks.get((pkg.id, lang), [])):
            overlap = len(qt & set(tokenize(text)))
            if overlap:
                scored.append((overlap, -i, text))
        scored.sort(reverse=True)
        return [t for _, _, t in scored[:k]]

    # ---- main entry ----------------------------------------------------
    def answer(self, message: str, *, mode: str = "external", lang: str = "auto",
               history: list[dict] | None = None, today: date | None = None,
               session_id: str = "-", conversational: bool = False, voice: bool = False, on_delta=None) -> dict:
        """Grounded answer: retrieval first, then the LLM writes the reply from the retrieved passages (cited).
        conversational=True (the chat UI) lets the LLM see the conversation history (adapter.chat instead of
        synthesize). on_delta streams the LLM tokens (voice calls). Greetings / small talk go straight to the
        LLM without retrieval or escalation. Every response says which model wrote it (model / answered_by)."""
        self._ensure_fresh()
        today = today or date.today()
        mode = mode if mode in ("external", "internal") else "external"
        history = history or []
        lang = lang if lang in ("ar", "en") else detect_lang(message)

        wants_human = bool(_HUMAN_RE.search(message))
        prev_users = [h.get("content", "") for h in history if h.get("role") == "user"]
        cur = tokenize(message)
        if not wants_human and (is_smalltalk(message) or (not cur and not prev_users)):
            return self._smalltalk(message, history, lang, mode, voice, on_delta)
        if not cur and prev_users:  # "tell me more" / "and then?": only stopwords -> stay on the previous topic
            message_q = prev_users[-1] + " " + message
        else:
            message_q = message
        hits, best_cov = self.retrieve(message_q)
        if conversational and prev_users and 0 < len(cur) <= 6 and (hits or all(t in self._df for t in cur)):
            # AI chat mode: a short follow-up ("and the rates?") is retrieved together with the previous user
            # turn, so the conversation keeps its topic; a new topic still ranks through its own words.
            ctx_hits, ctx_cov = self.retrieve(prev_users[-1] + " " + message)
            if ctx_hits:
                hits, best_cov = ctx_hits, ctx_cov
        if not hits:
            # Contextual follow-up ("and the deadline?"): only when every word is known to the index,
            # so genuinely off-topic words (e.g. "passport") never inherit the previous topic.
            if prev_users and 0 < len(cur) <= 4 and all(t in self._df for t in cur):
                hits, best_cov = self.retrieve(prev_users[-1] + " " + message)

        base = {"lang": lang, "mode": mode, "disclaimer": DISCLAIMER[lang], "disclaimer_i18n": DISCLAIMER,
                "sample_data_note": SAMPLE_NOTE[lang], "llm_used": False,
                "retrieval": {"backend": RETRIEVAL_BACKEND, "embedding_provider": self.embedder.name,
                              "embedding_dim": self.embedder.dim}}

        if wants_human or not hits:
            reason = "user_requested_human" if wants_human else ("out_of_scope" if best_cov < MIN_COVERAGE else "low_confidence")
            resp = self._escalation(base, message, history, lang, mode, reason, session_id, wants_human)
            said = None
            if conversational and not wants_human:
                # Let the LLM say (in context) that the corpus does not cover this; never invent an answer.
                said = self.adapter.chat(history=history, message=message, lang=lang, mode=mode, contexts=[],
                                         voice=voice, on_delta=on_delta)
                if said:
                    resp["answer"] = said + "\n\n" + ESCALATION_NOTE[lang]
            resp.update(llm_meta(self.adapter, said))
            return resp

        top = hits[0]
        related = [h for h in hits[1:3] if h.score >= 0.6 * top.score]
        if top.pkg.source == "official":
            base["sample_data_note"] = (ITIDA_NOTE if top.pkg.category == "itida_track" else OFFICIAL_NOTE)[lang]
        elif is_document(top.pkg):
            base["sample_data_note"] = ADMIN_DOC_NOTE[lang]
        used = [top] + related
        expired = [h.pkg for h in used if h.pkg.is_expired(today)]
        soon = [h.pkg for h in used if (not h.pkg.is_expired(today)) and (h.pkg.days_left(today) is not None) and h.pkg.days_left(today) <= 30]

        expiry_i18n = None
        if expired:
            expiry_i18n = {
                "ar": "تنبيه انتهاء المهلة: " + "؛ ".join("انتهت مهلة «%s» بتاريخ %s" % (p.title_ar, p.expiry_date) for p in expired)
                      + ". قد لا يمكن الاستفادة منها إلا بتمديد رسمي، يرجى التأكد من مصلحة الضرائب.",
                "en": "Deadline expired: " + "; ".join("the window for \"%s\" ended on %s" % (p.title_en, p.expiry_date) for p in expired)
                      + ". It may only be usable if an official extension is announced; please confirm with the Tax Authority.",
            }
        elif soon:
            expiry_i18n = {
                "ar": "تنبيه: تنتهي مهلة " + "؛ ".join("«%s» بتاريخ %s (متبقي %d يومًا)" % (p.title_ar, p.expiry_date, p.days_left(today)) for p in soon) + ".",
                "en": "Heads-up: " + "; ".join("\"%s\" ends on %s (%d days left)" % (p.title_en, p.expiry_date, p.days_left(today)) for p in soon) + ".",
            }

        self._last_query = message
        evidence = self._evidence(top.pkg, message, lang)
        if not evidence and is_document(top.pkg) and lang != "ar":
            evidence = self._evidence(top.pkg, message, "ar")
        if mode == "internal":
            answer, structured = self._internal_answer(top.pkg, related, lang, today, evidence)
        else:
            answer, structured = self._external_answer(top.pkg, related, lang, today), None

        llm_used = False
        contexts = [self._context(h.pkg, message, lang) for h in used]
        if conversational:
            rewritten = self.adapter.chat(history=history, message=message, lang=lang, mode=mode, contexts=contexts,
                                          voice=voice, on_delta=on_delta)
        else:
            rewritten = self.adapter.synthesize(question=message, lang=lang, mode=mode, contexts=contexts)
        if rewritten:
            answer, llm_used = rewritten, True
        if expiry_i18n:
            answer = expiry_i18n[lang] + "\n\n" + answer

        resp = {
            **base,
            "answer": answer,
            "llm_used": llm_used,
            "confidence": round(top.coverage, 2),
            "topic_id": top.pkg.id,
            "matched": [{"id": h.pkg.id, "title_ar": h.pkg.title_ar, "title_en": h.pkg.title_en, "score": round(h.score, 2),
                         "bm25": round(h.lexical, 2), "dense": round(h.dense, 3), "source": h.pkg.source} for h in used],
            "citations": [self._citation(h.pkg, lang, today) for h in used],
            "evidence": evidence,
            "is_expired": bool(expired),
            "is_expiring_soon": bool(soon) and not expired,
            "expiry_warning": expiry_i18n[lang] if expiry_i18n else None,
            "expiry_warning_i18n": expiry_i18n,
            "follow_ups": self._follow_ups(top.pkg, used, lang, message),
            "escalate": False,
            "escalation_reason": None,
            "escalation_summary": None,
            "clarifying_question": None,
            "structured": structured,
        }
        resp.update(llm_meta(self.adapter, rewritten))
        return resp

    def _smalltalk(self, message: str, history: list[dict], lang: str, mode: str, voice: bool, on_delta) -> dict:
        said = self.adapter.chat(history=history, message=message, lang=lang, mode=mode, contexts=[],
                                 smalltalk=True, voice=voice, on_delta=on_delta)
        resp = {"lang": lang, "mode": mode, "disclaimer": DISCLAIMER[lang], "disclaimer_i18n": DISCLAIMER,
                "sample_data_note": "", "answer": said or SMALLTALK_FALLBACK[lang], "confidence": 0.0, "topic_id": None,
                "matched": [], "citations": [], "evidence": [], "is_expired": False, "is_expiring_soon": False,
                "expiry_warning": None, "expiry_warning_i18n": None, "follow_ups": DEFAULT_FOLLOW_UPS[lang][:3],
                "escalate": False, "escalation_reason": None, "escalation_summary": None, "clarifying_question": None,
                "structured": None, "smalltalk": True,
                "retrieval": {"backend": RETRIEVAL_BACKEND, "embedding_provider": self.embedder.name,
                              "embedding_dim": self.embedder.dim}}
        resp.update(llm_meta(self.adapter, said))
        return resp

    # ---- builders ------------------------------------------------------
    def _context(self, p: FacilitationPackage, query: str, lang: str, max_chars: int = 2200) -> str:
        """One numbered LLM source: title, the most relevant text (closest passages for long documents),
        reference, URL and dates, so the model can cite it and keep the expiry facts."""
        if is_document(p):
            body = self._evidence(p, query, lang, k=4) or self._evidence(p, query, "ar", k=4) or self._evidence(p, query, "en", k=4)
            body = body or (self._chunks.get((p.id, lang), []) or self._chunks.get((p.id, "ar"), []))[:3]
            text = "\n".join(body)
        else:
            text = p.summary(lang) + "\n" + p.details(lang)
        text = text if len(text) <= max_chars else text[:max_chars] + "…"
        return "%s\n%s\n(Reference: %s; URL: %s; effective: %s; expiry: %s)" % (
            p.title(lang), text, p.reference(lang), p.source_url, p.effective_date or "not stated", p.expiry_date or "none")

    @staticmethod
    def _citation(p: FacilitationPackage, lang: str, today: date) -> dict:
        return {"id": p.id, "title": p.title(lang), "reference": p.reference(lang), "reference_ar": p.source_reference_ar,
                "reference_en": p.source_reference_en, "source_url": p.source_url, "effective_date": p.effective_date,
                "expiry_date": p.expiry_date, "is_expired": p.is_expired(today)}

    def _points(self, p: FacilitationPackage, lang: str) -> list[str]:
        """Bullets to show. Official documents are long: show only the passages closest to the query."""
        if is_document(p):
            q = getattr(self, "_last_query", "")
            pts = self._evidence(p, q, lang, k=3) or self._evidence(p, q, "ar", k=3)
            if not pts:
                pts = self._chunks.get((p.id, lang), [])[:2] or self._chunks.get((p.id, "ar"), [])[:2]
            return [x if len(x) <= 600 else x[:600] + "…" for x in pts]
        return bullets(p.details(lang))

    def _external_answer(self, p: FacilitationPackage, related: list[Hit], lang: str, today: date) -> str:
        L = LABELS[lang]
        lines = [INTRO["external"][lang], "", "**%s**" % p.title(lang), p.summary(lang), ""]
        lines += ["- " + b for b in self._points(p, lang)]
        lines += ["", "%s: %s — %s: %s" % (L["ref"], p.reference(lang), L["eff"], p.effective_date)]
        if related:
            lines += ["", RELATED[lang]] + ["- " + h.pkg.title(lang) for h in related]
        return "\n".join(lines)

    def _internal_answer(self, p: FacilitationPackage, related: list[Hit], lang: str, today: date,
                         evidence: list[str]) -> tuple[str, dict]:
        L = LABELS[lang]
        pts = self._points(p, lang)
        elig = [b for b in pts if _ELIG_RE.match(b)] or pts[:1]
        key = [b for b in pts if b not in elig]
        decree = "%s — %s (%s %s | %s %s)" % (p.title(lang), p.reference(lang), L["eff"], p.effective_date, L["exp"], p.expiry_date or L["none"])
        if lang == "ar":
            script = "يمكنني إفادتكم بأن «%s»: %s" % (p.title_ar, p.summary_ar)
            script += " ننوّه بأن هذه المعلومة استرشادية، ويُرجى مراجعة النص الرسمي والمواعيد الحالية قبل تقديم الطلب."
            if p.is_expired(today):
                script += " كما نفيد بأن مهلة هذا التيسير انتهت بتاريخ %s ما لم يصدر تمديد رسمي." % p.expiry_date
        else:
            script = "I can confirm that \"%s\": %s" % (p.title_en, p.summary_en)
            script += " Please note this information is advisory; kindly check the official text and current deadlines before applying."
            if p.is_expired(today):
                script += " Please also note the window for this facilitation ended on %s unless an official extension was issued." % p.expiry_date
        lines = ["**%s**" % decree, "", "**%s**" % L["elig"]] + ["- " + b for b in elig]
        if key:
            lines += ["", "**%s**" % L["key"]] + ["- " + b for b in key]
        if evidence:
            lines += ["", "**%s**" % L["evidence"]] + ["> " + e for e in evidence[:1]]
        lines += ["", "**%s**" % L["script"], script]
        if related:
            lines += ["", RELATED[lang]] + ["- " + h.pkg.title(lang) for h in related]
        structured = {"decree_summary": decree, "eligibility": elig, "key_points": key, "suggested_script": script}
        return "\n".join(lines), structured

    def _follow_ups(self, top: FacilitationPackage, used: list[Hit], lang: str, message: str) -> list[str]:
        out = list(top.follow_ups(lang))
        for h in used[1:]:
            q = ("ما شروط وتفاصيل «%s»؟" % h.pkg.title_ar) if lang == "ar" else ("What are the conditions of \"%s\"?" % h.pkg.title_en)
            out.append(q)
        for p in self.packages:
            if len(dict.fromkeys(out)) >= 3:
                break
            if p.id != top.id:
                out.append(("ما شروط وتفاصيل «%s»؟" % p.title_ar) if lang == "ar" else ("What are the conditions of \"%s\"?" % p.title_en))
        out += DEFAULT_FOLLOW_UPS[lang]
        uniq = [q for q in dict.fromkeys(out) if q.strip() != message.strip()]
        return uniq[:3]

    def _escalation(self, base: dict, message: str, history: list[dict], lang: str, mode: str,
                    reason: str, session_id: str, wants_human: bool) -> dict:
        clarifying = CLARIFY[lang]
        if wants_human:
            answer = HUMAN_REQUEST[lang] + ESCALATION_NOTE[lang]
        else:
            answer = OUT_OF_SCOPE[lang] + "\n\n" + clarifying + "\n\n" + ESCALATION_NOTE[lang]
        summary = self.build_summary(message, history, lang, mode, reason, session_id)
        return {
            **base,
            "answer": answer,
            "confidence": 0.0,
            "topic_id": None,
            "matched": [],
            "citations": [],
            "evidence": [],
            "is_expired": False,
            "is_expiring_soon": False,
            "expiry_warning": None,
            "expiry_warning_i18n": None,
            "follow_ups": DEFAULT_FOLLOW_UPS[lang][:3],
            "escalate": True,
            "escalation_reason": reason,
            "escalation_summary": summary,
            "clarifying_question": clarifying,
            "structured": None,
        }

    @staticmethod
    def build_summary(message: str, history: list[dict], lang: str, mode: str, reason: str, session_id: str) -> str:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        reasons = {
            "out_of_scope": ("لا يوجد تيسير مطابق في قاعدة المعرفة", "No matching facilitation in the knowledge base"),
            "low_confidence": ("درجة الثقة أقل من الحد المطلوب", "Retrieval confidence below threshold"),
            "user_requested_human": ("طلب المستخدم التحدث إلى موظف", "User asked to speak to a human"),
        }
        r_ar, r_en = reasons.get(reason, (reason, reason))
        turns = [h for h in history if h.get("content")][-6:]
        if lang == "ar":
            out = ["ملخص تحويل إلى موظف مصلحة الضرائب (بدون بيانات شخصية)", "الجلسة: %s" % session_id, "الوقت: %s" % now,
                   "القناة: %s" % ("داخلي (موظفو خدمات المستثمرين)" if mode == "internal" else "خارجي (ممول/مستثمر)"),
                   "سبب التحويل: %s" % r_ar, "", "آخر سؤال للمستخدم: %s" % message, "", "سياق المحادثة:"]
            who = {"user": "المستخدم", "assistant": "المساعد"}
            tail = ["", "الإجراء المقترح: مراجعة السؤال وتقديم رد رسمي، وإضافة التيسير لقاعدة المعرفة إن لزم.",
                    "الخصوصية: لم تُحفظ أي أرقام قومية أو أرقام تسجيل ضريبي (قانون 151 لسنة 2020)."]
        else:
            out = ["ETA human handoff summary (zero personal data)", "Session: %s" % session_id, "Time: %s" % now,
                   "Channel: %s" % ("internal (Investor Services staff)" if mode == "internal" else "external (taxpayer/investor)"),
                   "Escalation reason: %s" % r_en, "", "User's last question: %s" % message, "", "Conversation context:"]
            who = {"user": "User", "assistant": "Assistant"}
            tail = ["", "Suggested action: review the question, reply officially, and add the facilitation to the knowledge base if missing.",
                    "Privacy: no national IDs or tax registration numbers were stored (Law No. 151 of 2020)."]
        if turns:
            for i, t in enumerate(turns, 1):
                content = re.sub(r"\s+", " ", str(t.get("content", "")))[:300]
                out.append("%d. %s: %s" % (i, who.get(t.get("role"), t.get("role", "?")), content))
        else:
            out.append("-" if lang == "en" else "- (لا يوجد سياق سابق)")
        return "\n".join(out + tail)
