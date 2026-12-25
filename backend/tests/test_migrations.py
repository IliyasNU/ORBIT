"""The database that a server migrates to is the one the models describe, whenever that server was installed."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import BASE, TEST_DB
from sqlalchemy import Connection, MetaData, Table, create_engine, inspect, text

from orbit.core.db import Base

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def empty():
    """A database without tables, and the command that a server runs on it when it starts."""
    name = f"{TEST_DB}_migrated"
    admin = create_engine(f"{BASE}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'drop database if exists "{name}" with (force)'))
        c.execute(text(f'create database "{name}"'))
    db = create_engine(f"{BASE}/{name}")

    def alembic(*args: str) -> None:
        run = subprocess.run(
            [sys.executable, "-m", "alembic", *args], cwd=ROOT, env={**os.environ, "ORBIT_DATABASE_URL": f"{BASE}/{name}"},
            capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        assert run.returncode == 0, run.stderr

    yield db, alembic
    db.dispose()
    with admin.connect() as c:
        c.execute(text(f'drop database if exists "{name}" with (force)'))
    admin.dispose()


def add(c: Connection, table: str, **values) -> uuid.UUID:
    """A row with something harmless in every column that has to have a value."""
    t = Table(table, MetaData(), autoload_with=c, resolve_fks=False)
    plain = {str: "", int: 0, float: 0.0, bool: False, object: {}, list: [], datetime: datetime(2027, 1, 18, tzinfo=UTC), uuid.UUID: uuid.uuid4()}
    needed = {x.name: plain[x.type.python_type] for x in t.columns if not x.nullable and x.server_default is None and x.name not in values}
    row = needed | {"id": uuid.uuid4()} | values
    c.execute(t.insert().values(row))
    return row["id"]


def differences(db) -> list:
    with db.connect() as c:
        return compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata)


def test_migrations_and_models_agree(empty):
    db, alembic = empty
    alembic("upgrade", "head")
    assert differences(db) == []
    alembic("downgrade", "base")
    assert inspect(db).get_table_names() == ["alembic_version"]


def test_a_server_of_the_first_days_keeps_its_data(empty):
    db, alembic = empty
    alembic("upgrade", "0001")
    with db.begin() as c:
        anna, boris = add(c, "users", email="a@orbit.local"), add(c, "users", email="b@orbit.local")
        add(c, "login_sessions", user_id=anna, token_hash="old", last_used_at=datetime(2026, 12, 1, tzinfo=UTC))
        latest = add(c, "login_sessions", user_id=anna, token_hash="new", last_used_at=datetime(2026, 12, 24, tzinfo=UTC))
        phone = add(c, "push_subscriptions", user_id=anna, endpoint="https://push.example/1")
        add(c, "push_subscriptions", user_id=boris, endpoint="https://push.example/2")
        add(c, "courses", user_id=anna, title="Физика", term_id=None)
        add(c, "tasks", user_id=anna, title="Отчёт", kind="task", status="todo")
        event = add(c, "events", user_id=anna, title="Лекция", rrule="FREQ=WEEKLY")
        add(c, "event_exceptions", user_id=anna, event_id=event)
    alembic("upgrade", "head")
    assert differences(db) == []
    with db.connect() as c:
        assert c.execute(text('select title, short_name from courses')).all() == [("Физика", "")]
        assert c.execute(text('select title, "window" from tasks')).all() == [("Отчёт", "any")]
        assert c.execute(text("select notes from event_exceptions")).all() == [(None,)]
        assert c.execute(text("select id, session_id from push_subscriptions")).all() == [(phone, latest)]
    # One that was installed later that day has the columns, and only its note of the version is older.
    alembic("stamp", "0001")
    alembic("upgrade", "head")
    assert differences(db) == []
