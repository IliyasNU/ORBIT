from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path

worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
suffix = os.environ.get("ORBIT_TEST_SUFFIX", "")
TEST_DB = f"orbit_test_{suffix}{worker}"
BASE = os.environ.get("ORBIT_TEST_SERVER", "postgresql+psycopg://orbit:orbit@localhost:5432")
os.environ.update(
    ORBIT_ENV="test",
    ORBIT_DATABASE_URL=f"{BASE}/{TEST_DB}",
    ORBIT_DATA_DIR=tempfile.mkdtemp(prefix="orbit-test-"),
    ORBIT_SIGNUP="open",
    ORBIT_SECRET_KEY="test-secret",
    ORBIT_LLM_PROVIDER="",
)

# Tests talk to servers on this machine only, never through a proxy.
for name in [k for k in os.environ if k.lower() in ("http_proxy", "https_proxy", "all_proxy")]:
    del os.environ[name]

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

from orbit.core import clock, security
from orbit.core.db import Base, SessionLocal, engine
from orbit.main import app
from orbit.modules import models  # noqa: F401
from orbit.modules.accounts import router as accounts_router

# Real password hashing is slow on purpose; tests only need it to work.
security._hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
# Monday 08:00 in Almaty, first teaching week of the sample semester.
NOW = "2027-01-18T08:00:00+05:00"


def _drop(c) -> None:
    try:
        c.execute(text(f'drop database if exists "{TEST_DB}" with (force)'))
    except ProgrammingError:
        # The server is vacuuming the database. "Force" may not stop that, while the plain command waits for it.
        c.execute(text(f'drop database if exists "{TEST_DB}"'))


@pytest.fixture(scope="session", autouse=True)
def _database():
    admin = create_engine(f"{BASE}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        _drop(c)
        c.execute(text(f'create database "{TEST_DB}"'))
        c.execute(text(f'alter database "{TEST_DB}" set synchronous_commit = off'))
    Base.metadata.create_all(engine)
    yield
    engine.dispose()
    with admin.connect() as c:
        _drop(c)
    admin.dispose()


@pytest.fixture(autouse=True)
def _clean():
    yield
    with engine.begin() as c:
        # Nearly everything goes with its owner. Deleting a handful of rows is many times faster than truncating forty tables.
        c.execute(text("delete from users"))
        for table in reversed(Base.metadata.sorted_tables):
            c.execute(table.delete())
    for limiter in (accounts_router._by_ip, accounts_router._by_email, accounts_router._by_code):
        limiter._hits.clear()


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


class Api(TestClient):
    """TestClient that fails loudly on unexpected errors and can move time."""

    def at(self, iso: str) -> Api:
        self.headers["X-Orbit-Now"] = iso
        return self

    def ok(self, method: str, url: str, **kw):
        r = self.request(method, url, **kw)
        assert r.status_code < 400, f"{method} {url} → {r.status_code}: {r.text[:800]}"
        return r.json() if r.content else None

    def get_(self, url, **kw):
        return self.ok("GET", url, **kw)

    def post_(self, url, json=None, **kw):
        return self.ok("POST", url, json=json, **kw)

    def patch_(self, url, json=None, **kw):
        return self.ok("PATCH", url, json=json, **kw)

    def put_(self, url, json=None, **kw):
        return self.ok("PUT", url, json=json, **kw)

    def delete_(self, url, **kw):
        return self.ok("DELETE", url, **kw)


def signup(email: str, *, now: str = NOW, locale: str = "ru") -> Api:
    api = Api(app).at(now)
    api.post_("/api/auth/register", {
        "email": email, "password": "correct horse battery", "name": "Айдана",
        "locale": locale, "timezone": "Asia/Almaty",
    })  # fmt: skip
    return api


@pytest.fixture
def api() -> Api:
    """A signed-in client whose clock stands at NOW."""
    return signup("aidana@example.com")


@pytest.fixture
def stranger() -> Api:
    """A second account, for isolation checks."""
    return signup("other@example.com")


@pytest.fixture
def frozen():
    token = clock.set_now(datetime.fromisoformat(NOW))
    yield datetime.fromisoformat(NOW)
    clock.reset_now(token)
