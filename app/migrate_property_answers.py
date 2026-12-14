"""Import Yosr's previously reviewed real estate tax answers into the Data Editor."""
from __future__ import annotations

import json
import os
import re
from urllib.parse import urldefrag

from .property_answers import PROPERTY_REVIEW_CATALOG
from .reviewed_answers import MANAGED_PROPERTY_PREFIX, AnswerContent, AnswerEvidence, ReviewError
from .tax_answers import ReviewedAnswer, question_key


_ASSESSMENT_QUESTIONS = {
    "assessment": ("How is the annual tax on built property assessed?", "إزاي بيتحسب مبلغ الضريبة السنوية على العقارات المبنية؟"),
    "assessment_notice": ("My assessment notice shows an assessed annual rental value. What does it mean?",
                          "عندي إخطار فيه القيمة الإيجارية السنوية المقدرة للعقار، أعمل إيه؟"),
}


def original_excerpt(text: str, expected: str) -> str | None:
    """Locate a legacy normalized quotation and retain the original indexed spelling."""
    tokens = [(token, match.start(), match.end()) for match in re.finditer(r"[\w\u064b-\u065f\u0670]+", text)
              for token in question_key(match[0]).split()]
    expected_words = question_key(expected).split()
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


def build_legacy_evidence(store, entry: ReviewedAnswer, language: str | None = None) -> list[AnswerEvidence]:
    records = []
    for number, citation in enumerate((entry, *entry.supporting_sources), 1):
        package = store.get_package(citation.source_id)
        expected_url, fragment = urldefrag(citation.url)
        if not package or package.source != "official" or urldefrag(package.source_url).url != expected_url:
            raise ReviewError(f"Missing original official citation for {entry.topic_id}: {citation.source_id}.")
        page = re.fullmatch(r"page=([1-9]\d*)", fragment)
        if fragment and page is None:
            raise ReviewError(f"Unsupported citation fragment for {citation.source_id}.")
        _, passages = store.source_passages(citation.source_id)
        for excerpt in citation.excerpts:
            for passage in passages:
                quote = original_excerpt(passage["text"], excerpt)
                if quote:
                    records.append(AnswerEvidence(
                        source_id=citation.source_id, passage_id=passage["id"], excerpt=quote, language=language,
                        citation_number=number, page=int(page[1]) if page else None,
                        reference_ar=citation.reference_ar, reference_en=citation.reference_en,
                        citation_effective_date=citation.effective if number > 1 else None,
                        citation_expiry_date=citation.through if number > 1 else None,
                        citation_own_dates=True if number > 1 else None,
                    ))
                    break
            else:
                raise ReviewError(f"The existing reviewed excerpt is missing from {citation.source_id}: {excerpt}")
    return records


def prepare_legacy_answer(store, ar: ReviewedAnswer, en: ReviewedAnswer, questions: tuple[str, ...]) -> AnswerContent:
    if (ar.effective, ar.through) != (en.effective, en.through):
        raise ReviewError(f"The existing language versions have different dates for {ar.topic_id}.")
    unique = {question_key(question): question for question in questions}
    questions_ar = [question for question in unique.values() if re.search(r"[\u0621-\u064a]", question)]
    questions_en = [question for question in unique.values() if question not in questions_ar]
    evidence = build_legacy_evidence(store, ar, None if ar is en else "ar")
    if ar is not en:
        evidence.extend(build_legacy_evidence(store, en, "en"))
    return AnswerContent(
        questions_ar=questions_ar, questions_en=questions_en, answer_ar=ar.answer_ar, answer_en=en.answer_en,
        effective_date=ar.effective, expiry_date=ar.through, evidence=evidence,
    )


def migrate_property_answers(store) -> list[str]:
    items = []
    for topic, (ar, en) in PROPERTY_REVIEW_CATALOG.items():
        answer_id = MANAGED_PROPERTY_PREFIX + topic
        if store.reviewed_answer_is_managed(answer_id):
            continue
        content = prepare_legacy_answer(store, ar, en, ar.questions or _ASSESSMENT_QUESTIONS[topic])
        items.append((answer_id, ar, content))
    return store.import_reviewed_answers(items)


def run_migration(migrate) -> None:
    from pathlib import Path

    from dotenv import load_dotenv

    from .store import Store

    if os.environ.get("TAX_AI_DOTENV", "1") == "1":
        root = Path(__file__).resolve().parents[1]
        load_dotenv(root / ".env.local")
        load_dotenv(root / ".env")
    url = os.environ.get("TAX_AI_DATABASE_URL")
    if not url:
        raise SystemExit("Set TAX_AI_DATABASE_URL to the intended PostgreSQL store.")
    print(json.dumps({"imported": migrate(Store(database_url=url))}, ensure_ascii=False))


if __name__ == "__main__":
    run_migration(migrate_property_answers)
