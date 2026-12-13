"""SQLite persistence for the MVP (stdlib only, zero setup).

Production swap: replace this module with a PostgreSQL + pgvector implementation
(schema in db/schema.sql); the rest of the app only talks to the Store interface.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from pathlib import Path

from .models import (ChatSession, ChatTurn, DocumentChunk, EscalationTicket, FacilitationPackage,
                     FaqAnalyticsEvent, LegalCitation, now_iso)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS facilitation_packages (
    id TEXT PRIMARY KEY, category TEXT, title_ar TEXT, title_en TEXT,
    source_reference_ar TEXT, source_reference_en TEXT, source_url TEXT,
    effective_date TEXT, expiry_date TEXT, summary_ar TEXT, summary_en TEXT,
    details_ar TEXT, details_en TEXT, keywords_ar TEXT, keywords_en TEXT,
    follow_ups_ar TEXT, follow_ups_en TEXT, source TEXT, position INTEGER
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
CREATE TABLE IF NOT EXISTS chat_turns (
    id TEXT PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, lang TEXT,
    matched_ids TEXT, escalated INTEGER, created_at TEXT, seq INTEGER
);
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
"""

_LIST_FIELDS = ("keywords_ar", "keywords_en", "follow_ups_ar", "follow_ups_en")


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
    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(_SCHEMA)
            cols = {r[1] for r in self._db.execute("PRAGMA table_info(document_chunks)").fetchall()}
            for col in ("embedding", "embedding_model"):  # migrate databases created by v1.0
                if col not in cols:
                    self._db.execute("ALTER TABLE document_chunks ADD COLUMN %s TEXT" % col)
            ev_cols = {r[1] for r in self._db.execute("PRAGMA table_info(faq_analytics_events)").fetchall()}
            if "channel" not in ev_cols:  # migrate databases created before the AI chat mode
                self._db.execute("ALTER TABLE faq_analytics_events ADD COLUMN channel TEXT DEFAULT 'qa'")
            self._db.commit()
        self.version = 0  # bumped on every knowledge change so the RAG index can reload

    # ---- knowledge -----------------------------------------------------
    def seed_from_json(self, path: str | Path) -> int:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = raw["entries"] if isinstance(raw, dict) else raw
        for e in entries:
            self.upsert_package(FacilitationPackage.from_dict({**e, "source": "builtin"}))
        return len(entries)

    def upsert_package(self, pkg: FacilitationPackage) -> None:
        with self._lock:
            d = pkg.to_dict()
            for f in _LIST_FIELDS:
                d[f] = json.dumps(d[f], ensure_ascii=False)
            row = self._db.execute("SELECT position FROM facilitation_packages WHERE id=?", (pkg.id,)).fetchone()
            if row:
                d["position"] = row["position"]
            else:
                n = self._db.execute("SELECT COALESCE(MAX(position),-1)+1 FROM facilitation_packages").fetchone()[0]
                d["position"] = n
            cols = ",".join(d.keys())
            marks = ",".join("?" for _ in d)
            self._db.execute("INSERT OR REPLACE INTO facilitation_packages (%s) VALUES (%s)" % (cols, marks), list(d.values()))
            self._db.execute("DELETE FROM legal_citations WHERE package_id=?", (pkg.id,))
            # keep already-computed vectors for unchanged passages (no re-embedding on every restart)
            prev = {(r["lang"], r["text"]): (r["embedding"], r["embedding_model"]) for r in self._db.execute(
                "SELECT lang, text, embedding, embedding_model FROM document_chunks WHERE package_id=? AND embedding IS NOT NULL",
                (pkg.id,)).fetchall()}
            self._db.execute("DELETE FROM document_chunks WHERE package_id=?", (pkg.id,))
            cit = LegalCitation(_uid("cit"), pkg.id, pkg.source_reference_ar, pkg.source_reference_en,
                                pkg.source_url, pkg.effective_date, pkg.expiry_date)
            self._db.execute("INSERT INTO legal_citations VALUES (?,?,?,?,?,?,?)",
                             (cit.id, cit.package_id, cit.reference_ar, cit.reference_en,
                              cit.source_url, cit.effective_date, cit.expiry_date))
            for lang in ("ar", "en"):
                header = " ".join(x for x in (pkg.title(lang), pkg.summary(lang),
                                              " ".join(pkg.keywords_ar if lang == "ar" else pkg.keywords_en)) if x)
                passages = [(-1, header)] + list(enumerate(bullets(pkg.details(lang))))
                for i, text in passages:
                    if not text.strip():
                        continue
                    ch = DocumentChunk(_uid("chk"), pkg.id, lang, i, text)
                    vec, model = prev.get((lang, text), (None, None))
                    self._db.execute("INSERT INTO document_chunks VALUES (?,?,?,?,?,?,?)",
                                     (ch.id, ch.package_id, ch.lang, ch.position, ch.text, vec, model))
            self._db.commit()
            self.version += 1

    def delete_package(self, package_id: str) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM facilitation_packages WHERE id=? AND source='custom'", (package_id,))
            if cur.rowcount:
                self._db.execute("DELETE FROM legal_citations WHERE package_id=?", (package_id,))
                self._db.execute("DELETE FROM admin_sources WHERE package_id=?", (package_id,))
                self._db.execute("DELETE FROM document_chunks WHERE package_id=?", (package_id,))
            self._db.commit()
            self.version += 1
            return bool(cur.rowcount)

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

    def set_chunk_embeddings(self, items: list[tuple[str, list[float]]], model: str) -> None:
        """Persist dense vectors for chunks (does not bump the knowledge version)."""
        with self._lock:
            self._db.executemany("UPDATE document_chunks SET embedding=?, embedding_model=? WHERE id=?",
                                 [(json.dumps([round(x, 6) for x in vec]), model, cid) for cid, vec in items])
            self._db.commit()

    def embedding_stats(self) -> dict:
        with self._lock:
            total = self._db.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
            done = self._db.execute("SELECT COUNT(*) FROM document_chunks WHERE embedding IS NOT NULL").fetchone()[0]
            models = [r[0] for r in self._db.execute(
                "SELECT DISTINCT embedding_model FROM document_chunks WHERE embedding_model IS NOT NULL").fetchall()]
        return {"chunks": total, "embedded_chunks": done, "models": models}

    def list_citations(self) -> list[LegalCitation]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM legal_citations").fetchall()
        return [LegalCitation(**dict(r)) for r in rows]

    # ---- sessions & turns ----------------------------------------------
    def ensure_session(self, session_id: str | None, lang: str, mode: str) -> ChatSession:
        with self._lock:
            if session_id:
                row = self._db.execute("SELECT * FROM chat_sessions WHERE id=?", (session_id,)).fetchone()
                if row:
                    return ChatSession(**dict(row))
            s = ChatSession(session_id or _uid("ses"), now_iso(), lang, mode)
            self._db.execute("INSERT INTO chat_sessions VALUES (?,?,?,?)", (s.id, s.created_at, s.lang, s.mode))
            self._db.commit()
            return s

    def add_turn(self, turn: ChatTurn) -> None:
        with self._lock:
            seq = self._db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM chat_turns").fetchone()[0]
            self._db.execute("INSERT INTO chat_turns VALUES (?,?,?,?,?,?,?,?,?)",
                             (turn.id, turn.session_id, turn.role, turn.content, turn.lang,
                              json.dumps(turn.matched_ids), int(turn.escalated), turn.created_at, seq))
            self._db.commit()

    def get_turns(self, session_id: str, limit: int = 20) -> list[ChatTurn]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM (SELECT * FROM chat_turns WHERE session_id=? ORDER BY seq DESC LIMIT ?) ORDER BY seq",
                (session_id, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d.pop("seq")
            d["matched_ids"] = json.loads(d["matched_ids"] or "[]")
            d["escalated"] = bool(d["escalated"])
            out.append(ChatTurn(**d))
        return out

    def new_turn(self, session_id: str, role: str, content: str, lang: str,
                 matched_ids: list[str] | None = None, escalated: bool = False) -> ChatTurn:
        t = ChatTurn(_uid("trn"), session_id, role, content, lang, matched_ids or [], escalated)
        self.add_turn(t)
        return t

    # ---- escalation tickets ---------------------------------------------
    def create_ticket(self, *, session_id: str, reason: str, lang: str, mode: str,
                      question: str, summary: str) -> EscalationTicket:
        t = EscalationTicket(_uid("esc"), session_id, now_iso(), "open", reason, lang, mode, question, summary)
        with self._lock:
            seq = self._db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM escalation_tickets").fetchone()[0]
            self._db.execute("INSERT INTO escalation_tickets VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                             (t.id, t.session_id, t.created_at, t.status, t.reason, t.lang, t.mode,
                              t.question, t.summary, t.crm_reference, seq))
            self._db.commit()
        return t

    def list_tickets(self) -> list[EscalationTicket]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM escalation_tickets ORDER BY seq DESC").fetchall()
        return [self._row_to_ticket(r) for r in rows]

    def get_ticket(self, ticket_id: str) -> EscalationTicket | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM escalation_tickets WHERE id=?", (ticket_id,)).fetchone()
        return self._row_to_ticket(row) if row else None

    def update_ticket(self, ticket_id: str, *, status: str | None = None, crm_reference: str | None = None) -> None:
        with self._lock:
            if status:
                self._db.execute("UPDATE escalation_tickets SET status=? WHERE id=?", (status, ticket_id))
            if crm_reference:
                self._db.execute("UPDATE escalation_tickets SET crm_reference=? WHERE id=?", (crm_reference, ticket_id))
            self._db.commit()

    @staticmethod
    def _row_to_ticket(row: sqlite3.Row) -> EscalationTicket:
        d = dict(row)
        d.pop("seq", None)
        return EscalationTicket(**d)

    # ---- analytics events -------------------------------------------------
    def add_event(self, ev: FaqAnalyticsEvent) -> None:
        with self._lock:
            self._db.execute("INSERT INTO faq_analytics_events (id, created_at, session_id, lang, mode, topic_id, question, "
                             "escalated, expired_hit, channel) VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (ev.id, ev.created_at, ev.session_id, ev.lang, ev.mode, ev.topic_id,
                              ev.question, int(ev.escalated), int(ev.expired_hit), ev.channel or "qa"))
            self._db.commit()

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
        self.add_event(ev)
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
    def add_admin_source(self, **kw) -> None:
        cols = ("package_id", "created_at", "kind", "title", "source_url", "filename", "method", "ocr_used", "chars", "chunks", "status")
        kw.setdefault("created_at", now_iso())
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO admin_sources (%s) VALUES (%s)" % (",".join(cols), ",".join("?" for _ in cols)),
                             [kw.get(c) for c in cols])
            self._db.commit()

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
            return self._db.execute("SELECT COUNT(*) FROM document_chunks WHERE package_id=? AND position >= 0",
                                    (package_id,)).fetchone()[0]

    def reset_events(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM faq_analytics_events")
            self._db.commit()
