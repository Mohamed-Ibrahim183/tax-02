"""Yosr persistence with SQLite and PostgreSQL/pgvector backends."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import threading
import uuid
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Callable, TypeVar
from urllib.parse import urldefrag

from .language import group_passages
from .models import (ChatSession, ChatTurn, DocumentChunk, EscalationTicket, FacilitationPackage,
                     FaqAnalyticsEvent, LegalCitation, now_iso, parse_date)
from .reviewed_answers import (IMPORTED_ANSWER_PREFIXES, AnswerContent, AnswerTransition, ReviewError,
                               evidence_for_language, evidence_matches, original_excerpt)
from .tax_answers import ReviewedAnswer, review_applies
from .source_identity import SourceIdentity, text_identity, url_identity

_SCHEMA = """
CREATE TABLE IF NOT EXISTS facilitation_packages (
    id TEXT PRIMARY KEY, category TEXT, title_ar TEXT, title_en TEXT,
    source_reference_ar TEXT, source_reference_en TEXT, source_url TEXT,
    effective_date TEXT, expiry_date TEXT, summary_ar TEXT, summary_en TEXT,
    details_ar TEXT, details_en TEXT, keywords_ar TEXT, keywords_en TEXT,
    follow_ups_ar TEXT, follow_ups_en TEXT, source TEXT, position INTEGER, document_type TEXT NOT NULL DEFAULT '',
    source_pages INTEGER, source_coverage TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS legal_citations (
    id TEXT PRIMARY KEY, package_id TEXT, reference_ar TEXT, reference_en TEXT,
    source_url TEXT, effective_date TEXT, expiry_date TEXT
);
CREATE TABLE IF NOT EXISTS document_chunks (
    id TEXT PRIMARY KEY, package_id TEXT, lang TEXT, position INTEGER, text TEXT,
    embedding TEXT, embedding_model TEXT
);
CREATE TABLE IF NOT EXISTS chat_sessions (id TEXT PRIMARY KEY, created_at TEXT, lang TEXT, mode TEXT);
CREATE TABLE IF NOT EXISTS chat_context (
    session_id TEXT PRIMARY KEY REFERENCES chat_sessions(id), revision INTEGER NOT NULL, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_turns (
    id TEXT PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, lang TEXT,
    matched_ids TEXT, escalated INTEGER, created_at TEXT, seq INTEGER, display TEXT
);
CREATE TABLE IF NOT EXISTS answer_feedback (
    turn_id TEXT PRIMARY KEY REFERENCES chat_turns(id) ON DELETE CASCADE,
    vote TEXT NOT NULL CHECK (vote IN ('helpful', 'not_helpful')),
    reason TEXT, status TEXT NOT NULL CHECK (status IN ('open', 'fixed', 'dismissed')),
    revision INTEGER NOT NULL, updated_at TEXT NOT NULL, reviewed_by TEXT, reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS answer_feedback_queue ON answer_feedback(status, vote, updated_at);
CREATE TABLE IF NOT EXISTS escalation_tickets (
    id TEXT PRIMARY KEY, session_id TEXT, created_at TEXT, status TEXT, reason TEXT,
    lang TEXT, mode TEXT, question TEXT, summary TEXT, crm_reference TEXT, seq INTEGER
);
CREATE TABLE IF NOT EXISTS faq_analytics_events (
    id TEXT PRIMARY KEY, created_at TEXT, session_id TEXT, lang TEXT, mode TEXT,
    topic_id TEXT, question TEXT, escalated INTEGER, expired_hit INTEGER, channel TEXT DEFAULT 'qa'
);
CREATE TABLE IF NOT EXISTS nav_events (
    id TEXT PRIMARY KEY, created_at TEXT, session_id TEXT, role TEXT, event TEXT, target TEXT
);
CREATE TABLE IF NOT EXISTS admin_sources (
    package_id TEXT PRIMARY KEY, created_at TEXT, kind TEXT, title TEXT, source_url TEXT, filename TEXT,
    method TEXT, ocr_used INTEGER, chars INTEGER, chunks INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_workflow (
    package_id TEXT PRIMARY KEY, status TEXT NOT NULL, snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviewed_answers (
    id TEXT PRIMARY KEY, status TEXT NOT NULL, revision INTEGER NOT NULL, content TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviewed_answer_keys (
    question_key TEXT PRIMARY KEY, answer_id TEXT NOT NULL REFERENCES reviewed_answers(id)
);
CREATE TABLE IF NOT EXISTS reviewed_answer_history (
    answer_id TEXT NOT NULL REFERENCES reviewed_answers(id), revision INTEGER NOT NULL,
    action TEXT NOT NULL, actor_id TEXT NOT NULL, actor_name TEXT NOT NULL, at TEXT NOT NULL,
    note TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY (answer_id, revision)
);
CREATE TABLE IF NOT EXISTS knowledge_replacements (
    previous_id TEXT PRIMARY KEY NOT NULL, replacement_id TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL, published_at TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_source_keys (
    package_id TEXT NOT NULL, kind TEXT NOT NULL, fingerprint TEXT NOT NULL,
    PRIMARY KEY (package_id, kind, fingerprint)
);
CREATE INDEX IF NOT EXISTS knowledge_source_key_match ON knowledge_source_keys(kind, fingerprint);
CREATE TABLE IF NOT EXISTS ticket_activity (
    seq INTEGER PRIMARY KEY, ticket_id TEXT NOT NULL, changed_at TEXT NOT NULL,
    status TEXT NOT NULL, owner TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS staff_accounts (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, created_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_knowledge_gaps (
    ticket_id TEXT NOT NULL, category TEXT NOT NULL, PRIMARY KEY (ticket_id, category)
);
"""

_LIST_FIELDS = ("keywords_ar", "keywords_en", "follow_ups_ar", "follow_ups_en")
_Index = TypeVar("_Index")


class ReplacementConflict(ValueError):
    pass


class DuplicateSource(ValueError):
    def __init__(self, matches: list[dict]) -> None:
        super().__init__("This file or link matches a source already in the library")
        self.matches = matches


class TicketConflict(ValueError):
    pass


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _stored_vector(vector: list[float]) -> str:
    return json.dumps([round(x, 6) for x in vector])


def _uid(prefix: str) -> str:
    return prefix + "-" + uuid.uuid4().hex[:10]


def bullets(text: str) -> list[str]:
    """Split a details block into bullet lines."""
    out = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*[-•*]\s*", "", line).strip()
        if line:
            out.append(line)
    return out


class Store:
    def __init__(self, db_path: str | Path = ":memory:", *, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self.backend = "postgresql" if database_url else "sqlite"
        self._version = 0
        self._vector_bind = "?::vector" if database_url else "?"
        self.db_path = str(db_path)
        if database_url:
            from .postgres import PostgresConnection

            self._db = PostgresConnection(database_url)
            return
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(_SCHEMA)
            with self._write(immediate=True):
                turn_cols = {r[1] for r in self._db.execute("PRAGMA table_info(chat_turns)")}
                if "display" not in turn_cols:
                    self._db.execute("ALTER TABLE chat_turns ADD COLUMN display TEXT")
            package_cols = {r[1] for r in self._db.execute("PRAGMA table_info(facilitation_packages)")}
            if "document_type" not in package_cols:
                self._db.execute("ALTER TABLE facilitation_packages ADD COLUMN document_type TEXT NOT NULL DEFAULT ''")
            if "source_pages" not in package_cols:
                self._db.execute("ALTER TABLE facilitation_packages ADD COLUMN source_pages INTEGER")
            if "source_coverage" not in package_cols:
                self._db.execute("ALTER TABLE facilitation_packages ADD COLUMN source_coverage TEXT NOT NULL DEFAULT ''")
            cols = {r[1] for r in self._db.execute("PRAGMA table_info(document_chunks)").fetchall()}
            for col in ("embedding", "embedding_model"):  # migrate databases created by v1.0
                if col not in cols:
                    self._db.execute("ALTER TABLE document_chunks ADD COLUMN %s TEXT" % col)
            ev_cols = {r[1] for r in self._db.execute("PRAGMA table_info(faq_analytics_events)").fetchall()}
            if "channel" not in ev_cols:  # migrate databases created before the AI chat mode
                self._db.execute("ALTER TABLE faq_analytics_events ADD COLUMN channel TEXT DEFAULT 'qa'")
            ticket_cols = {r[1] for r in self._db.execute("PRAGMA table_info(escalation_tickets)")}
            if "owner" not in ticket_cols:
                self._db.execute("ALTER TABLE escalation_tickets ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
            for col, sql_type in {
                "owner_id": "TEXT", "channel": "TEXT NOT NULL DEFAULT 'unknown'", "request_hash": "TEXT",
                "receipt_hash": "TEXT", "first_action_at": "TEXT", "updated_at": "TEXT", "version": "INTEGER NOT NULL DEFAULT 0",
            }.items():
                if col not in ticket_cols:
                    self._db.execute(f"ALTER TABLE escalation_tickets ADD COLUMN {col} {sql_type}")
            activity_cols = {r[1] for r in self._db.execute("PRAGMA table_info(ticket_activity)")}
            for col in ("actor_id", "actor", "action", "note"):
                if col not in activity_cols:
                    self._db.execute(f"ALTER TABLE ticket_activity ADD COLUMN {col} TEXT")
            self._db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ticket_request ON escalation_tickets(request_hash)")
            self._db.execute("CREATE INDEX IF NOT EXISTS ticket_queue ON escalation_tickets(owner_id, status, created_at)")
            self._db.execute("""INSERT INTO ticket_activity (ticket_id, changed_at, status, owner, action)
                SELECT id, ?, status, owner, 'migrated' FROM escalation_tickets WHERE status IN ('open','handed_off')""", (now_iso(),))
            self._db.execute("UPDATE escalation_tickets SET status='new' WHERE status IN ('open','handed_off')")
            self._backfill_source_keys()
            self._db.commit()

    @property
    def version(self) -> int:
        with self._lock:
            if self.backend == "postgresql":
                return self._db.execute("SELECT revision FROM knowledge_revision WHERE singleton=1").fetchone()["revision"]
            return self._version

    def _bump_version(self) -> None:
        if self.backend == "postgresql":
            self._db.execute("UPDATE knowledge_revision SET revision=revision+1 WHERE singleton=1")
        else:
            self._version += 1

    @contextmanager
    def _write(self, *, immediate: bool = False):
        if self.backend == "postgresql":
            with self._db.write():
                yield
        else:
            with self._db:
                if immediate:
                    self._db.execute("BEGIN IMMEDIATE")
                yield

    # ---- knowledge -----------------------------------------------------
    def _write_source_keys(self, package_id: str, identities: list[SourceIdentity]) -> None:
        self._db.executemany("INSERT INTO knowledge_source_keys VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                             [(package_id, kind, fingerprint) for kind, fingerprint in identities])

    def _backfill_source_keys(self) -> None:
        rows = self._db.execute("""
            SELECT s.package_id, s.source_url, w.snapshot, p.details_en, p.details_ar
            FROM admin_sources s LEFT JOIN knowledge_workflow w ON w.package_id=s.package_id
            LEFT JOIN facilitation_packages p ON p.id=s.package_id
            WHERE NOT EXISTS (SELECT 1 FROM knowledge_source_keys k WHERE k.package_id=s.package_id)
        """).fetchall()
        for row in rows:
            snapshot = json.loads(row["snapshot"]) if row["snapshot"] else row
            body = snapshot["details_en"] or snapshot["details_ar"] or ""
            identities = [key for key in (url_identity(row["source_url"] or ""), text_identity(body)) if key]
            self._write_source_keys(row["package_id"], identities)
        for row in self._db.execute("""
            SELECT p.id, p.source_url FROM facilitation_packages p WHERE p.source='official'
            AND NOT EXISTS (SELECT 1 FROM knowledge_source_keys k WHERE k.package_id=p.id AND k.kind='url')
        """).fetchall():
            key = url_identity(row["source_url"] or "")
            if key:
                self._write_source_keys(row["id"], [key])

    def check_source_duplicates(self, identities: list[SourceIdentity], acknowledged: list[str]) -> None:
        with self._lock:
            matches = {}
            for kind, fingerprint in dict.fromkeys(identities):
                rows = self._db.execute("SELECT package_id FROM knowledge_source_keys WHERE kind=? AND fingerprint=? ORDER BY package_id",
                                        (kind, fingerprint)).fetchall()
                for row in rows:
                    matches.setdefault(row["package_id"], kind)
            if set(matches).issubset(acknowledged):
                return

            sources = []
            for package_id, kind in matches.items():
                row = self._db.execute("SELECT status, snapshot FROM knowledge_workflow WHERE package_id=?", (package_id,)).fetchone()
                pkg = FacilitationPackage.from_dict(json.loads(row["snapshot"])) if row else self.get_package(package_id)
                if pkg:
                    sources.append({"id": package_id, "title_ar": pkg.title_ar, "title_en": pkg.title_en,
                                    "status": row["status"] if row else "published", "kind": kind})
            if any(source["id"] not in acknowledged for source in sources):
                raise DuplicateSource(sources)

    def seed_from_json(self, path: str | Path) -> int:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = raw["entries"] if isinstance(raw, dict) else raw
        for e in entries:
            self.upsert_package(FacilitationPackage.from_dict({**e, "source": "builtin"}))
        return len(entries)

    @staticmethod
    def package_chunks(pkg: FacilitationPackage) -> list[DocumentChunk]:
        if pkg.uses_extracted_passages:
            return [DocumentChunk(_uid("chk"), pkg.id, lang, position, text)
                    for lang, passages in group_passages(bullets(pkg.extracted_text)).items()
                    for position, text in enumerate(passages)]
        chunks = []
        for lang in ("ar", "en"):
            keywords = pkg.keywords_ar if lang == "ar" else pkg.keywords_en
            header = " ".join(x for x in (pkg.title(lang), pkg.summary(lang), " ".join(keywords)) if x)
            passages = [(-1, header)] + list(enumerate(bullets(pkg.details(lang))))
            chunks.extend(DocumentChunk(_uid("chk"), pkg.id, lang, position, text)
                          for position, text in passages if text.strip())
        return chunks

    def upsert_package(self, pkg: FacilitationPackage, *, commit: bool = True,
                       chunks: list[DocumentChunk] | None = None) -> None:
        with self._lock, (self._write() if commit else nullcontext()):
            d = pkg.to_dict()
            for f in _LIST_FIELDS:
                d[f] = json.dumps(d[f], ensure_ascii=False)
            row = self._db.execute(
                "SELECT position, source, source_url FROM facilitation_packages WHERE id=?", (pkg.id,),
            ).fetchone()
            if row:
                d["position"] = row["position"]
            else:
                n = self._db.execute("SELECT COALESCE(MAX(position),-1)+1 AS position FROM facilitation_packages").fetchone()["position"]
                d["position"] = n
            cols = ",".join(d.keys())
            marks = ",".join("?" for _ in d)
            updates = ",".join(f"{col}=excluded.{col}" for col in d if col != "id")
            self._db.execute(f"INSERT INTO facilitation_packages ({cols}) VALUES ({marks}) ON CONFLICT(id) DO UPDATE SET {updates}",
                             list(d.values()))
            if pkg.source == "official":
                self._db.execute("DELETE FROM knowledge_source_keys WHERE package_id=? AND kind='url'", (pkg.id,))
                if key := url_identity(pkg.source_url):
                    self._write_source_keys(pkg.id, [key])
            self._db.execute("DELETE FROM legal_citations WHERE package_id=?", (pkg.id,))
            # keep already-computed vectors for unchanged passages (no re-embedding on every restart)
            previous_chunks = self._db.execute(
                "SELECT id, lang, position, text, embedding, embedding_model FROM document_chunks WHERE package_id=?",
                (pkg.id,),
            ).fetchall()
            prev = {(r["lang"], r["text"]): (r["embedding"], r["embedding_model"]) for r in previous_chunks
                    if r["embedding"] is not None}
            # Reviewed evidence points to passage IDs. Keep them when the same official
            # source is reindexed with an identical passage at the same position.
            stable_ids = {}
            if row and row["source"] == pkg.source == "official" and row["source_url"] == pkg.source_url:
                stable_ids = {(r["lang"], r["position"], r["text"]): r["id"] for r in previous_chunks}
            self._db.execute("DELETE FROM document_chunks WHERE package_id=?", (pkg.id,))
            cit = LegalCitation(_uid("cit"), pkg.id, pkg.source_reference_ar, pkg.source_reference_en,
                                pkg.source_url, pkg.effective_date, pkg.expiry_date)
            self._db.execute("INSERT INTO legal_citations VALUES (?,?,?,?,?,?,?)",
                             (cit.id, cit.package_id, cit.reference_ar, cit.reference_en,
                              cit.source_url, cit.effective_date, cit.expiry_date))
            for chunk in chunks if chunks is not None else self.package_chunks(pkg):
                vec, model = prev.get((chunk.lang, chunk.text), (None, None))
                if chunk.embedding is not None:
                    vec, model = _stored_vector(chunk.embedding), chunk.embedding_model
                chunk_id = stable_ids.get((chunk.lang, chunk.position, chunk.text), chunk.id)
                self._db.execute(f"INSERT INTO document_chunks VALUES (?,?,?,?,?,{self._vector_bind},?)",
                                 (chunk_id, chunk.package_id, chunk.lang, chunk.position, chunk.text, vec, model))
            if commit:
                self._bump_version()

    def delete_package(self, package_id: str, *, archive: bool = False) -> bool:
        with self._lock, (self._write() if not archive else nullcontext()):
            if not archive and self._db.execute("SELECT 1 FROM knowledge_replacements WHERE previous_id=? OR replacement_id=?",
                                                (package_id, package_id)).fetchone():
                raise ReplacementConflict("Sources in replacement history cannot be deleted")
            cur = self._db.execute("DELETE FROM facilitation_packages WHERE id=? AND source='custom'", (package_id,))
            if cur.rowcount:
                self._db.execute("DELETE FROM legal_citations WHERE package_id=?", (package_id,))
                self._db.execute("DELETE FROM document_chunks WHERE package_id=?", (package_id,))
                if not archive:
                    self._db.execute("DELETE FROM admin_sources WHERE package_id=?", (package_id,))
                    self._db.execute("DELETE FROM knowledge_workflow WHERE package_id=?", (package_id,))
                    self._db.execute("DELETE FROM knowledge_source_keys WHERE package_id=?", (package_id,))
                    self._bump_version()
            return bool(cur.rowcount)

    def publish_official_corpus(self, packages: list[tuple[FacilitationPackage, list[DocumentChunk]]]) -> None:
        with self._lock, self._write(immediate=True):
            for pkg, chunks in packages:
                previous = self.get_package(pkg.id)
                if pkg.source != "official" or (previous and
                        (previous.source != pkg.source or previous.source_url != pkg.source_url)):
                    raise ValueError(f"Source identity conflict for {pkg.id}")
                self.upsert_package(pkg, commit=False, chunks=chunks)
            if packages:
                self._bump_version()

    def create_knowledge(self, pkg: FacilitationPackage, *, draft: bool, source: dict | None = None,
                         replaces: str | None = None, identities: list[SourceIdentity] | None = None,
                         acknowledged: list[str] | None = None) -> bool:
        with self._lock:
            with self._write(immediate=bool(replaces or identities)):
                if identities:
                    self.check_source_duplicates(identities, acknowledged or [])
                if replaces:
                    previous = self.get_package(replaces)
                    if not draft or not previous or previous.source != "custom":
                        raise ReplacementConflict("Choose a published, editor-added source to replace")
                    if self._db.execute("SELECT 1 FROM knowledge_replacements WHERE previous_id=?", (replaces,)).fetchone():
                        raise ReplacementConflict("This source already has a replacement")
                existing = self._db.execute("SELECT 1 FROM knowledge_workflow WHERE package_id=?", (pkg.id,)).fetchone()
                if existing or self.get_package(pkg.id):
                    return False
                if draft:
                    self._db.execute("INSERT INTO knowledge_workflow VALUES (?, 'draft', ?)",
                                     (pkg.id, json.dumps(pkg.to_dict(), ensure_ascii=False)))
                else:
                    self.upsert_package(pkg, commit=False)
                if source:
                    self.add_admin_source(commit=False, **source)
                if identities:
                    self._write_source_keys(pkg.id, identities)
                if replaces:
                    self._db.execute("INSERT INTO knowledge_replacements (previous_id, replacement_id, created_at) VALUES (?, ?, ?)",
                                     (replaces, pkg.id, now_iso()))
                if not draft:
                    self._bump_version()
            return True

    def knowledge_entries(self) -> list[tuple[FacilitationPackage, str]]:
        with self._lock:
            rows = self._db.execute("SELECT status, snapshot FROM knowledge_workflow WHERE status <> 'published'").fetchall()
            return [(FacilitationPackage.from_dict(json.loads(row['snapshot'])), row['status']) for row in rows] + [
                (pkg, 'published') for pkg in self.list_packages()]

    def edit_knowledge_draft(self, package_id: str, fields: dict) -> tuple[str, FacilitationPackage | None]:
        with self._lock, self._write():
            row = self._db.execute("SELECT status, snapshot FROM knowledge_workflow WHERE package_id=?", (package_id,)).fetchone()
            if not row:
                return ("invalid" if self.get_package(package_id) else "missing"), None
            if row["status"] != "draft":
                return "invalid", None
            snapshot = json.loads(row["snapshot"])
            if snapshot["source"] != "custom":
                return "invalid", None
            imported = self._db.execute("SELECT 1 FROM admin_sources WHERE package_id=?", (package_id,)).fetchone()
            if imported and any(field.startswith(("summary_", "details_", "keywords_", "follow_ups_")) for field in fields):
                raise ValueError("Only source details can be edited for an import")

            updated = {**snapshot, **fields}
            if not (updated["title_ar"].strip() or updated["title_en"].strip()):
                raise ValueError("Provide a title in at least one language")
            if not any(updated[key].strip() for key in ("summary_ar", "summary_en", "details_ar", "details_en")):
                raise ValueError("Provide a summary or details")
            effective = parse_date(updated["effective_date"])
            expiry = parse_date(updated["expiry_date"])
            if effective and expiry and expiry < effective:
                raise ValueError("Expiry date must be on or after the effective date")

            cursor = self._db.execute("UPDATE knowledge_workflow SET snapshot=? WHERE package_id=? AND status='draft' AND snapshot=?",
                                      (json.dumps(updated, ensure_ascii=False), package_id, row["snapshot"]))
            if not cursor.rowcount:
                return "invalid", None
            self._db.execute("UPDATE admin_sources SET title=? WHERE package_id=?",
                             (updated["title_en"] or updated["title_ar"], package_id))
            return "draft", FacilitationPackage.from_dict(updated)

    def knowledge_replacements(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM knowledge_replacements ORDER BY created_at, previous_id").fetchall()
        return [dict(row) for row in rows]

    def knowledge_library(self) -> tuple[int, list[tuple[FacilitationPackage, str]], list[dict], list[dict]]:
        with self._lock, (self._db.snapshot() if self.backend == "postgresql" else nullcontext()):
            return self.version, self.knowledge_entries(), self.list_admin_sources(), self.knowledge_replacements()

    def source_passages(self, package_id: str) -> tuple[int, list[dict]]:
        with self._lock, (self._db.snapshot() if self.backend == "postgresql" else nullcontext()):
            version = self.version
            rows = self._db.execute(
                """SELECT id, lang, position, text FROM document_chunks
                   WHERE package_id=? AND position>=0 ORDER BY lang, position, id""", (package_id,)
            ).fetchall()
        return version, [dict(row) for row in rows]

    @staticmethod
    def _reviewed_record(row) -> dict:
        return {**dict(row), "content": json.loads(row["content"])}

    def reviewed_answer_list(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM reviewed_answers ORDER BY updated_at DESC, id").fetchall()
            return [self._reviewed_record(row) for row in rows]

    def reviewed_answer_detail(self, answer_id: str) -> dict:
        with self._lock, (self._db.snapshot() if self.backend == "postgresql" else nullcontext()):
            row = self._db.execute("SELECT * FROM reviewed_answers WHERE id=?", (answer_id,)).fetchone()
            if not row:
                raise ReviewError("Reviewed answer not found.", 404)
            history = self._db.execute(
                "SELECT revision, action, actor_id, actor_name, at, note, snapshot FROM reviewed_answer_history "
                "WHERE answer_id=? ORDER BY revision DESC", (answer_id,),
            ).fetchall()
            return {**self._reviewed_record(row),
                    "history": [{**dict(event), "snapshot": json.loads(event["snapshot"])} for event in history]}

    def _resolve_answer_evidence(
        self, source_id: str, excerpt: str, *, passage_id: str | None = None,
        approved_url: str | None = None, today: date | None = None,
        effective: date | None = None, expiry: date | None = None,
    ) -> tuple[FacilitationPackage, str] | None:
        if today is not None and not review_applies(effective, expiry, today):
            return None
        package = self.get_package(source_id)
        if not package or package.source != "official":
            return None
        if approved_url and package.source_url != approved_url:
            current, pinned = urldefrag(package.source_url), urldefrag(approved_url)
            # Built-ins can add a page pointer to a document-wide URL.
            if passage_id or current.url != pinned.url or current.fragment:
                return None
        query = "SELECT text FROM document_chunks WHERE package_id=? AND position>=0"
        args = (source_id, passage_id) if passage_id else (source_id,)
        rows = self._db.execute(query + (" AND id=?" if passage_id else " ORDER BY position, id"), args).fetchall()
        for row in rows:
            if evidence_matches(package, row["text"], excerpt, today=today):
                return package, excerpt
        if not passage_id:
            for row in rows:
                quote = original_excerpt(row["text"], excerpt)
                if quote and evidence_matches(package, row["text"], quote, today=today):
                    return package, quote
        return None

    def _check_answer_evidence(
        self, record: dict, *, today: date | None = None, lang: str | None = None,
    ) -> list[FacilitationPackage]:
        content = record["content"]
        for language in ((lang,) if lang else ("ar", "en")):
            if not any(evidence_for_language(content, language)):
                raise ReviewError("Both answer languages need approved evidence.")
        packages = []
        for index, evidence in evidence_for_language(content, lang):
            if today is not None and not evidence.get("approved_url"):
                raise ReviewError(f"Citation [{index}] needs an approved URL.")
            binding = self._resolve_answer_evidence(evidence["source_id"], evidence["excerpt"],
                                                   passage_id=evidence["passage_id"],
                                                   approved_url=evidence.get("approved_url"), today=today,
                                                   effective=parse_date(evidence.get("citation_effective_date")),
                                                   expiry=parse_date(evidence.get("citation_expiry_date")))
            if not binding:
                raise ReviewError(f"Citation [{index}] needs an exact excerpt from an active official passage at the approved URL.")
            package = binding[0]
            fragment = urldefrag(package.source_url).fragment
            if evidence.get("page") and fragment.startswith("page=") and fragment != f"page={evidence['page']}":
                raise ReviewError(f"Citation [{index}] refers to a different page from the approved source.")
            packages.append(package)
        return packages

    def verified_builtin_answer(self, entry: ReviewedAnswer, today: date, lang: str) -> tuple[ReviewedAnswer, list[dict]] | None:
        if not entry.applies(today):
            return None
        excerpts = []
        citations = []
        with self._lock, (self._db.snapshot() if self.backend == "postgresql" else nullcontext()):
            for source in (entry, *entry.supporting_sources):
                if not source.url or not source.excerpts:
                    return None
                for excerpt in source.excerpts:
                    binding = self._resolve_answer_evidence(source.source_id, excerpt,
                                                           approved_url=source.url, today=today,
                                                           effective=source.effective, expiry=source.through)
                    if not binding:
                        return None
                    excerpts.append(binding[1])
                citations.append(source.citation(lang))
        return replace(entry, excerpts=tuple(excerpts), supporting_sources=()), citations

    def _answer_event(self, record: dict, action: str, actor_id: str, actor_name: str, note: str = "") -> None:
        self._db.execute("INSERT INTO reviewed_answer_history VALUES (?,?,?,?,?,?,?,?)", (
            record["id"], record["revision"], action, actor_id, actor_name, record["updated_at"], note,
            json.dumps(record, ensure_ascii=False),
        ))

    def save_reviewed_answer(self, content: AnswerContent, actor_id: str, actor_name: str, *,
                             answer_id: str | None = None, revision: int | None = None) -> dict:
        with self._lock, self._write(immediate=True):
            data = content.publication_content()
            if not content.effective_date and not (answer_id and answer_id.startswith(IMPORTED_ANSWER_PREFIXES)):
                raise ReviewError("Enter an effective date.")
            if answer_id:
                row = self._db.execute("SELECT status, revision, content FROM reviewed_answers WHERE id=?", (answer_id,)).fetchone()
                if not row:
                    raise ReviewError("Reviewed answer not found.", 404)
                if row["status"] != "draft" or row["revision"] != revision:
                    raise ReviewError("The draft changed or is no longer editable. Reload and retry.", 409)
                previous = json.loads(row["content"])
                for key in ("legacy_topic_id", "legacy_covers_eligibility"):
                    if key in previous:
                        data[key] = previous[key]
            record = {"id": answer_id or _uid("answer"), "status": "draft", "revision": (revision or 0) + 1,
                      "content": data, "updated_at": now_iso()}
            data = json.dumps(record["content"], ensure_ascii=False)
            if answer_id:
                self._db.execute("UPDATE reviewed_answers SET revision=?, content=?, updated_at=? WHERE id=?",
                                 (record["revision"], data, record["updated_at"], answer_id))
            else:
                self._db.execute("INSERT INTO reviewed_answers VALUES (?,?,?,?,?)",
                                 (record["id"], "draft", 1, data, record["updated_at"]))
            self._answer_event(record, "edited" if answer_id else "created", actor_id, actor_name)
            return record

    def transition_reviewed_answer(self, answer_id: str, change: AnswerTransition, actor_id: str, actor_name: str) -> dict:
        transitions = {"submit": ("draft", "review"), "return": ("review", "draft"),
                       "approve": ("review", "approved"), "withdraw": ("approved", "withdrawn"),
                       "reopen": ("withdrawn", "draft")}
        previous, target = transitions[change.action]
        with self._lock, self._write(immediate=True):
            row = self._db.execute("SELECT * FROM reviewed_answers WHERE id=?", (answer_id,)).fetchone()
            if not row:
                raise ReviewError("Reviewed answer not found.", 404)
            if row["status"] != previous or row["revision"] != change.revision:
                raise ReviewError("This answer changed. Reload before taking another action.", 409)
            record = self._reviewed_record(row)
            if change.action in {"submit", "approve"}:
                packages = self._check_answer_evidence(record)
                for evidence, package in zip(record["content"]["evidence"], packages):
                    evidence["approved_url"] = package.source_url
            if change.action in {"return", "reopen"}:
                for evidence in record["content"]["evidence"]:
                    evidence.pop("approved_url", None)
            if change.action == "approve":
                content = AnswerContent.model_validate(record["content"])
                self._register_answer_keys(answer_id, content)
            if change.action == "withdraw":
                self._db.execute("DELETE FROM reviewed_answer_keys WHERE answer_id=?", (answer_id,))
            record.update(status=target, revision=change.revision + 1, updated_at=now_iso())
            self._db.execute("UPDATE reviewed_answers SET status=?, revision=?, content=?, updated_at=? WHERE id=?",
                             (target, record["revision"], json.dumps(record["content"], ensure_ascii=False),
                              record["updated_at"], answer_id))
            self._answer_event(record, change.action, actor_id, actor_name, change.note)
            return record

    def _register_answer_keys(self, answer_id: str, content: AnswerContent) -> None:
        for key in sorted(content.keys()):
            if not self._db.execute(
                "INSERT INTO reviewed_answer_keys VALUES (?,?) ON CONFLICT DO NOTHING", (key, answer_id),
            ).rowcount:
                raise ReviewError("Another approved answer already covers one of these questions.", 409)

    def import_reviewed_answers(self, items: list[tuple[str, ReviewedAnswer, AnswerContent]]) -> list[str]:
        """Move an already reviewed batch atomically without overwriting later editor decisions."""
        inserted = []
        with self._lock, self._write(immediate=True):
            for answer_id, legacy, content in items:
                if not answer_id.startswith(IMPORTED_ANSWER_PREFIXES):
                    raise ReviewError("Imported reviewed answers need a stable migration ID.")
                if self._db.execute("SELECT 1 FROM reviewed_answers WHERE id=?", (answer_id,)).fetchone():
                    continue
                record = {"id": answer_id, "status": "approved", "revision": 1,
                          "content": {**content.publication_content(), "legacy_topic_id": legacy.topic_id,
                                      "legacy_covers_eligibility": legacy.covers_eligibility}, "updated_at": now_iso()}
                for evidence, package in zip(record["content"]["evidence"], self._check_answer_evidence(record)):
                    evidence["approved_url"] = package.source_url
                self._db.execute("INSERT INTO reviewed_answers VALUES (?,?,?,?,?)",
                                 (answer_id, "approved", 1, json.dumps(record["content"], ensure_ascii=False), record["updated_at"]))
                self._register_answer_keys(answer_id, content)
                self._answer_event(record, "imported", "legacy-review-import", "Yosr migration",
                                   "Imported from the existing reviewed-answer registry with the original sources and dates.")
                inserted.append(answer_id)
        return inserted

    def _active_review(self, row, today: date, lang: str | None) -> tuple[dict, list[FacilitationPackage]] | None:
        if not row or row["status"] != "approved":
            return None
        record = self._reviewed_record(row)
        start, end = record["content"]["effective_date"], record["content"]["expiry_date"]
        if not review_applies(parse_date(start), parse_date(end), today):
            return None
        try:
            return record, self._check_answer_evidence(record, today=today, lang=lang)
        except ReviewError:
            return None

    def published_reviewed_answer(self, question: str, today: date, *,
                                  route_id: str | None = None, lang: str | None = None) -> tuple[dict, list[FacilitationPackage]] | None:
        return self.select_reviewed_record(question, today, route_id=route_id, lang=lang)[1]

    def select_reviewed_record(self, question: str, today: date, *,
                               route_id: str | None = None, lang: str | None = None,
                               ) -> tuple[bool, tuple[dict, list[FacilitationPackage]] | None]:
        """Retain catalogue ownership when a selected editor revision fails validation."""
        with self._lock, (self._db.snapshot() if self.backend == "postgresql" else nullcontext()):
            row = self._db.execute(
                "SELECT a.* FROM reviewed_answer_keys k JOIN reviewed_answers a ON a.id=k.answer_id "
                "WHERE k.question_key=? AND a.status='approved'", (question,),
            ).fetchone()
            if not row and route_id:
                row = self._db.execute("SELECT * FROM reviewed_answers WHERE id=?", (route_id,)).fetchone()
            return row is not None, self._active_review(row, today, lang)

    def reviewed_answer_is_managed(self, answer_id: str) -> bool:
        with self._lock:
            return bool(self._db.execute("SELECT 1 FROM reviewed_answers WHERE id=?",
                                         (answer_id,)).fetchone())

    def unlink_replacement(self, replacement_id: str) -> bool:
        with self._lock, self._write():
            return bool(self._db.execute("DELETE FROM knowledge_replacements WHERE replacement_id=? AND published_at IS NULL",
                                         (replacement_id,)).rowcount)

    def _set_workflow_status(self, pkg: FacilitationPackage, target: str) -> None:
        self._db.execute("""INSERT INTO knowledge_workflow VALUES (?, ?, ?) ON CONFLICT(package_id)
                            DO UPDATE SET status=excluded.status, snapshot=excluded.snapshot""",
                         (pkg.id, target, json.dumps(pkg.to_dict(), ensure_ascii=False)))
        self._db.execute("UPDATE admin_sources SET status=? WHERE package_id=?", (target, pkg.id))

    def transition_knowledge(self, package_id: str, target: str) -> str:
        transitions = {"draft": {"review"}, "review": {"draft"}, "published": {"superseded"}}
        with self._lock:
            with self._write(immediate=True):
                row = self._db.execute("SELECT status, snapshot FROM knowledge_workflow WHERE package_id=?", (package_id,)).fetchone()
                pkg = FacilitationPackage.from_dict(json.loads(row['snapshot'])) if row else self.get_package(package_id)
                if not pkg:
                    return "missing"
                current = row['status'] if row else 'published'
                if pkg.source != 'custom' or target not in transitions.get(current, set()):
                    return "invalid"
                if target == 'superseded':
                    if self._db.execute("SELECT 1 FROM knowledge_replacements WHERE previous_id=? AND published_at IS NULL",
                                        (package_id,)).fetchone():
                        raise ReplacementConflict("Publish or unlink the replacement before superseding this source")
                    self.delete_package(package_id, archive=True)
                self._set_workflow_status(pkg, target)
                if target == 'superseded':
                    self._bump_version()
            return target

    def draft_source(self, package_id: str) -> tuple[str, FacilitationPackage | None, str | None]:
        with self._lock:
            row = self._db.execute("SELECT status, snapshot FROM knowledge_workflow WHERE package_id=?", (package_id,)).fetchone()
            if not row:
                return ("invalid" if self.get_package(package_id) else "missing"), None, None
            if row["status"] not in {"draft", "review"}:
                return row["status"], None, None
            pkg = FacilitationPackage.from_dict(json.loads(row["snapshot"]))
            if pkg.source != "custom":
                return "invalid", None, None
            link = self._db.execute("SELECT previous_id FROM knowledge_replacements WHERE replacement_id=? AND published_at IS NULL",
                                    (package_id,)).fetchone()
            return row["status"], pkg, link["previous_id"] if link else None

    def publish_knowledge(self, pkg: FacilitationPackage, chunks: list[DocumentChunk], replaces: str | None,
                          verify_index: Callable[[int, list[FacilitationPackage], list[DocumentChunk]], _Index]) -> _Index:
        with self._lock:
            with self._write(immediate=True):
                if self.draft_source(pkg.id) != ("review", pkg, replaces):
                    raise ReplacementConflict("The source or replacement link changed during verification. Reload and retry.")
                if replaces:
                    previous = self.get_package(replaces)
                    if not previous or previous.source != "custom":
                        raise ReplacementConflict("The source to replace is no longer published")
                    self.delete_package(replaces, archive=True)
                    self._set_workflow_status(previous, "superseded")
                self.upsert_package(pkg, commit=False, chunks=chunks)
                self._set_workflow_status(pkg, "published")
                if replaces:
                    self._db.execute("UPDATE knowledge_replacements SET published_at=? WHERE replacement_id=?",
                                     (now_iso(), pkg.id))
                index = verify_index(self.version + 1, self.list_packages(), self.list_chunks())
                self._bump_version()
            return index

    def _row_to_pkg(self, row: sqlite3.Row) -> FacilitationPackage:
        d = dict(row)
        d.pop("position", None)
        for f in _LIST_FIELDS:
            d[f] = json.loads(d[f] or "[]")
        return FacilitationPackage.from_dict(d)

    def list_packages(self) -> list[FacilitationPackage]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM facilitation_packages ORDER BY position").fetchall()
        return [self._row_to_pkg(r) for r in rows]

    def get_package(self, package_id: str) -> FacilitationPackage | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM facilitation_packages WHERE id=?", (package_id,)).fetchone()
        return self._row_to_pkg(row) if row else None

    def list_chunks(self) -> list[DocumentChunk]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM document_chunks ORDER BY package_id, lang, position").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["embedding"] = json.loads(d["embedding"]) if d.get("embedding") else None
            out.append(DocumentChunk(**d))
        return out

    def search_snapshot(self) -> tuple[int, list[FacilitationPackage], list[DocumentChunk]]:
        with self._lock, (self._db.snapshot() if self.backend == "postgresql" else nullcontext()):
            return self.version, self.list_packages(), self.list_chunks()

    def pgvector_similarities(self, chunk_ids: list[str], query_vector: list[float]) -> dict[str, float]:
        with self._lock:
            rows = self._db.execute("""SELECT id, 1 - (embedding <=> ?::vector) AS similarity
                                        FROM document_chunks WHERE id = ANY(?::text[]) AND embedding IS NOT NULL""",
                                    (json.dumps(query_vector), chunk_ids)).fetchall()
        return {row["id"]: row["similarity"] for row in rows}

    def set_chunk_embeddings(self, items: list[tuple[str, list[float]]], model: str) -> None:
        """Persist dense vectors for chunks (does not bump the knowledge version)."""
        with self._lock, self._write():
            self._db.executemany(f"UPDATE document_chunks SET embedding={self._vector_bind}, embedding_model=? WHERE id=?",
                                 [(_stored_vector(vec), model, cid) for cid, vec in items])

    def embedding_stats(self) -> dict:
        with self._lock:
            total = self._db.execute("SELECT COUNT(*) AS n FROM document_chunks").fetchone()["n"]
            done = self._db.execute("SELECT COUNT(*) AS n FROM document_chunks WHERE embedding IS NOT NULL").fetchone()["n"]
            models = [r["embedding_model"] for r in self._db.execute(
                "SELECT DISTINCT embedding_model FROM document_chunks WHERE embedding_model IS NOT NULL").fetchall()]
        return {"chunks": total, "embedded_chunks": done, "models": models}

    def list_citations(self) -> list[LegalCitation]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM legal_citations").fetchall()
        return [LegalCitation(**dict(r)) for r in rows]

    # ---- sessions & turns ----------------------------------------------
    def ensure_session(self, session_id: str | None, lang: str, mode: str) -> ChatSession:
        with self._lock, self._write():
            if session_id:
                row = self._db.execute("SELECT * FROM chat_sessions WHERE id=?", (session_id,)).fetchone()
                if row:
                    return ChatSession(**dict(row))
            s = ChatSession(session_id or ("ses-" + uuid.uuid4().hex), now_iso(), lang, mode)
            self._db.execute("INSERT INTO chat_sessions VALUES (?,?,?,?)", (s.id, s.created_at, s.lang, s.mode))
            return s

    def public_session(self, session_id: str | None, mode: str) -> ChatSession | None:
        """An anonymous conversation ID is a server-issued bearer capability."""
        if not isinstance(session_id, str) or not re.fullmatch(r"ses-[0-9a-f]{32}", session_id):
            return None
        with self._lock:
            row = self._db.execute("SELECT * FROM chat_sessions WHERE id=? AND mode=?", (session_id, mode)).fetchone()
        return ChatSession(**dict(row)) if row else None

    def chat_context(self, session_id: str) -> tuple[int, dict]:
        with self._lock:
            row = self._db.execute("SELECT revision, state FROM chat_context WHERE session_id=?", (session_id,)).fetchone()
        return (row["revision"], json.loads(row["state"])) if row else (0, {})

    def delete_chat(self, session_id: str, mode: str) -> bool:
        with self._lock, self._write(immediate=True):
            if not self.public_session(session_id, mode):
                return False
            self._db.execute("DELETE FROM answer_feedback WHERE turn_id IN (SELECT id FROM chat_turns WHERE session_id=?)",
                             (session_id,))
            self._db.execute("DELETE FROM chat_turns WHERE session_id=?", (session_id,))
            self._db.execute("DELETE FROM chat_context WHERE session_id=?", (session_id,))
            self._db.execute("DELETE FROM faq_analytics_events WHERE session_id=?", (session_id,))
            self._db.execute("DELETE FROM nav_events WHERE session_id=?", (session_id,))
            self._db.execute("DELETE FROM chat_sessions WHERE id=?", (session_id,))
            return True

    def record_chat_exchange(self, user: ChatTurn, assistant: ChatTurn, revision: int, state: dict,
                             *, display: dict | None = None, before: dict | None = None) -> bool:
        """Persist both turns and their state together, without overwriting a concurrent turn."""
        with self._lock, self._write(immediate=True):
            if not self._advance_chat_context(user.session_id, revision, state):
                return False
            self._insert_turn(user, {"context_before": before} if before is not None else None)
            self._insert_turn(assistant, display)
            return True

    def revert_chat_exchange(self, session_id: str, turn_id: str) -> bool:
        """Remove a user turn and all later turns, restoring the context before it."""
        with self._lock, self._write(immediate=True):
            revision, current = self.chat_context(session_id)
            target = self._db.execute(
                "SELECT seq, display FROM chat_turns WHERE session_id=? AND id=? AND role='user'",
                (session_id, turn_id),
            ).fetchone()
            if not target:
                return False
            before = json.loads(target["display"] or "{}").get("context_before")
            if before is None:
                before = {"reset_after_revert": True}
                if "typed_conversation" in current:
                    before["typed_conversation"] = None
            # A revert must advance the revision even when it removes the first turn.
            if not self._advance_chat_context(session_id, revision, before):
                return False
            if self.backend == "sqlite":
                self._db.execute("DELETE FROM answer_feedback WHERE turn_id IN (SELECT id FROM chat_turns WHERE session_id=? AND seq>=?)",
                                 (session_id, target["seq"]))
            self._db.execute("DELETE FROM chat_turns WHERE session_id=? AND seq>=?", (session_id, target["seq"]))
            return True

    def _advance_chat_context(self, session_id: str, revision: int, state: dict) -> bool:
        return bool(self._db.execute(
            "INSERT INTO chat_context (session_id, revision, state) "
            "SELECT id, ?, ? FROM chat_sessions WHERE id=? "
            "ON CONFLICT (session_id) DO UPDATE SET revision=excluded.revision, state=excluded.state "
            "WHERE chat_context.revision=?",
            (revision + 1, json.dumps(state, ensure_ascii=False), session_id, revision),
        ).rowcount)

    def add_turn(self, turn: ChatTurn) -> None:
        with self._lock, self._write():
            self._insert_turn(turn)

    def _insert_turn(self, turn: ChatTurn, display: dict | None = None) -> None:
        seq = self._db.execute("SELECT COALESCE(MAX(seq),0)+1 AS seq FROM chat_turns").fetchone()["seq"]
        self._db.execute("INSERT INTO chat_turns (id, session_id, role, content, lang, matched_ids, escalated, created_at, seq, display) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (turn.id, turn.session_id, turn.role, turn.content, turn.lang,
                          json.dumps(turn.matched_ids), int(turn.escalated), turn.created_at, seq,
                          json.dumps(display, ensure_ascii=False) if display else None))

    def chat_turn(self, session_id: str, turn_id: str) -> ChatTurn | None:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM chat_turns WHERE session_id=? AND id=?", (session_id, turn_id),
            ).fetchone()
        return self._chat_turn_from_row(row) if row else None

    @staticmethod
    def _chat_turn_from_row(row) -> ChatTurn:
        data = dict(row)
        data.pop("seq")
        data.pop("display", None)
        data["matched_ids"] = json.loads(data["matched_ids"] or "[]")
        data["escalated"] = bool(data["escalated"])
        return ChatTurn(**data)

    def get_turns(self, session_id: str, limit: int = 20) -> list[ChatTurn]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM (SELECT * FROM chat_turns WHERE session_id=? ORDER BY seq DESC LIMIT ?) AS recent ORDER BY seq",
                (session_id, limit)).fetchall()
        return [self._chat_turn_from_row(row) for row in rows]

    def replay_turns(self, session_id: str, through: str, limit: int) -> list[tuple[ChatTurn, dict]]:
        """Read a stable upper bound even if another turn has committed since the caller answered."""
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM chat_turns WHERE session_id=? "
                "AND seq<=(SELECT seq FROM chat_turns WHERE session_id=? AND id=?) "
                "ORDER BY seq DESC LIMIT ?",
                (session_id, session_id, through, limit),
            ).fetchall()
        return [(self._chat_turn_from_row(row), json.loads(row["display"] or "{}")) for row in reversed(rows)]

    def chat_history(self, session_id: str, before: int | None, limit: int = 50) -> dict:
        query = ("SELECT t.id, t.seq, t.role, t.content, t.lang, t.escalated, t.display, f.vote, f.reason "
                 "FROM chat_turns t LEFT JOIN answer_feedback f ON t.id=f.turn_id WHERE t.session_id=?")
        params: list[str | int] = [session_id]
        if before is not None:
            query += " AND seq<?"
            params.append(before)
        with self._lock:
            rows = self._db.execute(query + " ORDER BY seq DESC LIMIT ?", (*params, limit + 1)).fetchall()
        messages = []
        for row in reversed(rows[:limit]):
            message = {"id": row["id"], "role": row["role"], "text": row["content"], "lang": row["lang"]}
            if row["role"] == "assistant":
                display = json.loads(row["display"] or "{}")
                feedback = display.pop("_feedback", None)
                message["display"] = {"escalate": bool(row["escalated"]), **display}
                if feedback:
                    message["feedback"] = {"voice": feedback["voice"], "vote": row["vote"], "reason": row["reason"]}
            messages.append(message)
        return {"messages": messages, "before": rows[limit - 1]["seq"] if len(rows) > limit else None}

    def set_answer_feedback(self, session_id: str, turn_id: str, vote: str | None, reason: str | None) -> bool:
        with self._lock, self._write(immediate=True):
            lock = " FOR UPDATE" if self.backend == "postgresql" else ""
            answer = self._db.execute("SELECT display FROM chat_turns WHERE id=? AND session_id=? AND role='assistant'" + lock,
                                      (turn_id, session_id)).fetchone()
            target = json.loads(answer["display"] or "{}").get("_feedback") if answer else None
            if not target or (reason == "misheard" and not target["voice"]):
                return False
            if vote is None:
                self._db.execute("DELETE FROM answer_feedback WHERE turn_id=?", (turn_id,))
            else:
                self._db.execute(
                    "INSERT INTO answer_feedback VALUES (?,?,?,'open',1,?,NULL,NULL) ON CONFLICT (turn_id) DO UPDATE SET "
                    "vote=excluded.vote, reason=excluded.reason, status='open', revision=answer_feedback.revision+1, "
                    "updated_at=excluded.updated_at, reviewed_by=NULL, reviewed_at=NULL "
                    "WHERE answer_feedback.vote<>excluded.vote OR COALESCE(answer_feedback.reason,'')<>COALESCE(excluded.reason,'')",
                    (turn_id, vote, reason, now_iso()),
                )
            return True

    def answer_feedback_queue(self, status: str, offset: int) -> dict:
        with self._lock:
            totals = self._db.execute("SELECT vote, status, COUNT(*) AS count FROM answer_feedback GROUP BY vote, status").fetchall()
            rows = self._db.execute(
                "SELECT f.turn_id, f.reason, f.revision, f.updated_at, t.lang, t.display "
                "FROM answer_feedback f JOIN chat_turns t ON t.id=f.turn_id "
                "WHERE f.vote='not_helpful' AND f.status=? ORDER BY f.updated_at DESC, f.turn_id LIMIT 26 OFFSET ?",
                (status, offset),
            ).fetchall()
        items = []
        for row in rows[:25]:
            item = dict(row)
            metadata = json.loads(item.pop("display"))["_feedback"]
            items.append({**item, **metadata})
        return {"items": items, "more": len(rows) > 25, "totals": [dict(row) for row in totals]}

    def review_answer_feedback(self, turn_id: str, revision: int, status: str, actor_id: str) -> bool:
        with self._lock, self._write(immediate=True):
            return bool(self._db.execute(
                "UPDATE answer_feedback SET status=?, revision=revision+1, reviewed_by=?, reviewed_at=? "
                "WHERE turn_id=? AND revision=? AND vote='not_helpful'",
                (status, actor_id, now_iso(), turn_id, revision),
            ).rowcount)

    def new_turn(self, session_id: str, role: str, content: str, lang: str,
                 matched_ids: list[str] | None = None, escalated: bool = False) -> ChatTurn:
        t = ChatTurn(_uid("trn"), session_id, role, content, lang, matched_ids or [], escalated)
        self.add_turn(t)
        return t

    # ---- escalation tickets ---------------------------------------------
    def create_ticket(self, *, session_id: str, reason: str, lang: str, mode: str, channel: str,
                      question: str, summary: str, request_key: str | None) -> tuple[EscalationTicket, str, bool] | None:
        request_hash = _digest("request:" + request_key) if request_key else None
        receipt = _digest("receipt:" + request_key) if request_key else secrets.token_urlsafe(32)
        ticket = EscalationTicket(_uid("esc"), session_id, now_iso(), "new", reason, lang, mode, question,
                                  summary, channel=channel)
        with self._lock, self._write(immediate=True):
            if not self.public_session(session_id, mode):
                return None
            if request_hash:
                row = self._db.execute("SELECT * FROM escalation_tickets WHERE request_hash=?", (request_hash,)).fetchone()
                if row:
                    return self._row_to_ticket(row), receipt, False
            self._db.execute("""INSERT INTO escalation_tickets
                (id, session_id, created_at, status, reason, lang, mode, question, summary, channel, request_hash, receipt_hash, seq)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,(SELECT COALESCE(MAX(seq),0)+1 FROM escalation_tickets))""",
                (ticket.id, session_id, ticket.created_at, ticket.status, reason, lang, mode, question, summary,
                 channel, request_hash, _digest(receipt)))
        return ticket, receipt, True

    def list_tickets(self, agent_id: str | None = None) -> list[EscalationTicket]:
        with self._lock:
            if agent_id is None:
                rows = self._db.execute("SELECT * FROM escalation_tickets ORDER BY seq DESC").fetchall()
            else:
                rows = self._db.execute("""SELECT * FROM escalation_tickets
                    WHERE owner_id=? OR (owner_id IS NULL AND owner='' AND status='new') ORDER BY seq DESC""", (agent_id,)).fetchall()
        return [self._row_to_ticket(r) for r in rows]

    def get_ticket(self, ticket_id: str) -> EscalationTicket | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM escalation_tickets WHERE id=?", (ticket_id,)).fetchone()
        return self._row_to_ticket(row) if row else None

    def ticket_by_receipt(self, ticket_id: str, receipt: str) -> EscalationTicket | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM escalation_tickets WHERE id=? AND receipt_hash=?",
                                   (ticket_id, _digest(receipt))).fetchone()
        return self._row_to_ticket(row) if row else None

    @staticmethod
    def can_read_ticket(ticket: EscalationTicket, agent_id: str) -> bool:
        return ticket.owner_id == agent_id or (ticket.owner_id is None and not ticket.owner and ticket.status == "new")

    def _record_ticket_change(self, ticket: EscalationTicket, *, status: str, owner_id: str | None, owner: str,
                              actor_id: str, actor: str, action: str, note: str = "") -> None:
        now = now_iso()
        self._db.execute("""UPDATE escalation_tickets SET status=?, owner_id=?, owner=?, updated_at=?,
            first_action_at=CASE WHEN CAST(? AS TEXT) IS NULL THEN first_action_at ELSE COALESCE(first_action_at,?) END,
            version=version+1 WHERE id=?""", (status, owner_id, owner, now, owner_id, now, ticket.id))
        self._db.execute("""INSERT INTO ticket_activity (ticket_id, changed_at, status, owner, actor_id, actor, action, note)
            VALUES (?,?,?,?,?,?,?,?)""", (ticket.id, now, status, owner, actor_id, actor, action, note))

    def act_on_ticket(self, ticket_id: str, *, actor_id: str, actor: str, supervisor: bool,
                      action: str, version: int, assignee: str | None, note: str, category: str | None,
                      allow_demo: bool, allow_waiting: bool) -> EscalationTicket | None:
        with self._lock, self._write(immediate=True):
            ticket = self.get_ticket(ticket_id)
            if actor_id.startswith("staff-"):
                account = self.staff_account(actor_id)
                if not account or not account["active"]:
                    return None
            if not ticket or (not supervisor and not self.can_read_ticket(ticket, actor_id)):
                return None
            if version != ticket.version:
                raise TicketConflict("stale_ticket")
            status, owner_id, owner = ticket.status, ticket.owner_id, ticket.owner
            if action == "claim" and not supervisor and status == "new" and owner_id is None:
                status, owner_id, owner = "in_progress", actor_id, actor
            elif action == "assign" and supervisor and status in {"new", "in_progress", "waiting"}:
                if assignee:
                    account = self.staff_account(assignee)
                    if allow_demo and assignee == "demo-support":
                        account = {"name": "Local support agent", "role": "support", "active": True}
                    if not account or not account["active"] or account["role"] != "support":
                        raise TicketConflict("invalid_assignee")
                    status, owner_id, owner = "in_progress", assignee, account["name"]
                else:
                    status, owner_id, owner = "new", None, ""
            elif action == "reopen" and supervisor and status in {"resolved", "closed"}:
                status, owner_id, owner = "new", None, ""
            elif (supervisor or owner_id == actor_id) and status in {"in_progress", "waiting"}:
                if action == "resolve" and note:
                    status = "resolved"
                elif action == "wait" and allow_waiting and status == "in_progress":
                    status = "waiting"
                elif action == "resume" and status == "waiting":
                    status = "in_progress"
                elif action == "flag" and category:
                    result = self._db.execute("INSERT INTO ticket_knowledge_gaps VALUES (?,?) ON CONFLICT DO NOTHING",
                                              (ticket.id, category))
                    if not result.rowcount:
                        return ticket
                    note = category
                elif action != "note" or not note:
                    raise TicketConflict("invalid_ticket_action")
            else:
                raise TicketConflict("invalid_ticket_action")
            self._record_ticket_change(ticket, status=status, owner_id=owner_id, owner=owner, actor_id=actor_id,
                                       actor=actor, action=action, note=note)
            return self.get_ticket(ticket_id)

    def ticket_activity(self, ticket: EscalationTicket) -> list[dict]:
        with self._lock:
            rows = self._db.execute("""SELECT changed_at, status, owner, actor_id, actor, action, note
                FROM ticket_activity WHERE ticket_id=? ORDER BY seq""", (ticket.id,)).fetchall()
        return [{"changed_at": ticket.created_at, "status": "new", "owner": "", "action": "created"}, *map(dict, rows)]

    def create_staff(self, name: str, role: str, created_by: str) -> tuple[dict, str]:
        staff_id, token = _uid("staff"), "yosr_" + secrets.token_urlsafe(32)
        with self._lock, self._write():
            self._db.execute("INSERT INTO staff_accounts VALUES (?,?,?,?,?,?,?)",
                             (staff_id, name, role, _digest(token), 1, now_iso(), created_by))
            return self.staff_account(staff_id), token

    def staff_account(self, staff_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT id, name, role, active FROM staff_accounts WHERE id=?", (staff_id,)).fetchone()
        return dict(row) if row else None

    def staff_for_token(self, token: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT id, name, role FROM staff_accounts WHERE token_hash=? AND active=1",
                                   (_digest(token),)).fetchone()
        return dict(row) if row else None

    def list_staff(self, role: str | None = None, *, active_only: bool = False) -> list[dict]:
        with self._lock:
            rows = self._db.execute("""SELECT id, name, role, active FROM staff_accounts
                WHERE (CAST(? AS TEXT) IS NULL OR role=?) AND (?=0 OR active=1) ORDER BY name, id""",
                                    (role, role, int(active_only))).fetchall()
        return list(map(dict, rows))

    def disable_staff(self, staff_id: str, *, actor_id: str, actor: str) -> bool:
        with self._lock, self._write(immediate=True):
            result = self._db.execute("UPDATE staff_accounts SET active=0 WHERE id=?", (staff_id,))
            if not result.rowcount:
                return False
            cases = self._db.execute("SELECT * FROM escalation_tickets WHERE owner_id=? AND status IN ('in_progress','waiting')",
                                     (staff_id,)).fetchall()
            for case in cases:
                self._record_ticket_change(self._row_to_ticket(case), status="new", owner_id=None, owner="",
                                           actor_id=actor_id, actor=actor, action="account_disabled")
        return True

    def knowledge_gap_counts(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT category, COUNT(*) AS count FROM ticket_knowledge_gaps GROUP BY category").fetchall()
        return list(map(dict, rows))

    @staticmethod
    def _row_to_ticket(row: sqlite3.Row) -> EscalationTicket:
        d = dict(row)
        d.pop("seq", None)
        d.pop("request_hash", None)
        d.pop("receipt_hash", None)
        return EscalationTicket(**d)

    # ---- analytics events -------------------------------------------------
    def add_event(self, ev: FaqAnalyticsEvent, *, active_chat_only: bool = False) -> None:
        with self._lock, self._write(immediate=active_chat_only):
            if active_chat_only and not self.public_session(ev.session_id, ev.mode):
                return
            self._db.execute("INSERT INTO faq_analytics_events (id, created_at, session_id, lang, mode, topic_id, question, "
                             "escalated, expired_hit, channel) VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (ev.id, ev.created_at, ev.session_id, ev.lang, ev.mode, ev.topic_id,
                              ev.question, int(ev.escalated), int(ev.expired_hit), ev.channel or "qa"))

    def list_events(self) -> list[FaqAnalyticsEvent]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM faq_analytics_events ORDER BY created_at").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["escalated"] = bool(d["escalated"])
            d["expired_hit"] = bool(d["expired_hit"])
            d["channel"] = d.get("channel") or "qa"
            out.append(FaqAnalyticsEvent(**d))
        return out

    def new_event(self, **kw) -> FaqAnalyticsEvent:
        ev = FaqAnalyticsEvent(id=_uid("evt"), created_at=now_iso(), **kw)
        self.add_event(ev, active_chat_only=True)
        return ev

    # ---- navigation events (no PII: role / event / target slugs only) ------
    def add_nav_event(self, *, session_id: str | None, role: str, event: str, target: str,
                      created_at: str | None = None) -> None:
        with self._lock:
            self._db.execute("INSERT INTO nav_events VALUES (?,?,?,?,?,?)",
                             (_uid("nav"), created_at or now_iso(), session_id or "", role, event, target))
            self._db.commit()

    def list_nav_events(self, since: str | None = None) -> list[dict]:
        with self._lock:
            if since:
                rows = self._db.execute("SELECT * FROM nav_events WHERE created_at >= ? ORDER BY created_at", (since,)).fetchall()
            else:
                rows = self._db.execute("SELECT * FROM nav_events ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    # ---- admin-added sources (uploads / links) ingestion metadata ----------
    def add_admin_source(self, *, commit: bool = True, **kw) -> None:
        cols = ("package_id", "created_at", "kind", "title", "source_url", "filename", "method", "ocr_used", "chars", "chunks", "status")
        kw.setdefault("created_at", now_iso())
        if kw.get("ocr_used") is not None:
            kw["ocr_used"] = int(kw["ocr_used"])
        names, marks = ",".join(cols), ",".join("?" for _ in cols)
        updates = ",".join(f"{col}=excluded.{col}" for col in cols[1:])
        with self._lock, (self._write() if commit else nullcontext()):
            self._db.execute(f"INSERT INTO admin_sources ({names}) VALUES ({marks}) ON CONFLICT(package_id) DO UPDATE SET {updates}",
                             [kw.get(c) for c in cols])

    def list_admin_sources(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM admin_sources ORDER BY created_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["ocr_used"] = bool(d["ocr_used"])
            out.append(d)
        return out

    def count_chunks(self, package_id: str) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) AS n FROM document_chunks WHERE package_id=? AND position >= 0",
                                    (package_id,)).fetchone()["n"]

    def reset_events(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM faq_analytics_events")
            self._db.commit()
