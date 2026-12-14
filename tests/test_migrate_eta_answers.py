from datetime import date
from urllib.parse import urldefrag

from app import migrate_eta_answers as migration
from app.official import document_to_package
from app.rag import Assistant
from app.reviewed_answers import AnswerTransition
from app.store import Store
from app.tax_answers import DISPUTE_FORM_QUESTION, ETA_REVIEWED_ANSWERS


def test_eta_migration_preserves_contextual_routing_dates_and_withdrawals(monkeypatch):
    store = Store()
    settlement, form = [
        next(entry for entry in ETA_REVIEWED_ANSWERS if entry.topic_id == topic)
        for topic in ("eta-decree-450-2026-tax-dispute-form", "eta-law6-2025-form-20")
    ]
    monkeypatch.setattr(migration, "ETA_REVIEWED_ANSWERS", (settlement, form))
    for item in (settlement, *settlement.supporting_sources, form):
        store.upsert_package(document_to_package({
            "id": item.source_id, "title_ar": item.reference_ar,
            "url": urldefrag(item.url).url, "text": "\n\n".join(item.excerpts),
        }))
    settlement_id, form_id = migration.migrate_eta_answers(store)
    assert migration.migrate_eta_answers(store) == []
    assistant = Assistant(store)
    today = date(2026, 12, 14)
    for lang, followup in (("ar", "ضريبية"), ("en", "tax")):
        history = [{"role": "assistant", "content": DISPUTE_FORM_QUESTION[lang]}]
        reply = assistant.answer(followup, history=history, lang=lang, today=today)
        assert reply["answer"] == settlement.text(lang)
        assert reply["citations"] == [source.citation(lang) for source in (settlement, *settlement.supporting_sources)]
        assert not assistant.answer(followup, history=history, lang=lang, today=date(2027, 1, 1))["citations"]

    question = "Which return should I use at the end of the year for my shop on the simplified tax scheme?"
    assert assistant.answer(question, lang="en", today=today)["citations"] == [form.citation("en")]
    store.transition_reviewed_answer(form_id, AnswerTransition(action="withdraw", revision=1), "editor", "Editor")
    store.transition_reviewed_answer(settlement_id, AnswerTransition(action="withdraw", revision=1), "editor", "Editor")
    assert migration.migrate_eta_answers(store) == []
    assert not assistant.answer(question, lang="en", today=today)["citations"]
    assert not assistant.answer(settlement.questions[0], lang="ar", today=today)["citations"]
    assert store.reviewed_answer_detail(form_id)["history"][-1]["action"] == "imported"
    assert store.reviewed_answer_detail(form_id)["content"]["effective_date"] is None
