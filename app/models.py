"""Domain data model (dataclasses). Persisted by app/store.py (SQLite) and
mirrored for production in db/schema.sql (PostgreSQL + pgvector)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Literal


DocumentType = Literal["", "law", "decree", "guide", "form", "notice", "faq", "other"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(str(value)[:10])


@dataclass
class FacilitationPackage:
    """One tax facilitation / incentive (starter sample data, NOT official legal text)."""

    id: str
    category: str
    title_ar: str
    title_en: str
    source_reference_ar: str
    source_reference_en: str
    source_url: str
    effective_date: str
    expiry_date: str | None
    summary_ar: str
    summary_en: str
    details_ar: str
    details_en: str
    keywords_ar: list[str] = field(default_factory=list)
    keywords_en: list[str] = field(default_factory=list)
    follow_ups_ar: list[str] = field(default_factory=list)
    follow_ups_en: list[str] = field(default_factory=list)
    source: str = "builtin"  # builtin | custom (hot-added through the admin console)
    document_type: DocumentType = ""
    source_pages: int | None = None
    source_coverage: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "FacilitationPackage":
        names = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in names})

    def to_dict(self) -> dict:
        return asdict(self)

    def title(self, lang: str) -> str:
        return self.title_ar if lang == "ar" else self.title_en

    def summary(self, lang: str) -> str:
        return self.summary_ar if lang == "ar" else self.summary_en

    def details(self, lang: str) -> str:
        return self.details_ar if lang == "ar" else self.details_en

    @property
    def uses_extracted_passages(self) -> bool:
        return self.source == "official" or self.category in ("admin_upload", "admin_url")

    @property
    def extracted_text(self) -> str:
        # Older uploads stored the same extracted text under both UI languages.
        fields = dict.fromkeys((self.details_ar, self.details_en))
        return "\n".join(field for field in fields if field)

    def reference(self, lang: str) -> str:
        return self.source_reference_ar if lang == "ar" else self.source_reference_en

    def follow_ups(self, lang: str) -> list[str]:
        return self.follow_ups_ar if lang == "ar" else self.follow_ups_en

    def expiry(self) -> date | None:
        return parse_date(self.expiry_date)

    def is_expired(self, today: date) -> bool:
        exp = self.expiry()
        return exp is not None and exp < today

    def days_left(self, today: date) -> int | None:
        exp = self.expiry()
        return None if exp is None else (exp - today).days


@dataclass
class LegalCitation:
    id: str
    package_id: str
    reference_ar: str
    reference_en: str
    source_url: str
    effective_date: str
    expiry_date: str | None = None


@dataclass
class DocumentChunk:
    """A retrievable passage of a package (one bullet of its details; position -1 is the
    title + summary + keywords "header" passage). Carries a dense embedding vector used by the
    hybrid retriever (stored as JSON in SQLite; vector(N) column in PostgreSQL + pgvector)."""

    id: str
    package_id: str
    lang: str
    position: int
    text: str
    embedding: list[float] | None = None
    embedding_model: str | None = None


@dataclass
class ChatSession:
    id: str
    created_at: str
    lang: str = "auto"
    mode: str = "external"


@dataclass
class ChatTurn:
    """Zero-PII: content is stored only AFTER the PII guard has masked it."""

    id: str
    session_id: str
    role: str  # user | assistant
    content: str
    lang: str
    matched_ids: list[str] = field(default_factory=list)
    escalated: bool = False
    created_at: str = field(default_factory=now_iso)


@dataclass
class EscalationTicket:
    id: str
    session_id: str
    created_at: str
    status: str  # new | in_progress | waiting | resolved | closed (legacy)
    reason: str  # out_of_scope | low_confidence | user_requested_human
    lang: str
    mode: str
    question: str
    summary: str
    crm_reference: str | None = None
    owner: str = ""
    owner_id: str | None = None
    channel: str = "unknown"
    first_action_at: str | None = None
    updated_at: str | None = None
    version: int = 0

    def to_dict(self, *, staff: bool = False) -> dict:
        if staff:
            return asdict(self)
        return {"id": self.id, "status": self.status, "created_at": self.created_at, "updated_at": self.updated_at}


@dataclass
class FaqAnalyticsEvent:
    id: str
    created_at: str
    session_id: str
    lang: str
    mode: str
    topic_id: str | None
    question: str
    escalated: bool
    expired_hit: bool
    channel: str = "qa"  # qa (customer Q&A) | ai_chat (conversational "Chat with AI" mode)


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)
