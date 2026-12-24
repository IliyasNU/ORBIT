from __future__ import annotations

from datetime import timedelta

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.config import settings
from orbit.core.errors import Conflict, Forbidden, OrbitError
from orbit.core.security import hash_password, new_token, token_hash, verify_password

from .models import LoginSession, User
from .preferences import Preferences, deep_merge

AWAY_AFTER = timedelta(days=5)


def signup_allowed(db: Session) -> bool:
    mode = settings().signup
    if mode == "open":
        return True
    if mode == "closed":
        return False
    return db.scalar(select(func.count()).select_from(User)) == 0


def create_user(db: Session, *, email: str, password: str, name: str, prefs: dict | None = None) -> User:
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("email_taken")
    user = User(
        email=email,
        name=name.strip(),
        password_hash=hash_password(password),
        preferences=Preferences(**(prefs or {})).model_dump(mode="json"),
        last_active_at=clock.now(),
    )
    db.add(user)
    db.flush()
    return user


def register(db: Session, *, email: str, password: str, name: str, prefs: dict | None = None) -> User:
    # Two people signing up at the same moment would otherwise both be the first.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended("signup", 0))))
    if not signup_allowed(db):
        raise Forbidden("signup_closed")
    return create_user(db, email=email, password=password, name=name, prefs=prefs)


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not verify_password(password, user.password_hash if user else None) or user is None:
        raise OrbitError("bad_credentials", status=401)
    return user


def start_session(db: Session, user: User, user_agent: str) -> str:
    token = new_token()
    now = clock.now()
    db.add(
        LoginSession(
            user_id=user.id,
            token_hash=token_hash(token),
            user_agent=user_agent[:300],
            last_used_at=now,
            expires_at=now + timedelta(days=settings().session_days),
        )
    )
    return token


def resolve_session(db: Session, token: str) -> tuple[User, LoginSession] | None:
    row = db.execute(
        select(User, LoginSession)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(LoginSession.token_hash == token_hash(token))
    ).first()
    if row is None:
        return None
    user, session = row
    now = clock.now()
    if session.expires_at <= now:
        return None
    if now - session.last_used_at > timedelta(hours=12):
        session.last_used_at = now
        session.expires_at = now + timedelta(days=settings().session_days)
        db.commit()
    return user, session


def touch_activity(db: Session, user: User) -> None:
    """Called when the app is opened. A long gap opens the "welcome back" flow."""
    now = clock.now()
    last = user.last_active_at
    if last and now - last >= AWAY_AFTER and user.away_since is None:
        user.away_since = last
    user.last_active_at = now


def prefs(user: User) -> Preferences:
    """Stored preferences, tolerant to documents written by older versions."""
    try:
        return Preferences(**user.preferences)
    except ValidationError as exc:
        clean = dict(user.preferences)
        for err in exc.errors():
            node = clean
            for key in err["loc"][:-1]:
                node = node.get(key, {}) if isinstance(node, dict) else {}
            if isinstance(node, dict) and err["loc"]:
                node.pop(err["loc"][-1], None)
        try:
            return Preferences(**clean)
        except ValidationError:
            return Preferences()


def update_prefs(user: User, patch: dict) -> Preferences:
    merged = Preferences(**deep_merge(prefs(user).model_dump(mode="json"), patch))
    user.preferences = merged.model_dump(mode="json")
    return merged
