"""Match paraphrases to reviewed answers without letting the matcher publish claims."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace
from datetime import date
from threading import RLock
from typing import Callable

from .embeddings import EmbeddingProvider, HashingEmbedder, cosine_many
from .income_tax import REVIEWED_INCOME_PROVISIONS
from .investment import reviewed_investment_answers
from .llm_adapter import LLMAdapter
from .property_answers import PROPERTY_REVIEW_CATALOG, reviewed_property_scope
from .models import parse_date
from .reviewed_answers import MANAGED_ETA_PREFIX, MANAGED_PROPERTY_PREFIX, build_reply
from .session_context import subject_for, subject_for_answer
from .stamp_levy import REVIEWED_STAMP_LEVY_ANSWERS
from .store import Store
from .tax_answers import (ETA_REVIEWED_ANSWERS, REVIEWED_FILING_GUIDANCE, SMALL_PROJECT_FORM_IDS, ReviewedAnswer, question_key,
                          review_applies, small_project_form_answer)
from .vat_amendments import REVIEWED_VAT_ANSWERS, vat_amendment_answer


_MANAGED_BUILTINS = {
    **{MANAGED_ETA_PREFIX + entry.topic_id: (entry, entry) for entry in ETA_REVIEWED_ANSWERS},
    **{MANAGED_PROPERTY_PREFIX + topic: pair for topic, pair in PROPERTY_REVIEW_CATALOG.items()},
}
_ASSESSMENT = MANAGED_PROPERTY_PREFIX + "assessment"
_ASSESSMENT_NOTICE = MANAGED_PROPERTY_PREFIX + "assessment_notice"


def is_property_assessment_reference(reference: str) -> bool:
    return reference.startswith(f"{_ASSESSMENT}:") or any(
        reference == builtin_reference(entry) for entry in PROPERTY_REVIEW_CATALOG["assessment"]
    )


_REVIEWED_TOPIC_SCOPES = {
    _ASSESSMENT: (
        "General calculation or valuation basis of the annual tax on buildings."
    ),
    _ASSESSMENT_NOTICE: (
        "Interpretation of an assessed rental value shown on a property-tax notice or assessment letter. "
        "The question must be about the notice, its value field, or what the figure on it means."
    ),
    MANAGED_PROPERTY_PREFIX + "transfer_rate": (
        "Practical questions about the tax rate and payment period for a covered property sale or transfer."
    ),
    "eta-gazette-correction-149-150-151-of-2026-provision-page-2": (
        "Look up the wording or rate in corrected Article 42 of Income Tax Law 91/2005. "
        "This provision summary does not answer a request about the payment deadline."
    ),
    "eta-law-no-158-of-2018-provision-page-1": (
        "Historical Article 42 as amended by Law 158/2018, including the former treatment of land and villages. "
        "The question must ask about the historical version, not the current or Gazette-corrected wording."
    ),
}
_ARTICLE = re.compile(
    r"\b(?:articles?|(?:(?:[بل]?ال)|لل)?ماده) (?:no |رقم )?"
    r"(\d{1,3})(?: (bis|ter|مكرر\w*))?\b",
)
_FORM = re.compile(r"\b(?:form|(?:ال)?نموذج) (?:no |number |رقم )?(\d{1,3}(?: \d{1,2})?)\b")
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_NOTICE_MENTION = re.compile(
    r"\b(?:notice|letter|assessment statement|assessed (?:annual )?rental value|"
    r"(?:ال)?(?:اخطار|اشعار|خطاب|جواب)|ورقه (?:التقدير|العوايد)|"
    r"القيمه الايجاريه (?:السنويه )?المقدره)\b",
)


def _articles(key: str) -> set[tuple[str, str]]:
    return {(number, "bis" if suffix.startswith("مكرر") else suffix) for number, suffix in _ARTICLE.findall(key)}


@dataclass(frozen=True)
class _Option:
    topic_id: str
    label_ar: str
    label_en: str
    question_examples: tuple[str, ...]
    reviewed_text: str
    reviewed_text_ar: str
    managed_id: str | None = None
    revision: int | None = None
    entry: ReviewedAnswer | None = None
    legal_references: tuple[str, ...] = ()
    scope: str = ""

    def label(self, lang: str) -> str:
        return self.label_ar if lang == "ar" else self.label_en

    def context(self) -> str:
        return "\n".join((self.label_ar, self.label_en, *self.question_examples, self.reviewed_text_ar,
                          self.reviewed_text, *self.legal_references, self.scope))

    def is_managed_route(self, answer_id: str) -> bool:
        if self.managed_id:
            return self.managed_id == answer_id
        return self.entry in _MANAGED_BUILTINS[answer_id]

    def reference(self) -> str:
        if self.managed_id:
            return f"{self.managed_id}:{self.revision}"
        return builtin_reference(self.entry)


def builtin_reference(entry: ReviewedAnswer) -> str:
    # Both property-tax language variants share this identity. Evidence is
    # rechecked against the official passages for the language actually served.
    fields = (entry.topic_id, entry.reference_ar, entry.reference_en, entry.answer_ar, entry.answer_en)
    return "builtin:" + hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class SemanticMatch:
    entry: ReviewedAnswer | None = None
    citations: list[dict] | None = None
    choices: tuple[str, ...] = ()
    reference: str = ""
    choice_refs: tuple[tuple[str, str, str, str | None], ...] = ()
    aspect: str = ""


class ReviewedQuestionRanker:
    """Rank all reviewed profiles locally before asking the classifier to compare them."""

    def __init__(self, embedder: EmbeddingProvider) -> None:
        self.embedder = embedder
        self._lock = RLock()
        self._vectors: dict[str, list[float]] = {}

    def shortlist(self, question: str, options: list[_Option]) -> list[_Option]:
        if len(options) <= 8 or isinstance(self.embedder, HashingEmbedder):
            return options
        profiles = [option.context() for option in options]
        example_profiles = [
            ("\n".join(option.question_examples), option) for option in options if option.question_examples
        ]
        texts = profiles + [profile for profile, _ in example_profiles]
        try:
            with self._lock:
                missing = list(dict.fromkeys(profile for profile in texts if profile not in self._vectors))
                if missing:
                    vectors = self.embedder.embed(missing)
                    self._vectors.update(zip(missing, vectors, strict=True))
                if len(self._vectors) > 2 * len(texts) + 128:
                    self._vectors = {profile: self._vectors[profile] for profile in texts}
                matrix = [self._vectors[profile] for profile in texts]
            scores = cosine_many(self.embedder.embed_one(question), matrix)
        except Exception:
            return options
        ranked = sorted(zip(scores[:len(profiles)], options), key=lambda item: item[0], reverse=True)
        # Keep borderline candidates for the ambiguity check instead of trusting the top cosine score.
        cutoff = ranked[7][0] - 0.02
        selected = [option for score, option in ranked[:12] if score >= cutoff]
        # A familiar question may be unlike its statutory answer. Compare question examples
        # separately so that the longer bilingual profiles do not hide that match.
        ranked_examples = sorted(zip(scores[len(profiles):], (option for _, option in example_profiles)),
                                 key=lambda item: item[0], reverse=True)
        return selected + [option for _, option in ranked_examples[:3] if option not in selected]


def _active_window(content, today: date) -> bool:
    return review_applies(parse_date(content["effective_date"]), parse_date(content["expiry_date"]), today)


def _options(store: Store, today: date, lang: str) -> list[_Option]:
    reviews = store.reviewed_answer_list()
    managed = {row["id"] for row in reviews}
    result = []
    for row in reviews:
        content = row["content"]
        if row["status"] != "approved" or not _active_window(content, today):
            continue
        en, ar = content["questions_en"], content["questions_ar"]
        references = tuple(value for item in content["evidence"] for field in ("reference_ar", "reference_en")
                           if (value := item.get(field)))
        result.append(_Option(content.get("legacy_topic_id", row["id"]), ar[0], en[0],
                              tuple(ar[:3] + en[:3]), content["answer_en"], content["answer_ar"],
                              managed_id=row["id"], revision=row["revision"], legal_references=references,
                              scope=_REVIEWED_TOPIC_SCOPES.get(row["id"], "")))

    # An editor-managed record always owns its topic, including after it is withdrawn.
    builtins = [(ar, en, _REVIEWED_TOPIC_SCOPES.get(answer_id, ""))
                for answer_id, (ar, en) in _MANAGED_BUILTINS.items() if answer_id not in managed]
    builtins += [(entry, entry, "") for entry in (
        *REVIEWED_STAMP_LEVY_ANSWERS, *REVIEWED_VAT_ANSWERS, *reviewed_investment_answers(today),
    )]
    for provision in REVIEWED_INCOME_PROVISIONS:
        if entry := provision.answer(store.get_package(provision.source_id)):
            builtins.append((entry, entry, ""))
    for source_id in SMALL_PROJECT_FORM_IDS:
        if entry := small_project_form_answer(store.get_package(source_id)):
            builtins.append((entry, entry, ""))
    for ar, en, scope in builtins:
        entry = ar if lang == "ar" else en
        if entry.applies(today):
            result.append(_Option(entry.topic_id, ar.reference_ar, en.reference_en,
                                  entry.questions[:6], en.answer_en, ar.answer_ar, entry=entry,
                                  legal_references=tuple(source.reference_en for source in entry.supporting_sources),
                                  scope=scope or _REVIEWED_TOPIC_SCOPES.get(entry.topic_id, "")))
    return result


def match_reviewed_answer(
    store: Store, adapter: LLMAdapter, ranker: ReviewedQuestionRanker, question: str, today: date, lang: str,
    *, instrument_references: Callable[[str], frozenset[tuple[str, int, int]]],
    context_subject: str | None = None,
) -> SemanticMatch:
    key = question_key(question)
    if not adapter.supports_reviewed_matching or not key or len(question) > 1200:
        return SemanticMatch()
    instruments = instrument_references(question)
    articles, forms, years = _articles(key), set(_FORM.findall(key)), set(_YEAR.findall(key))

    options = []
    for option in _options(store, today, lang):
        # An explicit reference may narrow the candidates, even if the wording around it is novel.
        context = option.context()
        context_key = question_key(context)
        if (instruments and not instruments <= instrument_references(context)
                or articles - _articles(context_key)
                or forms - set(_FORM.findall(context_key))
                or years - set(_YEAR.findall(context_key))):
            continue
        options.append(option)
    if not options:
        return SemanticMatch()

    options = ranker.shortlist(question, options)
    payload = [{"option": i, "question_examples": list(dict.fromkeys(
                    (option.label_ar, option.label_en, *option.question_examples[:2]))),
                "reviewed_reply": option.reviewed_text, "references": option.legal_references,
                **({"scope": option.scope} if option.scope else {})}
               for i, option in enumerate(options, 1)]
    result = adapter.match_reviewed_questions(question, payload)
    if not result or result["intent"] == "unsupported":
        return SemanticMatch()
    subject = subject_for(key) or context_subject
    matches = [options[index - 1] for index in result["options"]]
    if result["intent"] == "answer":
        # The assessment-notice reply requires a notice, even if the classifier selects it.
        option = matches[0]
        option_subject = subject_for_answer(option.topic_id)
        if subject and subject != "property" and option_subject and subject != option_subject:
            # A VAT amendment can explicitly address repeal of a stamp-tax rule.
            amendment = vat_amendment_answer(key, instruments, today) if option_subject == "vat" else None
            if not amendment or amendment.topic_id != option.topic_id:
                return SemanticMatch()
        if option.is_managed_route(_ASSESSMENT_NOTICE) and not _NOTICE_MENTION.search(key):
            return SemanticMatch()
        return _resolve_option(store, option, today, lang)

    aspect = result["aspect"]
    # The notice reply repeats the general basis of assessment as context.
    # Without a notice or its value field, that overlap is not a second reading.
    if not _NOTICE_MENTION.search(key) and any(option.is_managed_route(_ASSESSMENT) for option in matches):
        matches = [option for option in matches if not option.is_managed_route(_ASSESSMENT_NOTICE)]
    unique = {option.label(lang): option for option in reversed(matches)}
    unique_matches = [option for option in matches if unique[option.label(lang)] is option][:4]
    if aspect not in {"scope", "action"} or len(unique_matches) < 2 or len(unique) != len(matches):
        return SemanticMatch(aspect=aspect)
    # Only currently verifiable options may be selected by ordinal.
    available = [(option, match.entry) for option in unique_matches
                 if (match := _resolve_option(store, option, today, lang)).entry]
    if len(available) < 2:
        return SemanticMatch(aspect=aspect)
    selectable = tuple((option.label_ar, option.label_en, option.reference(), reviewed_property_scope(entry))
                       for option, entry in available)
    return SemanticMatch(choices=tuple(option.label(lang) for option, _ in available), choice_refs=selectable, aspect=aspect)


def _resolve_option(store: Store, option: _Option, today: date, lang: str) -> SemanticMatch:
    if option.managed_id:
        review = store.published_reviewed_answer("", today, route_id=option.managed_id, lang=lang)
        if review and review[0]["revision"] == option.revision:
            entry, citations = build_reply(*review, lang)
            if option.managed_id == _ASSESSMENT:
                assessment = PROPERTY_REVIEW_CATALOG["assessment"][0]
                if (entry.answer_ar, entry.answer_en) == (assessment.answer_ar, assessment.answer_en):
                    entry = replace(entry, plain_ar=assessment.plain_ar, plain_en=assessment.plain_en)
            return SemanticMatch(entry, citations, reference=option.reference())
    elif option.entry:
        if any(store.reviewed_answer_is_managed(answer_id) for answer_id, pair in _MANAGED_BUILTINS.items()
               if option.entry is pair[0] or option.entry is pair[1]):
            return SemanticMatch()
        if verified := store.verified_builtin_answer(option.entry, today, lang):
            return SemanticMatch(*verified, reference=option.reference())
    return SemanticMatch()


def restate_reviewed_answer(
    store: Store, topic_id: str, previous_text: str, previous_lang: str, today: date, lang: str, *, reference: str = "",
) -> SemanticMatch:
    """Recheck the active answer and its evidence. History identifies the reply but cannot supply claims."""
    for entry in REVIEWED_FILING_GUIDANCE:
        handle = builtin_reference(entry)
        if (entry.topic_id == topic_id and (not reference or reference == handle)
                and previous_text.endswith((entry.text(previous_lang), entry.plain_text(previous_lang)))):
            if verified := store.verified_builtin_answer(entry, today, lang):
                return SemanticMatch(*verified, reference=handle)
    for option in _options(store, today, lang):
        if option.topic_id != topic_id or (reference and reference != option.reference()):
            continue
        match = _resolve_option(store, option, today, lang)
        if match.entry and " ".join(previous_text.split()).endswith(tuple(
            " ".join(text.split()) for text in (match.entry.text(previous_lang), match.entry.plain_text(previous_lang))
        )):
            return match
    return SemanticMatch()


def select_reviewed_answer(store: Store, reference: str, today: date, lang: str) -> SemanticMatch:
    for option in _options(store, today, lang):
        if option.reference() == reference:
            return _resolve_option(store, option, today, lang)
    return SemanticMatch()
