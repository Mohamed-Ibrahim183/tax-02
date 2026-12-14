from datetime import date

import pytest

from app.tax_dialogue import TaxDialogue, clarification, tax_dialogue
from app.tax_answers import question_key


def route(message, *turns):
    return tax_dialogue(question_key(message), [
        {"role": "assistant" if index % 2 else "user", "content": turn}
        for index, turn in enumerate(turns)
    ])


@pytest.mark.parametrize(("start", "fact", "lang", "expected", "prompt"), [
    ("I need to file a declaration for annual property tax", "It's a standalone commercial building", "en",
     "commercial_form", "unit"),
    ("محتاج نموذج إقرار العوايد", "دي شقة في عمارة سكنية", "ar", "residential_form", "unit"),
    ("How do I notify ETA about my rental income?", "It is a fixed-term rental", "en",
     "rental_notification", "rental_type"),
    ("أبلغ مصلحة الضرائب عن دخل الإيجار إزاي؟", "مأجرها مفروش", "ar", "rental_notification", "rental_type"),
])
def test_asks_for_the_missing_fact_and_uses_it(start, fact, lang, expected, prompt):
    assert route(start).clarification == prompt
    answer = route(fact, start, clarification(prompt, lang))
    assert answer.answer == expected


@pytest.mark.parametrize(("start", "choice", "lang"), [
    ("My company uses the simplified scheme", "I want the yearly income tax return", "en"),
    ("مشروعي في النظام الضريبي المبسط", "عايز الإقرار السنوي", "ar"),
])
def test_simplified_form_inherits_the_scheme(start, choice, lang):
    assert route(start).clarification == "simplified"
    assert route(choice, start, clarification("simplified", lang)).form_number == "20"


def test_spoken_egyptian_variants_keep_the_reviewed_tax_route():
    assert route("مشروعي في النظام الضريبي المبسطة وعايز الإقرار السنوي لضريبة الدخل").form_number == "20"
    assert route("أسجل نصيبين من الملكية إزاي على تطبيق التصرفات العقارية؟").answer == "ownership_share"


def test_topic_switch_and_unsupported_transfer_exception():
    first = "How do I notify ETA about my rental income?"
    assert route("Do I qualify for an exemption if the flat I sold went to my sister?",
                 first, clarification("rental_type", "en")) == TaxDialogue()
    assert route("I need the commercial declaration for a property tax filing on a standalone building",
                 first, clarification("rental_type", "en")).answer == "commercial_form"


def test_assessment_fact_is_used_and_historical_year_is_carried_forward():
    start = "How much annual property tax is payable on my flat?"
    assert route(start).answer == "assessment"
    assert route("My assessed annual rental value is 42500", start, "Do you have your notice?").answer == "assessment_notice"
    request = "I need a property tax declaration for 2027"
    assert route("When is the deadline?", request, clarification("unit", "en")).answer is None
