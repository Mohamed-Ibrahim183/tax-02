"""Validate the versioned PostgreSQL catalogue in a disposable staging schema."""
import json
import os
import uuid
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app import main
from app.embeddings import Qwen3Embedder
from app.rag import Assistant
from app.reviewed_answers import AnswerTransition
from app.store import Store
from scripts.staging_catalogue import CATALOGUE, local_settings, staging_url, verify_snapshot
from test_reviewed_topic_coverage import check_transports


@pytest.fixture
def staged_store():
    path = os.environ.get("YOSR_STAGING_MANIFEST")
    if not path:
        pytest.skip("Set YOSR_STAGING_MANIFEST to a prepared staging catalogue.")
    manifest = verify_snapshot(Path(path))
    database_url = staging_url(manifest["database"])
    _, qwen_url = local_settings()
    name = f"validation_{uuid.uuid4().hex}"
    schema = sql.Identifier(name)
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        store = None
        try:
            store = Store(database_url=make_conninfo(database_url, options=f"-csearch_path={name},public"))
            with connection.transaction():
                connection.execute(sql.SQL("DELETE FROM {}.knowledge_revision").format(schema))
                for table, _, _ in CATALOGUE:
                    identifier = sql.Identifier(table)
                    connection.execute(sql.SQL("INSERT INTO {}.{} SELECT * FROM public.{}").format(
                        schema, identifier, identifier,
                    ))
            assistant = Assistant(store, embedder=Qwen3Embedder(qwen_url))
            yield store, assistant, manifest
        finally:
            if store:
                store._db.close()
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


TRANSFER_ID = "eta-law-no-151-of-2026"
CORRECTION_ID = "eta-gazette-correction-149-150-151-of-2026"
TRANSFER_QUESTIONS = {
    "en": "What is the property transfer tax rate?",
    "ar": "كام ضريبة التصرفات العقارية؟",
}
STAMP_QUESTIONS = {
    "en": "What is stamp duty?",
    "ar": "ما هي ضريبة الدمغة؟",
}


def test_homepage_preset_answers_on_staging(client, staged_store, monkeypatch):
    store, assistant, _ = staged_store
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "assistant", assistant)
    javascript = (Path(__file__).resolve().parents[1] / "static" / "app.js").read_text(encoding="utf-8")
    preset_lines = javascript.split("var PRESETS = {", 1)[1].splitlines()[1:3]
    sources = ("eta-law-no-6-of-2025", "eta-decree-450-2026-tax-dispute-form",
               "eta-instructions-no-17-of-2025", "eta-law-no-206-of-2020")
    for lang, line in zip(("ar", "en"), preset_lines, strict=True):
        questions = json.loads(line[line.index("["):line.rindex("]") + 1])
        for question, source in zip(questions, sources, strict=True):
            answer = check_transports(client, monkeypatch, question, lang)
            assert answer["intent"] == "tax_query", (question, answer["answer"])
            assert answer["evidence"] and answer["citations"][0]["id"] == source


def test_staging_catalogue_and_fail_closed_transports(client, staged_store, monkeypatch):
    store, assistant, manifest = staged_store
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "assistant", assistant)
    monkeypatch.setenv("TAX_AI_CONVERSATION_PILOT_PERCENT", "100")
    assert store.backend == "postgresql"
    assert store.version == manifest["source_catalogue_revision"]
    with store._lock:
        assert store._db.execute("SELECT count(*) AS n FROM chat_sessions").fetchone()["n"] == 0
        assert store._db.execute("SELECT count(*) AS n FROM staff_accounts").fetchone()["n"] == 0
        assert store._db.execute("SELECT count(*) AS n FROM escalation_tickets").fetchone()["n"] == 0
    today = date.today()
    approved = [row for row in store.reviewed_answer_list() if row["status"] == "approved"]
    due = [row for row in approved
           if (row["content"]["effective_date"] is None or row["content"]["effective_date"] <= today.isoformat())
           and (row["content"]["expiry_date"] is None or row["content"]["expiry_date"] >= today.isoformat())]
    rejected = [(row["id"], lang) for row in due for lang in ("ar", "en")
                if not store.published_reviewed_answer("", today, route_id=row["id"], lang=lang)]
    assert approved and due and not rejected, rejected

    health = client.get("/api/health").json()
    assert health["database"] == "postgresql" and health["embedding_provider"] == Qwen3Embedder.name
    for query in ("Law 151 of 2026 property transfers", "قانون 151 لسنة 2026 التصرفات العقارية"):
        response = client.get("/api/search", params={"q": query})
        assert response.status_code == 200
        assert TRANSFER_ID in [row["id"] for row in response.json()["hits"]]

    sessions = {}
    for lang, question in TRANSFER_QUESTIONS.items():
        editor_answer = check_transports(client, monkeypatch, question, lang)
        assert editor_answer["answered_by"] == "verified-source"
        assert [item["id"] for item in editor_answer["citations"]] == [TRANSFER_ID, CORRECTION_ID]
        sessions[lang] = editor_answer["session_id"]
        builtin = check_transports(client, monkeypatch, STAMP_QUESTIONS[lang], lang)
        assert builtin["answered_by"] == "verified-source" and builtin["citations"]
        historical = "البيع كان في ٢٠٢٤" if lang == "ar" else "Actually the sale was in 2024"
        blocked = check_transports(client, monkeypatch, historical, lang, session_id=sessions[lang])
        assert not blocked["citations"] and not blocked["evidence"]
        corrected = "البيع كان في ١٥ أغسطس ٢٠٢٦" if lang == "ar" else "Actually the sale was on 15 August 2026"
        fixed = check_transports(client, monkeypatch, corrected, lang, session_id=sessions[lang])
        assert fixed["citations"] == editor_answer["citations"]

    # Lose a supporting passage without changing either approved answer.
    with store._write():
        store._db.execute("DELETE FROM document_chunks WHERE package_id=?", (CORRECTION_ID,))
    for lang, question in TRANSFER_QUESTIONS.items():
        missing = check_transports(client, monkeypatch, question, lang)
        assert missing["intent"] == "unsupported_tax" and not missing["citations"] and not missing["evidence"]
    with store._write():
        store._db.execute("INSERT INTO document_chunks SELECT * FROM public.document_chunks WHERE package_id=?",
                          (CORRECTION_ID,))

    package = store.get_package(CORRECTION_ID)
    assert package
    with store._write():
        store._db.execute("DELETE FROM facilitation_packages WHERE id=?", (CORRECTION_ID,))
    for lang, question in TRANSFER_QUESTIONS.items():
        missing_source = check_transports(client, monkeypatch, question, lang)
        assert not missing_source["citations"] and not missing_source["evidence"]
    with store._write():
        store._db.execute("INSERT INTO facilitation_packages SELECT * FROM public.facilitation_packages WHERE id=?",
                          (CORRECTION_ID,))
        store._db.execute("UPDATE facilitation_packages SET expiry_date=? WHERE id=?",
                          ((today - timedelta(days=1)).isoformat(), CORRECTION_ID))
    for lang, question in TRANSFER_QUESTIONS.items():
        expired = check_transports(client, monkeypatch, question, lang)
        assert not expired["citations"] and not expired["evidence"]
    with store._write():
        store._db.execute("UPDATE facilitation_packages SET expiry_date=? WHERE id=?", (package.expiry_date, CORRECTION_ID))

    answer_id = "reviewed-property-transfer_rate"
    reviewed = store.reviewed_answer_detail(answer_id)
    assert reviewed["status"] == "approved"
    assert store.transition_reviewed_answer(
        answer_id, AnswerTransition(revision=reviewed["revision"], action="withdraw"),
        "staging-validator", "Staging validation",
    )["status"] == "withdrawn"
    for lang, question in TRANSFER_QUESTIONS.items():
        withdrawn = check_transports(client, monkeypatch, question, lang)
        assert not withdrawn["citations"] and not withdrawn["evidence"]
        source_request = "إيه المصدر؟" if lang == "ar" else "What is the source?"
        repeat = check_transports(client, monkeypatch, source_request, lang, session_id=sessions[lang])
        assert not repeat["citations"] and not repeat["evidence"]

    # Publish a new indexed URL in the throwaway schema. The old approved
    # quotation must not authorize a citation to a different document.
    package = store.get_package("eta-law-no-111-of-1980")
    assert package
    store.upsert_package(replace(package, source_url="https://eta.gov.eg/staging-replacement"))
    for lang, question in STAMP_QUESTIONS.items():
        replaced = check_transports(client, monkeypatch, question, lang)
        assert replaced["intent"] == "unsupported_tax" and not replaced["citations"] and not replaced["evidence"]
    verify_snapshot(Path(os.environ["YOSR_STAGING_MANIFEST"]))
