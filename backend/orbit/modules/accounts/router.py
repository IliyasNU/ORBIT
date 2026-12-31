from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, StringConstraints, ValidationError
from sqlalchemy import delete, select

from orbit.core.config import settings
from orbit.core.deps import COOKIE, Auth, Db, Me
from orbit.core.errors import Conflict, NotFound, OrbitError
from orbit.core.security import RateLimiter, encrypt, hash_password, new_token, verify_password

from . import service, two_factor
from .models import LoginSession, User
from .preferences import Preferences

router = APIRouter(prefix="/api", tags=["accounts"])
_by_ip = RateLimiter(limit=30, window_s=300)
# Counted for the account and the address together, so that a stranger who guesses cannot lock out the owner.
_by_email = RateLimiter(limit=8, window_s=300)
# Six digits can be guessed from many addresses at once, so these are counted for the account. Only who knows the password gets here.
_by_code = RateLimiter(limit=10, window_s=900)


# Self-hosted instances often use local domains, which strict validators reject.
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")]


class SetupState(BaseModel):
    signup: bool
    first_run: bool


class Credentials(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=200)
    # The second step, for accounts that ask for it: the answer to the error `code_needed`.
    code: str | None = Field(None, max_length=40)


class Registration(BaseModel):
    email: Email
    password: str = Field(min_length=8, max_length=200)
    name: str = Field("", max_length=120)
    locale: str | None = None
    timezone: str | None = None


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    preferences: Preferences
    has_llm_key: bool
    two_factor: bool
    recovery_codes_left: int
    away_since: datetime | None
    created_at: datetime


class ProfilePatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    # Write-only. An empty string removes the stored key.
    llm_api_key: str | None = Field(None, max_length=500)


class PasswordChange(BaseModel):
    current: str
    new: str = Field(min_length=8, max_length=200)


class PasswordCheck(BaseModel):
    password: str = Field(max_length=200)


class TwoFactorSecret(BaseModel):
    secret: str
    uri: str


class TwoFactorCode(BaseModel):
    code: str = Field(max_length=40)


class TwoFactorEnd(PasswordCheck, TwoFactorCode):
    pass


class RecoveryCodes(BaseModel):
    codes: list[str]


class SessionOut(BaseModel):
    id: uuid.UUID
    user_agent: str
    created_at: datetime
    last_used_at: datetime
    current: bool


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        preferences=service.prefs(user),
        has_llm_key=bool(user.llm_api_key_enc),
        two_factor=user.totp_since is not None,
        recovery_codes_left=len(user.recovery_codes),
        away_since=user.away_since,
        created_at=user.created_at,
    )


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings().session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings().cookie_secure,
        path="/",
    )


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


@router.get("/setup")
def setup_state(db: Db) -> SetupState:
    first = db.scalar(select(User.id).limit(1)) is None
    return SetupState(signup=service.signup_allowed(db), first_run=first)


@router.post("/auth/register", status_code=201)
def register(body: Registration, request: Request, response: Response, db: Db) -> UserOut:
    _by_ip.check(f"reg:{_ip(request)}")
    prefs: dict[str, Any] = {}
    if body.locale in ("ru", "en"):
        prefs["locale"] = body.locale
    if body.timezone:
        prefs["timezone"] = body.timezone
    try:
        user = service.register(db, email=body.email, password=body.password, name=body.name, prefs=prefs)
    except ValidationError:
        prefs.pop("timezone", None)
        user = service.register(db, email=body.email, password=body.password, name=body.name, prefs=prefs)
    token = service.start_session(db, user, request.headers.get("user-agent", ""))
    db.commit()
    set_cookie(response, token)
    return user_out(user)


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response, db: Db) -> UserOut:
    key = f"{body.email.lower()} {_ip(request)}"
    _by_ip.check(f"login:{_ip(request)}")
    _by_email.check(key)
    user = service.authenticate(db, body.email, body.password)
    if user.totp_since:
        if not body.code:
            raise OrbitError("code_needed", status=401)
        _by_code.check(str(user.id))
        if not two_factor.check(db, user, body.code):
            raise OrbitError("bad_code", status=401)
        _by_code.reset(str(user.id))
    _by_email.reset(key)
    token = service.start_session(db, user, request.headers.get("user-agent", ""))
    db.commit()
    set_cookie(response, token)
    return user_out(user)


@router.post("/auth/logout", status_code=204)
def logout(auth: Auth, response: Response, db: Db) -> None:
    db.delete(auth[1])
    db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
def me(user: Me) -> UserOut:
    return user_out(user)


@router.patch("/me")
def patch_me(body: ProfilePatch, user: Me, db: Db) -> UserOut:
    if body.name is not None:
        user.name = body.name.strip()
    if body.llm_api_key is not None:
        user.llm_api_key_enc = encrypt(body.llm_api_key.strip()) if body.llm_api_key.strip() else None
    db.commit()
    return user_out(user)


@router.patch("/me/preferences")
def patch_preferences(body: dict[str, Any], user: Me, db: Db) -> Preferences:
    """Partial update: send only the keys that change, nested as in the full document."""
    try:
        result = service.update_prefs(user, body)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise OrbitError(
            "invalid_preferences", status=422, field=".".join(map(str, first["loc"])), message=first["msg"]
        ) from exc
    db.commit()
    return result


@router.post("/me/password", status_code=204)
def change_password(body: PasswordChange, auth: Auth, db: Db) -> None:
    user, session = auth
    _confirm_password(user, body.current)
    user.password_hash = hash_password(body.new)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id, LoginSession.id != session.id))
    db.commit()


def _confirm_password(user: User, password: str) -> None:
    _by_email.check(f"pw:{user.id}")
    if not verify_password(password, user.password_hash):
        raise OrbitError("bad_credentials", status=400)


@router.post("/me/two-factor")
def begin_two_factor(body: PasswordCheck, user: Me, db: Db) -> TwoFactorSecret:
    """A secret for the authenticator app. Nothing changes until `confirm` gets a code from it."""
    _confirm_password(user, body.password)
    if user.totp_since:
        raise Conflict("two_factor_on")
    secret, uri = two_factor.begin(user)
    db.commit()
    return TwoFactorSecret(secret=secret, uri=uri)


@router.post("/me/two-factor/confirm")
def confirm_two_factor(body: TwoFactorCode, user: Me, db: Db) -> RecoveryCodes:
    _by_code.check(str(user.id))
    codes = two_factor.confirm(db, user, body.code)
    if codes is None:
        raise OrbitError("bad_code", status=400)
    db.commit()
    return RecoveryCodes(codes=codes)


@router.post("/me/two-factor/off", status_code=204)
def end_two_factor(body: TwoFactorEnd, user: Me, db: Db) -> None:
    """Takes the password and a code, so that a window left open is not enough."""
    _confirm_password(user, body.password)
    _by_code.check(str(user.id))
    if user.totp_since and not two_factor.check(db, user, body.code):
        raise OrbitError("bad_code", status=400)
    two_factor.switch_off(user)
    db.commit()


@router.get("/me/sessions")
def sessions(auth: Auth, db: Db) -> list[SessionOut]:
    user, session = auth
    rows = db.scalars(
        select(LoginSession).where(LoginSession.user_id == user.id).order_by(LoginSession.last_used_at.desc())
    )
    return [
        SessionOut(
            id=s.id,
            user_agent=s.user_agent,
            created_at=s.created_at,
            last_used_at=s.last_used_at,
            current=s.id == session.id,
        )
        for s in rows
    ]


@router.delete("/me/sessions/{session_id}", status_code=204)
def revoke_session(session_id: uuid.UUID, user: Me, db: Db) -> None:
    row = db.get(LoginSession, session_id)
    if row is None or row.user_id != user.id:
        raise NotFound("session")
    db.delete(row)
    db.commit()


@router.post("/me/calendar-token")
def rotate_calendar_token(user: Me, db: Db) -> dict[str, str]:
    """Create or rotate the private address of the read-only calendar feed."""
    user.calendar_token = new_token(24)
    db.commit()
    return {"url": f"{settings().public_url}/api/feed/{user.calendar_token}.ics"}


@router.get("/me/calendar-token")
def calendar_token(user: Me) -> dict[str, str | None]:
    return {"url": f"{settings().public_url}/api/feed/{user.calendar_token}.ics" if user.calendar_token else None}


@router.delete("/me/calendar-token", status_code=204)
def revoke_calendar_token(user: Me, db: Db) -> None:
    user.calendar_token = None
    db.commit()


class AccountDeletion(BaseModel):
    password: str


@router.post("/me/delete", status_code=204)
def delete_account(body: AccountDeletion, user: Me, response: Response, db: Db) -> None:
    _confirm_password(user, body.password)
    from orbit.modules.files.service import purge_user_files

    purge_user_files(db, user.id)
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
