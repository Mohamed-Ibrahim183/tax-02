"""Copy a SQLite Yosr database into an empty PostgreSQL database, with row-level verification."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .postgres import PostgresConnection


TABLES = (
    "facilitation_packages", "legal_citations", "document_chunks", "chat_sessions", "chat_context", "chat_turns",
    "escalation_tickets", "faq_analytics_events", "nav_events", "admin_sources", "knowledge_workflow",
    "knowledge_replacements", "knowledge_source_keys", "ticket_activity", "staff_accounts", "ticket_knowledge_gaps",
    "reviewed_answers", "reviewed_answer_keys", "reviewed_answer_history", "answer_feedback",
)
OPTIONAL_TABLES = {"chat_context", "reviewed_answers", "reviewed_answer_keys", "reviewed_answer_history", "answer_feedback"}


def _comparison_rows(columns, rows):
    vector_index = columns.index("embedding") if "embedding" in columns else None
    result = []
    for row in rows:
        values = list(row)
        if vector_index is not None and values[vector_index] is not None:
            # SQLite serialized vectors at six decimals. pgvector returns its nearest float32 values.
            values[vector_index] = [round(float(value), 6) or 0.0 for value in json.loads(values[vector_index])]
        result.append(json.dumps(values, ensure_ascii=False))
    return sorted(result)


def migrate(source: Path, database_url: str) -> dict[str, int]:
    sqlite_url = source.resolve().as_uri() + "?mode=ro"
    db = PostgresConnection(database_url)
    try:
        with closing(sqlite3.connect(sqlite_url, uri=True)) as original, db.write():
            original.execute("BEGIN")
            populated = any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() for table in TABLES)
            source_tables = {name for (name,) in original.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            counts = {}
            for table in TABLES:
                if table in OPTIONAL_TABLES and table not in source_tables:
                    if db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                        raise ValueError(f"PostgreSQL contents differ from SQLite in {table}. The copy was rolled back.")
                    counts[table] = 0
                    continue
                cursor = original.execute(f"SELECT * FROM {table}")
                columns = tuple(column[0] for column in cursor.description)
                values = cursor.fetchall()
                # Column names come from the local SQLite schema, which is still validated before reuse.
                if not all(column.isascii() and column.replace("_", "").isalnum() for column in columns):
                    raise ValueError(f"Unsupported column name in {table}")
                column_list = ",".join(f'"{column}"' for column in columns)
                if not populated and values:
                    markers = ",".join("?::vector" if column == "embedding" else "?" for column in columns)
                    db.executemany(f"INSERT INTO {table} ({column_list}) VALUES ({markers})", values)
                copied = db.execute(f"SELECT {column_list} FROM {table}").fetchall()
                projected = (tuple(row[column] for column in columns) for row in copied)
                if _comparison_rows(columns, values) != _comparison_rows(columns, projected):
                    raise ValueError(f"PostgreSQL contents differ from SQLite in {table}. The copy was rolled back.")
                counts[table] = len(values)
            if not populated and counts["ticket_activity"]:
                next_seq = db.execute("SELECT MAX(seq)+1 AS n FROM ticket_activity").fetchone()["n"]
                db.execute(f"ALTER TABLE ticket_activity ALTER COLUMN seq RESTART WITH {next_seq:d}")
        return counts
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the source SQLite database or its snapshot")
    args = parser.parse_args()
    database_url = os.environ.get("TAX_AI_DATABASE_URL")
    if not database_url:
        parser.error("Set TAX_AI_DATABASE_URL to the target PostgreSQL database")
    print(json.dumps(migrate(args.source, database_url), indent=2))


if __name__ == "__main__":
    main()
