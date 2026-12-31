"""Keeps every open window up to date: a browser, a phone and the program show the same workspace at the same time."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from orbit.core import changes
from orbit.core.db import SessionLocal
from orbit.core.deps import COOKIE
from orbit.core.errors import OrbitError
from orbit.core.security import Slots
from orbit.modules.accounts.service import resolve_session

router = APIRouter(prefix="/api", tags=["live"])

# A sign of life for proxies that close quiet connections, and the moment to look whether the session still exists.
PING_S = 25
_windows = Slots(limit=24)


class EventStream(StreamingResponse):
    media_type = "text/event-stream"


def _who(token: str | None) -> uuid.UUID | None:
    with SessionLocal() as db:
        found = resolve_session(db, token) if token else None
        return found[0].id if found else None


@router.get("/live", response_class=EventStream)
async def follow_changes(request: Request) -> EventStream:
    """Names of the tables that have changed, as server-sent events: `hello` once the connection hears everything,
    then `change` with `tables` (`*`: anything) and `client`, the window that made the change.

    Unlike other endpoints it is asynchronous and takes no `Db`: it stays open for hours and would hold a thread and a
    database connection for as long.
    """
    token = request.cookies.get(COOKIE)
    user_id = await run_in_threadpool(_who, token)
    if user_id is None:
        raise OrbitError("unauthenticated", status=401)
    return EventStream(_follow(user_id, token), headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


async def _follow(user_id: uuid.UUID, token: str | None) -> AsyncIterator[str]:
    with _windows.take(str(user_id)) as free:
        if not free:
            yield "retry: 60000\n\n"
            return
        loop = asyncio.get_running_loop()
        news = asyncio.Event()
        waiting: dict[str, set[str]] = {}

        def note(change: changes.Change) -> None:
            waiting.setdefault(change.client, set()).update(change.tables)
            news.set()

        def heard(change: changes.Change) -> None:
            if change.concerns(user_id) and not loop.is_closed():
                loop.call_soon_threadsafe(note, change)

        stop = changes.subscribe(heard)
        try:
            await run_in_threadpool(changes.listening)
            yield _event("hello", {})
            while True:
                try:
                    await asyncio.wait_for(news.wait(), PING_S)
                except TimeoutError:
                    yield ": still here\n\n"
                news.clear()
                ready = dict(waiting)
                waiting.clear()
                for client, tables in ready.items():
                    yield _event("change", {"tables": sorted(tables), "client": client})
                # Signed out somewhere else: the browser asks again and is refused.
                if (not ready or "login_sessions" in set().union(*ready.values())) and (
                    await run_in_threadpool(_who, token) != user_id
                ):
                    return
        finally:
            stop()


def _event(name: str, data: dict) -> str:
    return f"retry: 3000\nevent: {name}\ndata: {json.dumps(data)}\n\n"
