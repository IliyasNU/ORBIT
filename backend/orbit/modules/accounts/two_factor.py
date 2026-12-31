"""The second step of signing in, for those who switch it on: a code of an authenticator app (RFC 6238) or a recovery code."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote, urlencode

from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.security import decrypt, encrypt, token_hash

from .models import User

STEP_S = 30
# Clocks differ, and somebody needs a moment to type: the code before and the one after count as well.
DRIFT = 1
RECOVERY_CODES = 10


def begin(user: User) -> tuple[str, str]:
    """A new secret, as text and as the address behind the QR code. It protects nothing until a code has shown that the app has it."""
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    user.totp_secret_enc = encrypt(secret)
    query = urlencode({"secret": secret, "issuer": "ORBIT"})
    return secret, f"otpauth://totp/{quote(f'ORBIT:{user.email}')}?{query}"


def confirm(db: Session, user: User, code: str) -> list[str] | None:
    """Switches it on and gives the recovery codes. They are shown this once, only their hashes stay."""
    _lock(db, user)
    if user.totp_since or not _app_code(user, _plain(code)):
        return None
    codes = [_recovery_code() for _ in range(RECOVERY_CODES)]
    user.recovery_codes = [token_hash(_plain(c)) for c in codes]
    user.totp_since = clock.now()
    return codes


def check(db: Session, user: User, code: str) -> bool:
    """Every code works once. The row stays locked until the commit, so that two requests cannot spend the same one."""
    _lock(db, user)
    code = _plain(code)
    if _app_code(user, code):
        return True
    hashed = token_hash(code)
    if hashed not in user.recovery_codes:
        return False
    user.recovery_codes = [c for c in user.recovery_codes if c != hashed]
    return True


def switch_off(user: User) -> None:
    user.totp_secret_enc = user.totp_since = user.totp_step = None
    user.recovery_codes = []


def _lock(db: Session, user: User) -> None:
    db.flush()
    db.refresh(user, with_for_update=True)


def _app_code(user: User, code: str) -> bool:
    secret = decrypt(user.totp_secret_enc)
    if not secret or len(code) != 6:
        return False
    now = int(clock.now().timestamp()) // STEP_S
    for step in range(now - DRIFT, now + DRIFT + 1):
        if hmac.compare_digest(at_step(secret, step).encode(), code.encode()) and step > (
            user.totp_step or 0
        ):
            user.totp_step = step
            return True
    return False


def at_step(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    start = digest[-1] & 0xF
    return f"{(struct.unpack_from('>I', digest, start)[0] & 0x7FFFFFFF) % 1_000_000:06}"


def _recovery_code() -> str:
    text = base64.b32encode(secrets.token_bytes(10)).decode().lower()
    return "-".join(text[i : i + 4] for i in range(0, 16, 4))


def _plain(code: str) -> str:
    return "".join(c for c in code.lower() if c.isalnum())
