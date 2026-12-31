from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.accounts.service import resolve_session

from .changes import made_by
from .db import get_db, one_at_a_time
from .errors import OrbitError

COOKIE = "orbit_session"
# A random name that every open window gives itself, so that it is not told about its own changes.
CLIENT = "x-orbit-client"

Db = Annotated[Session, Depends(get_db)]


def current(request: Request, db: Db) -> tuple[User, LoginSession]:
    token = request.cookies.get(COOKIE)
    found = resolve_session(db, token) if token else None
    if found is None:
        raise OrbitError("unauthenticated", status=401)
    made_by(db, found[0].id, request.headers.get(CLIENT, "")[:40])
    return found


def current_user(found: Annotated[tuple[User, LoginSession], Depends(current)]) -> User:
    return found[0]


Me = Annotated[User, Depends(current_user)]


def current_user_in_turn(user: Me, db: Db) -> User:
    one_at_a_time(db, user.id)
    return user


# For changes that depend on the state they find: finishing, applying, undoing, starting the clock.
Turn = Annotated[User, Depends(current_user_in_turn)]
Auth = Annotated[tuple[User, LoginSession], Depends(current)]
