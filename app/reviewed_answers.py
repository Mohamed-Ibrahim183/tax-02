"""Evidence bindings and dated approval checks for bilingual reviewed answers."""
from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, Field, StringConstraints, model_validator

from .models import FacilitationPackage, parse_date
from .tax_answers import AMBIGUOUS_PROPERTY, ReviewedAnswer, question_key

MANAGED_PROPERTY_PREFIX = "reviewed-property-"
MANAGED_ETA_PREFIX = "reviewed-eta-"
IMPORTED_ANSWER_PREFIXES = (MANAGED_PROPERTY_PREFIX, MANAGED_ETA_PREFIX)


class ReviewError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=400)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2400)]
Excerpt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=25, max_length=1600)]


def cites_reviewed_sources(answer: str, count: int) -> bool:
    return count > 0 and set(re.findall(r"\[([0-9]+)\]", answer)) == {str(number) for number in range(1, count + 1)}


class AnswerEvidence(BaseModel):
    source_id: Identifier
    passage_id: Identifier
    excerpt: Excerpt
    language: Literal["ar", "en"] | None = None
    citation_number: int | None = Field(default=None, ge=1, le=8)
    page: int | None = Field(default=None, ge=1)
    reference_ar: str | None = Field(default=None, max_length=400)
    reference_en: str | None = Field(default=None, max_length=400)
    citation_effective_date: date | None = None
    citation_expiry_date: date | None = None
    citation_own_dates: Literal[True] | None = None


class AnswerContent(BaseModel):
    questions_ar: list[Question] = Field(min_length=1, max_length=12)
    questions_en: list[Question] = Field(min_length=1, max_length=12)
    answer_ar: Answer
    answer_en: Answer
    effective_date: date | None
    expiry_date: date | None = None
    evidence: list[AnswerEvidence] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def validate_content(self):
        if not re.search(r"[\u0621-\u064a]", self.answer_ar) or not all(
                re.search(r"[\u0621-\u064a]", question) for question in self.questions_ar):
            raise ValueError("Provide the Arabic answer and Arabic questions.")
        if not re.search(r"[a-zA-Z]", self.answer_en) or not all(
                re.search(r"[a-zA-Z]", question) for question in self.questions_en):
            raise ValueError("Provide the English answer and English questions.")
        if self.effective_date and self.expiry_date and self.expiry_date < self.effective_date:
            raise ValueError("Expiry must be on or after the effective date.")
        keys = self.keys()
        if len(keys) != len(self.questions_ar) + len(self.questions_en) or keys & AMBIGUOUS_PROPERTY:
            raise ValueError("Use distinct, specific questions that identify the intended tax topic.")
        excerpts = {(item.source_id, item.passage_id, item.language, " ".join(item.excerpt.split())) for item in self.evidence}
        if len(excerpts) != len(self.evidence):
            raise ValueError("Each citation needs a distinct supporting excerpt.")
        for language, answer in (("ar", self.answer_ar), ("en", self.answer_en)):
            groups = {}
            for index, item in enumerate(self.evidence, 1):
                if item.language and item.language != language:
                    continue
                number = item.citation_number or index
                identity = (item.source_id, item.page, item.reference_ar, item.reference_en, item.citation_effective_date,
                            item.citation_expiry_date, item.citation_own_dates)
                if groups.setdefault(number, identity) != identity:
                    raise ValueError("Excerpts sharing a citation number must point to the same source and page.")
            if not groups or set(groups) != set(range(1, len(groups) + 1)):
                raise ValueError("Each language needs consecutive citations starting at [1].")
            if not cites_reviewed_sources(answer, len(groups)):
                raise ValueError("Reference every source in both answers using [1], [2], and so on.")
        return self

    def keys(self) -> set[str]:
        return {question_key(question) for question in self.questions_ar + self.questions_en}

    def publication_content(self) -> dict:
        content = self.model_dump(mode="json", exclude={"revision"})
        content["evidence"] = [item.model_dump(mode="json", exclude_none=True) for item in self.evidence]
        return content


class AnswerEdit(AnswerContent):
    revision: int = Field(ge=1)


class AnswerTransition(BaseModel):
    revision: int = Field(ge=1)
    action: Literal["submit", "return", "approve", "withdraw", "reopen"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


def evidence_matches(package: FacilitationPackage | None, text: str, excerpt: str, *, today: date | None = None) -> bool:
    if not package or package.source != "official":
        return False
    url = urlsplit(package.source_url)
    if url.scheme != "https" or not url.hostname:
        return False
    if today:
        start, end = parse_date(package.effective_date), parse_date(package.expiry_date)
        if (start and start > today) or (end and end < today):
            return False
    quote = " ".join(excerpt.split())
    return bool(quote and quote in " ".join(text.split()))


def evidence_for_language(content: dict, lang: str | None) -> Iterator[tuple[int, dict]]:
    for index, item in enumerate(content["evidence"], 1):
        if lang is None or item.get("language") in (None, lang):
            yield item.get("citation_number", index), item


def original_excerpt(text: str, expected: str) -> str | None:
    """Locate a legacy normalized quotation and retain the original indexed spelling."""
    tokens = [(token, match.start(), match.end()) for match in re.finditer(r"[\w\u064b-\u065f\u0670]+", text)
              for token in question_key(match[0]).split()]
    expected_words = question_key(expected).split()
    if not expected_words:
        return None
    words = [token for token, _, _ in tokens]
    for index in range(len(words) - len(expected_words) + 1):
        end = index + len(expected_words)
        if words[index:end] != expected_words:
            continue
        first, last = index, end - 1
        while len(text[tokens[first][1]:tokens[last][2]]) < 25 and (last + 1 < len(tokens) or first > 0):
            if last + 1 < len(tokens):
                last += 1
            else:
                first -= 1
        return text[tokens[first][1]:tokens[last][2]]
    return None


def build_reply(record: dict, packages: list[FacilitationPackage], lang: str) -> tuple[ReviewedAnswer, list[dict]]:
    content = record["content"]
    effective = date.fromisoformat(content["effective_date"]) if content["effective_date"] else None
    expiry = date.fromisoformat(content["expiry_date"]) if content["expiry_date"] else None
    citations, excerpts = {}, []
    for (number, evidence), package in zip(evidence_for_language(content, lang), packages, strict=True):
        excerpts.append(evidence["excerpt"])
        if number in citations:
            continue
        ar = evidence.get("reference_ar", package.title_ar)
        en = evidence.get("reference_en", package.title_en)
        title = ar if lang == "ar" else en
        url = package.source_url
        if page := evidence.get("page"):
            url = urlunsplit(urlsplit(url)._replace(fragment=f"page={page}"))
        citations[number] = {
            "id": package.id, "title": title, "reference": title, "reference_ar": ar,
            "reference_en": en, "source_url": url, "source": "official",
            "effective_date": evidence.get("citation_effective_date", None if evidence.get("citation_own_dates") else content["effective_date"]),
            "expiry_date": evidence.get("citation_expiry_date") if evidence.get("citation_own_dates") else content["expiry_date"],
            "is_expired": False,
        }
    ordered = [citations[number] for number in sorted(citations)]
    primary = ordered[0]
    entry = ReviewedAnswer(
        content.get("legacy_topic_id", record["id"]), primary["id"], primary["source_url"],
        primary["reference_ar"], primary["reference_en"],
        effective, content["answer_ar"], content["answer_en"], tuple(excerpts),
        tuple(content["questions_ar"] + content["questions_en"]), through=expiry,
        covers_eligibility=content.get("legacy_covers_eligibility", False),
    )
    return entry, ordered
