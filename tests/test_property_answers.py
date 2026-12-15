from dataclasses import replace
from datetime import date

import pytest

from app.models import FacilitationPackage
from app.property_answers import reviewed_property_answer
from app.rag import Assistant
from app.store import Store
from app.tax_dialogue import tax_dialogue
from app.tax_answers import PROPERTY_QUESTION, question_key


def package_for(entry):
    return FacilitationPackage(
        id=entry.source_id, title_ar=entry.reference_ar, title_en=entry.reference_en,
        category="real_estate_tax", source="official", source_url=entry.url.split("#", 1)[0],
        source_reference_ar=entry.reference_ar, source_reference_en=entry.reference_en,
        effective_date="", expiry_date=None, summary_ar="", summary_en="",
        details_ar="\n".join(entry.excerpts), details_en="",
    )


@pytest.fixture
def catalogue():
    store = Store()
    yield store, Assistant(store)
    store._db.close()


@pytest.mark.parametrize(("query", "lang"), [
    ("Where is the declaration form for a residential flat?", "en"),
    ("أنا ساكن في شقتي الوحيدة في القاهرة، أعرف منين لو معفاة من العوايد السنوية؟", "ar"),
])
def test_property_answer_requires_the_reviewed_published_evidence(catalogue, query, lang):
    store, assistant = catalogue
    today = date(2026, 12, 14)
    entry = reviewed_property_answer(question_key(query), today, lang)
    package = package_for(entry)
    def reply():
        return assistant.answer(query, lang=lang, today=today)

    assert not reply()["citations"]
    store.upsert_package(package)
    accepted = reply()
    assert accepted["answered_by"] == "verified-source"
    assert accepted["answer"] == entry.text(lang)
    assert accepted["citations"][0]["source_url"] == entry.url

    store.upsert_package(replace(package, details_ar="Replacement publication without the reviewed passage"))
    assert not reply()["citations"]
    store.upsert_package(replace(package, source_url="https://example.com/unverified"))
    assert not reply()["citations"]
    store.delete_package(package.id)
    assert not reply()["citations"]


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_reviewed_filing_extension_has_an_end_date(lang):
    key = question_key("What is the extended deadline for filing the 2026 property tax return?")
    assert reviewed_property_answer(key, date(2026, 9, 28), lang) is None
    entry = reviewed_property_answer(key, date(2026, 12, 31), lang)
    assert entry.citation(lang)["expiry_date"] == "2026-12-31"
    assert reviewed_property_answer(key, date(2027, 1, 1), lang) is None


@pytest.mark.parametrize(("lang", "description", "amount", "notice"), [
    ("ar", "انا عندي عقار شقة 180 متر ومش قاعد فيها بس بأجرها.",
     "عايز اعرف المفروض ادفع لها كام في السنة", "إخطار التقدير"),
    ("en", "I own a 180 m² flat. I don't live in it, I rent it out.",
     "How much do I have to pay per year?", "assessment notice"),
])
def test_rented_flat_follow_up_asks_for_assessment(catalogue, lang, description, amount, notice):
    store, assistant = catalogue
    today = date(2026, 12, 14)
    entry = reviewed_property_answer("", today, lang, topic="assessment")
    store.upsert_package(package_for(entry))
    history = [{"role": "assistant", "content": PROPERTY_QUESTION[lang]}]
    for query, turns in ((description, history), (f"{description} {amount}", [])):
        reply = assistant.answer(query, lang=lang, history=turns, today=today)
        assert reply["answered_by"] == "verified-source"
        assert notice in reply["answer"]
        assert "180" not in reply["answer"]
        assert reply["citations"][0]["source_url"] == entry.url


def test_rental_income_and_ambiguous_flat_questions_stay_separate():
    key = question_key("I own an apartment that I rent out. What is my rental income tax per year?")
    assert tax_dialogue(key, [], following_property_question=True).answer is None
    key = question_key("I own a flat and rent it out.")
    assert tax_dialogue(key, []).answer is None
