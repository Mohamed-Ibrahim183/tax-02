from datetime import date
from urllib.parse import urldefrag

from app import migrate_property_answers as migration
from app.official import document_to_package
from app.property_answers import PROPERTY_REVIEW_CATALOG
from app.rag import Assistant
from app.reviewed_answers import AnswerContent, AnswerTransition
from app.store import Store


def test_property_migration_can_be_edited_and_withdrawn_without_legacy_fallback(monkeypatch):
    store = Store()
    topic = "residential_form"
    ar, en = PROPERTY_REVIEW_CATALOG[topic]
    monkeypatch.setattr(migration, "PROPERTY_REVIEW_CATALOG", {topic: (ar, en)})
    store.upsert_package(document_to_package({
        "id": ar.source_id, "category": "real_estate_tax", "url": urldefrag(ar.url).url,
        "title_ar": "إقرار الوحدات السكنية", "text": ar.excerpts[0],
    }))
    service = Assistant(store)
    today = date(2026, 12, 14)
    assert service.answer(en.questions[0], lang="en", today=today)["citations"] == [en.citation("en")]
    [answer_id] = migration.migrate_property_answers(store)
    assert service.answer(ar.questions[1], lang="ar", today=today)["citations"] == [ar.citation("ar")]
    assert service.answer(en.questions[0], lang="en", today=today)["citations"] == [en.citation("en")]
    row = store.reviewed_answer_detail(answer_id)
    assert row["history"][0]["action"] == "imported"
    assert row["content"]["effective_date"] is None

    def transition(row, action):
        return store.transition_reviewed_answer(
            answer_id, AnswerTransition(revision=row["revision"], action=action), "reviewer", "Reviewer",
        )

    row = transition(row, "withdraw")
    assert migration.migrate_property_answers(store) == []
    for query in (en.questions[0], "I need an annual property tax declaration for a residential unit"):
        assert not service.answer(query, lang="en", today=today)["citations"]
    row = transition(row, "reopen")
    edited_text = "Get the residential-unit declaration from the Real Estate Tax Authority [1]."
    content = AnswerContent.model_validate({**row["content"], "answer_en": edited_text})
    row = store.save_reviewed_answer(content, "editor", "Editor", answer_id=answer_id, revision=row["revision"])
    transition(transition(row, "submit"), "approve")
    reply = service.answer(en.questions[0], lang="en", today=today)
    assert reply["answer"] == edited_text
    assert reply["citations"] == [en.citation("en")]
    assert [event["action"] for event in store.reviewed_answer_detail(answer_id)["history"]] == [
        "approve", "submit", "edited", "reopen", "withdraw", "imported",
    ]
