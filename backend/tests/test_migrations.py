"""The database that a server migrates to is the one the models describe."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import BASE, TEST_DB
from sqlalchemy import create_engine, inspect, text

from orbit.core.db import Base

ROOT = Path(__file__).resolve().parents[1]


def test_migrations_and_models_agree():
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

    try:
        alembic("upgrade", "head")
        with db.connect() as c:
            assert compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata) == []
        alembic("downgrade", "base")
        assert inspect(db).get_table_names() == ["alembic_version"]
    finally:
        db.dispose()
        with admin.connect() as c:
            c.execute(text(f'drop database if exists "{name}" with (force)'))
        admin.dispose()
