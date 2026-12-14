-- PostgreSQL + pgvector schema for the FULL (production) version of TAX-02.
-- The MVP in this repo persists the same entities in SQLite (app/store.py).
-- Run:  psql "$DATABASE_URL" -f db/schema.sql
-- NOTE: starter sample data only; load official, legally reviewed content in production.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS facilitation_packages (
    id                    TEXT PRIMARY KEY,
    category              TEXT NOT NULL,
    title_ar              TEXT NOT NULL,
    title_en              TEXT NOT NULL,
    source_reference_ar   TEXT NOT NULL,
    source_reference_en   TEXT NOT NULL,
    source_url            TEXT NOT NULL,
    effective_date        DATE NOT NULL,
    expiry_date           DATE,
    summary_ar            TEXT NOT NULL,
    summary_en            TEXT NOT NULL,
    details_ar            TEXT NOT NULL,
    details_en            TEXT NOT NULL,
    keywords_ar           TEXT[] NOT NULL DEFAULT '{}',
    keywords_en           TEXT[] NOT NULL DEFAULT '{}',
    follow_ups_ar         TEXT[] NOT NULL DEFAULT '{}',
    follow_ups_en         TEXT[] NOT NULL DEFAULT '{}',
    source                TEXT NOT NULL DEFAULT 'builtin',
    document_type         TEXT NOT NULL DEFAULT '',
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS legal_citations (
    id             TEXT PRIMARY KEY,
    package_id     TEXT NOT NULL REFERENCES facilitation_packages(id) ON DELETE CASCADE,
    reference_ar   TEXT NOT NULL,
    reference_en   TEXT NOT NULL,
    source_url     TEXT NOT NULL,
    effective_date DATE NOT NULL,
    expiry_date    DATE
);

-- Retrieval unit (position -1 = title/summary/keywords header passage). embedding dimension must match the
-- embedding model: 384 for paraphrase-multilingual-MiniLM-L12-v2 (MVP default), 1024 for multilingual-e5-large.
CREATE TABLE IF NOT EXISTS document_chunks (
    id         TEXT PRIMARY KEY,
    package_id TEXT NOT NULL REFERENCES facilitation_packages(id) ON DELETE CASCADE,
    lang       TEXT NOT NULL CHECK (lang IN ('ar','en')),
    position   INT  NOT NULL,
    text       TEXT NOT NULL,
    embedding  vector(1024),
    embedding_model TEXT
);
CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
    ON document_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS document_chunks_text_trgm
    ON document_chunks USING gin (text gin_trgm_ops);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id         TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    lang       TEXT NOT NULL DEFAULT 'auto',
    mode       TEXT NOT NULL DEFAULT 'external'
);

-- Zero-PII: content is stored only after the PII guard masked national IDs / tax registration numbers.
CREATE TABLE IF NOT EXISTS chat_turns (
    id          TEXT PRIMARY KEY,
    session_id  TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user','assistant')),
    content     TEXT NOT NULL,
    lang        TEXT NOT NULL,
    matched_ids TEXT[] NOT NULL DEFAULT '{}',
    escalated   BOOLEAN NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS escalation_tickets (
    id            TEXT PRIMARY KEY,
    session_id    TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    status        TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','handed_off','closed')),
    reason        TEXT NOT NULL,
    lang          TEXT NOT NULL,
    mode          TEXT NOT NULL,
    question      TEXT NOT NULL,
    summary       TEXT NOT NULL,
    crm_reference TEXT
);

CREATE TABLE IF NOT EXISTS faq_analytics_events (
    id         TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    session_id TEXT,
    lang       TEXT NOT NULL,
    mode       TEXT NOT NULL,
    topic_id   TEXT REFERENCES facilitation_packages(id) ON DELETE SET NULL,
    question   TEXT NOT NULL,
    escalated  BOOLEAN NOT NULL DEFAULT FALSE,
    expired_hit BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS faq_events_topic_idx ON faq_analytics_events(topic_id);
