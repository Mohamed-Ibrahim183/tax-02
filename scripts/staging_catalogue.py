"""Prepare and serve a local PostgreSQL staging copy of the reviewed catalogue."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo


ROOT = Path(__file__).resolve().parents[1]
STAGING_NAME = re.compile(r"yosr_stage_\d{8}t\d{6}_[0-9a-f]{6}")
OFFICIAL = "SELECT id FROM public.facilitation_packages WHERE source='official'"
APPROVED = "SELECT id FROM public.reviewed_answers WHERE status='approved'"
# Copy only serving data. Keep inactive managed IDs as empty tombstones so a
# withdrawn managed answer cannot fall back to its bundled wording.
CATALOGUE = (
    ("facilitation_packages", "id IN (" + OFFICIAL + ")", "id"),
    ("document_chunks", "package_id IN (" + OFFICIAL + ")", "id"),
    ("legal_citations", "package_id IN (" + OFFICIAL + ")", "id"),
    ("knowledge_source_keys", "package_id IN (" + OFFICIAL + ")", "package_id,kind,fingerprint"),
    ("reviewed_answers", "status='approved' OR left(id,18)='reviewed-property-' OR left(id,13)='reviewed-eta-'",
     "id"),
    ("reviewed_answer_keys", "answer_id IN (" + APPROVED + ")", "question_key"),
    ("knowledge_revision", "singleton=1", "singleton"),
)


def local_settings() -> tuple[dict, str]:
    env = dotenv_values(ROOT / ".env.local")
    dsn = os.environ.get("YOSR_STAGING_SOURCE_URL") or env.get("TAX_AI_DATABASE_URL")
    if not dsn:
        raise ValueError("Configure the local PostgreSQL catalogue URL first.")
    settings = conninfo_to_dict(dsn)
    host = settings.get("host")
    dbname = settings.get("dbname")
    if host not in {"127.0.0.1", "localhost", "::1"} or not dbname or STAGING_NAME.fullmatch(dbname):
        raise ValueError("The source must be a named, non-staging PostgreSQL database on loopback.")
    # Reconstruct the DSN so a service, host address or connection option cannot
    # redirect the connection or select a different schema.
    local = {key: settings[key] for key in ("host", "port", "dbname", "user", "password") if key in settings}
    local.update(hostaddr="::1" if host == "::1" else "127.0.0.1", options="-csearch_path=public")
    qwen_url = os.environ.get("QWEN_EMBEDDING_URL") or env.get("QWEN_EMBEDDING_URL") or "http://127.0.0.1:11434"
    qwen = urlsplit(qwen_url)
    if qwen.scheme not in {"http", "https"} or qwen.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Staging embeddings must use a loopback Ollama endpoint.")
    return local, qwen_url


def staging_url(name: str) -> str:
    if not STAGING_NAME.fullmatch(name):
        raise ValueError("Refusing to open a database outside the staging naming convention.")
    settings, _ = local_settings()
    return make_conninfo(**{**settings, "dbname": name})


def _copy_catalogue(source, target) -> dict:
    result = {}
    for table, predicate, ordering in CATALOGUE:
        columns = [row[0] for row in target.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position", (table,),
        )]
        names = sql.SQL(", ").join(map(sql.Identifier, columns))
        expression = {
            "content": sql.SQL("CASE WHEN status='approved' THEN content ELSE "
                               "'{\"questions_ar\":[],\"questions_en\":[],\"evidence\":[]}' END"),
        } if table == "reviewed_answers" else {}
        values = sql.SQL(", ").join(expression.get(column, sql.Identifier(column)) for column in columns)
        read = sql.SQL("COPY (SELECT {} FROM public.{} WHERE {} ORDER BY {}) TO STDOUT").format(
            values, sql.Identifier(table), sql.SQL(predicate), sql.SQL(ordering),
        )
        if table == "knowledge_revision":
            target.execute("DELETE FROM public.knowledge_revision WHERE singleton=1")
        write = sql.SQL("COPY public.{} ({}) FROM STDIN").format(sql.Identifier(table), names)
        digest = hashlib.sha256()
        with source.cursor().copy(read) as reader, target.cursor().copy(write) as writer:
            for block in reader:
                digest.update(block)
                writer.write(block)
        count = target.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(table))).fetchone()[0]
        result[table] = {"rows": count, "sha256": digest.hexdigest()}
    return result


def prepare() -> Path:
    settings, _ = local_settings()
    now = datetime.now(timezone.utc)
    name = f"yosr_stage_{now:%Y%m%dt%H%M%S}_{uuid.uuid4().hex[:6]}"
    source_url = make_conninfo(**settings)
    with psycopg.connect(source_url, autocommit=True, connect_timeout=5) as control:
        control.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    try:
        with psycopg.connect(source_url, connect_timeout=5) as source, psycopg.connect(
            staging_url(name), connect_timeout=5,
        ) as target:
            source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            revision = source.execute("SELECT revision FROM public.knowledge_revision WHERE singleton=1").fetchone()[0]
            target.execute((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
            tables = _copy_catalogue(source, target)
            if not all(tables[table]["rows"] for table in ("facilitation_packages", "document_chunks", "reviewed_answers")):
                raise ValueError("The catalogue snapshot is incomplete.")
            server = target.execute("SHOW server_version").fetchone()[0]
            vector = target.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
    except Exception:
        with psycopg.connect(source_url, autocommit=True, connect_timeout=5) as control:
            control.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        raise
    manifest = {
        "format": 1, "database": name, "captured_at": now.isoformat(), "source_catalogue_revision": revision,
        "postgresql": server, "pgvector": vector, "catalogue": tables,
    }
    output = ROOT / "output" / "staging" / name / "catalogue.json"
    output.parent.mkdir(parents=True, exist_ok=False)
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return output


def read_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("format") != 1 or not STAGING_NAME.fullmatch(manifest.get("database", "")):
        raise ValueError("Invalid staging catalogue manifest.")
    return manifest


def verify_snapshot(path: Path) -> dict:
    manifest = read_manifest(path)
    with psycopg.connect(staging_url(manifest["database"]), connect_timeout=5) as staged:
        staged.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for table, _, ordering in CATALOGUE:
            digest = hashlib.sha256()
            name = sql.Identifier(table)
            query = sql.SQL("COPY (SELECT * FROM public.{} ORDER BY {}) TO STDOUT").format(name, sql.SQL(ordering))
            with staged.cursor().copy(query) as reader:
                for block in reader:
                    digest.update(block)
            count = staged.execute(sql.SQL("SELECT count(*) FROM public.{}").format(name)).fetchone()[0]
            if manifest["catalogue"][table] != {"rows": count, "sha256": digest.hexdigest()}:
                raise ValueError(f"The staging snapshot no longer matches its manifest for {table}.")
    return manifest


def serve(path: Path, port: int) -> None:
    import uvicorn

    manifest = read_manifest(path)
    _, qwen_url = local_settings()
    os.environ.update(
        TAX_AI_DOTENV="0", TAX_AI_DATABASE_URL=staging_url(manifest["database"]),
        EMBEDDING_PROVIDER="qwen3", QWEN_EMBEDDING_URL=qwen_url, LLM_PROVIDER="none",
        ASR_PROVIDER="none", TTS_PROVIDER="browser", TAX_AI_CONVERSATION_PILOT_PERCENT="5",
    )
    from app import main

    main.CONVERSATION_PILOT_STOP = path.resolve().parent / ".conversation-pilot-off"
    uvicorn.run(main.app, host="127.0.0.1", port=port)


def validate(path: Path) -> int:
    manifest = read_manifest(path)
    env = {**os.environ, "YOSR_STAGING_MANIFEST": str(path.resolve()),
           "YOSR_TEST_POSTGRES_URL": staging_url(manifest["database"])}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "tests/test_staging_catalogue.py", "tests/test_postgres.py"],
        cwd=ROOT, env=env, check=False,
    ).returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare")
    preview = commands.add_parser("serve")
    preview.add_argument("manifest", type=Path)
    preview.add_argument("--port", type=int, default=8004)
    checks = commands.add_parser("validate")
    checks.add_argument("manifest", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare())
    elif args.command == "serve":
        serve(args.manifest, args.port)
    else:
        raise SystemExit(validate(args.manifest))
