"""Postgres: connecting and applying the numbered migrations in `migrations/`."""

import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

Db = psycopg.Connection[DictRow]

MIGRATIONS = Path(__file__).resolve().parents[3] / "migrations"
DEFAULT_URL = "postgresql://record_access:record_access@localhost:5432/record_access"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def connect(url: str | None = None) -> Db:
    conn = psycopg.connect(url or database_url(), autocommit=True)
    # Rows as dicts; psycopg's types can't follow the factory set after connecting.
    conn.row_factory = dict_row  # type: ignore[assignment]
    return cast(Db, conn)


def open_pool(url: str) -> "ConnectionPool[Any]":
    """The app's connections to `url`: rows as dicts, each statement its own transaction."""
    return ConnectionPool(
        url, kwargs={"autocommit": True, "row_factory": dict_row}, min_size=1, max_size=8, open=True
    )


@contextmanager
def transaction(db: Db) -> Generator[Db]:
    with db.transaction():
        yield db


def migrate(db: Db) -> list[str]:
    """Applies every migration not yet applied, in order; returns their names."""
    db.execute(
        "create table if not exists schema_migrations"
        " (name text primary key, applied_at timestamptz not null default now())"
    )
    done = {row["name"] for row in db.execute("select name from schema_migrations").fetchall()}
    applied: list[str] = []
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name in done:
            continue
        with transaction(db):
            db.execute(path.read_text())  # type: ignore[arg-type]  # our own migration files
            db.execute("insert into schema_migrations (name) values (%s)", (path.name,))
        applied.append(path.name)
    return applied
