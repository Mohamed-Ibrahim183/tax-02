"""PostgreSQL connection and transactions for the shared Yosr store."""

from contextlib import contextmanager
from pathlib import Path


class PostgresConnection:
    def __init__(self, url: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self.connection = psycopg.connect(url, autocommit=True, row_factory=dict_row, connect_timeout=5)
        schema = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
        with self.write():
            self.execute(schema.read_text(encoding="utf-8"))

    def execute(self, statement, params=None):
        return self.connection.execute(statement.replace("?", "%s"), params)

    def executemany(self, statement, params):
        with self.connection.cursor() as cursor:
            cursor.executemany(statement.replace("?", "%s"), params)

    @contextmanager
    def write(self):
        with self.connection.transaction():
            # Serialize the store's multi-statement mutations across app processes.
            self.connection.execute("SELECT pg_advisory_xact_lock(1498567506)")
            yield

    @contextmanager
    def snapshot(self):
        with self.connection.transaction():
            self.connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()
