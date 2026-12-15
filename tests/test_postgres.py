"""Opt-in pgvector migration and write-path checks in a temporary PostgreSQL schema."""

import os
import uuid
from dataclasses import replace

import pytest

from app.embeddings import HashingEmbedder
from app.migrate_sqlite import migrate
from app.models import ChatTurn
from app.official import document_to_package
from app.rag import Assistant, tokenize
from app.store import Store


@pytest.fixture
def postgres_url():
    url = os.environ.get("YOSR_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set YOSR_TEST_POSTGRES_URL to enable the pgvector integration test")
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    name = f"yosr_test_{uuid.uuid4().hex}"
    schema = sql.Identifier(name)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            search_path = f"-csearch_path={name},public"
            yield lambda: make_conninfo(url, options=search_path)
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def test_postgres_migrates_and_searches_the_same_sources(tmp_path, postgres_url):
    database_url = postgres_url()
    sqlite_path = tmp_path / "original.db"
    original = Store(sqlite_path)
    official = document_to_package({"id": "eta-law-no-6-of-2025", "title_ar": "النظام الضريبي المبسط",
        "text": "تطبق التسهيلات الضريبية على المشروعات الصغيرة في النظام المبسط.",
        "url": "https://example.test/eta-original.pdf"})
    original.upsert_package(official)
    embedder = HashingEmbedder(tokenizer=tokenize)
    old_search = Assistant(original, embedder=embedder)
    session = original.ensure_session(None, "en", "external")
    question = ChatTurn("test-question", session.id, "user", "Find the official tax source.", "en")
    answer = ChatTurn("test-answer", session.id, "assistant", "Which tax?", "en")
    state = {"anchor": question.id, "subject": "simplified"}
    display = {"follow_ups": ["Stamp duty", "Property tax"]}
    assert original.record_chat_exchange(question, answer, 0, state, display=display)
    assert migrate(sqlite_path, database_url)["facilitation_packages"] == 1
    assert migrate(sqlite_path, database_url)["chat_turns"] == 2

    migrated = Store(database_url=database_url)
    new_search = Assistant(migrated, embedder=embedder)
    try:
        query = "التسهيلات الضريبية للمشروعات الصغيرة"
        before, _ = old_search.retrieve(query)
        index = new_search._current_index()
        scores = migrated.pgvector_similarities(index.vector_ids, embedder.embed_one(query))
        assert len(scores) == len(index.vector_ids) > 0
        after, _ = new_search.retrieve(query)
        assert [hit.pkg.id for hit in before] == [hit.pkg.id for hit in after] == [official.id]
        assert after[0].dense == pytest.approx(before[0].dense, abs=1e-6)
        assert migrated.list_citations() == original.list_citations()
        assert migrated.get_turns(session.id) == original.get_turns(session.id)
        assert migrated.chat_history(session.id, None) == original.chat_history(session.id, None)
        history = migrated.chat_history(session.id, None, limit=1)
        assert history["messages"][0]["display"]["follow_ups"] == display["follow_ups"]
        assert migrated.chat_history(session.id, history["before"])["messages"][0]["text"] == question.content
        assert migrated.chat_context(session.id) == (1, state)
        followup = replace(question, id="new-question", content="Which source did you use?")
        next_answer = replace(answer, id="new-answer")
        assert not migrated.record_chat_exchange(followup, next_answer, 0, {})
        assert migrated.get_turns(session.id) == [question, answer]
        changed_state = {**state, "subject": "stamp"}
        feedback = {"voice": False, "channel": "qa", "intent": "tax_query", "topic": "test", "reference": None, "source_ids": []}
        assert migrated.record_chat_exchange(followup, next_answer, 1, changed_state, before=state, display={"_feedback": feedback})
        assert migrated.set_answer_feedback(session.id, next_answer.id, "not_helpful", "source_issue")
        assert migrated.answer_feedback_queue("open", 0)["items"][0]["turn_id"] == next_answer.id
        assert migrated.chat_context(session.id) == (2, changed_state)
        assert migrated.get_turns(session.id) == [question, answer, followup, next_answer]
        assert migrated.revert_chat_exchange(session.id, followup.id)
        assert not migrated.answer_feedback_queue("open", 0)["items"]
        assert migrated.chat_context(session.id) == (3, state)
        assert migrated.get_turns(session.id) == [question, answer]

        draft = replace(official, id="draft-source", source="custom", category="admin_upload",
                        source_url="https://example.test/draft.pdf")
        revision = migrated.version
        assert migrated.create_knowledge(draft, draft=True)
        assert migrated.transition_knowledge(draft.id, "review") == "review"
        preview = new_search.preview_draft(draft, None, query, "ar")
        assert preview["draft_rank"] is not None and migrated.get_package(draft.id) is None
        assert new_search.publish(draft.id)[0] == "published" and migrated.version == revision + 1
        assert any(chunk.package_id == draft.id for chunk in migrated.list_chunks())

        staff, _ = migrated.create_staff("Test support", "support", "test-supervisor")
        assert migrated.list_staff("support", active_only=True) == [staff]
        ticket, _, created = migrated.create_ticket(session_id=session.id, reason="test", lang="en", mode="external",
                channel="qa", question="Test question", summary="Test summary", request_key="test-ticket")
        assert created
        claimed = migrated.act_on_ticket(ticket.id, actor_id=staff["id"], actor=staff["name"], supervisor=False,
                action="claim", version=ticket.version, assignee=None, note="", category=None,
                allow_demo=False, allow_waiting=False)
        assert claimed and claimed.owner_id == staff["id"]
        assert migrated.ticket_activity(claimed)[-1]["action"] == "claim"
        with pytest.raises(ValueError, match="PostgreSQL contents differ"):
            migrate(sqlite_path, database_url)
        assert migrated.get_package(draft.id) is not None
        assert migrated.delete_chat(session.id, "external")
        assert migrated.public_session(session.id, "external") is None
        assert migrated.get_turns(session.id) == []
        assert migrated.chat_context(session.id) == (0, {})
        assert not migrated.record_chat_exchange(followup, next_answer, 2, state)
        assert migrated.get_ticket(ticket.id) is not None
    finally:
        migrated._db.close()
