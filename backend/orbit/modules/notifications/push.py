"""Web Push: the server's VAPID key, browser subscriptions and encrypted delivery."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from orbit.core import clock, outbound
from orbit.core.config import settings
from orbit.core.errors import OrbitError
from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.accounts.service import prefs as user_prefs

from .models import Notification, PushSubscription
from .schemas import PushKeys
from .service import LATE, LATE_DIGEST

log = logging.getLogger("orbit.push")

TIMEOUT = 10
MAX_SUBSCRIPTIONS = 20
GONE = (404, 410)
# How long a push service keeps a message for a device that is offline: a class that has begun is old news.
_TTL = {"event": 15 * 60, "block": 15 * 60, "digest": 6 * 3600}
_TTL_DEFAULT = 12 * 3600


# --- the server's identity -------------------------------------------------------------------------


def public_key() -> str:
    point = _vapid(settings().data_dir / "vapid.pem").public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(point).rstrip(b"=").decode()


@lru_cache(maxsize=4)
def _vapid(path: Path) -> Vapid:
    """The key pair is generated once: subscriptions are bound to it and would stop working with another one."""
    if not path.exists():
        fresh = Vapid()
        fresh.generate_keys()
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:  # another process was faster
            pass
        else:
            with os.fdopen(fd, "wb") as fh:
                fh.write(fresh.private_pem())
            return fresh
    for _ in range(20):
        content = path.read_bytes()
        if content.rstrip().endswith(b"-----"):
            break
        time.sleep(0.05)  # the other process is still writing
    return Vapid.from_pem(content)


def _subject() -> str:
    """Contact address that push services require in the signature."""
    subject, site = settings().vapid_subject.strip(), urlsplit(settings().public_url)
    if subject:
        return subject if subject.startswith(("mailto:", "https:")) else f"mailto:{subject}"
    if site.scheme == "https" and site.hostname:
        return f"https://{site.hostname}"
    return "mailto:admin@localhost"


# --- subscriptions ---------------------------------------------------------------------------------


def check_endpoint(url: str) -> None:
    """The address comes from a client, so it must never lead into the server's own network."""
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError as exc:
        raise OrbitError("invalid_push_endpoint", status=422) from exc
    if outbound.is_tested(parts.hostname):
        return
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise OrbitError("invalid_push_endpoint", status=422)
    try:
        outbound.resolve(parts.hostname, port)
    except outbound.NotPublic as exc:
        raise OrbitError("invalid_push_endpoint", status=422) from exc
    except OSError as exc:
        raise OrbitError("push_unreachable", status=422) from exc


def _check_keys(keys: PushKeys) -> None:
    try:
        point = base64.urlsafe_b64decode(keys.p256dh + "=" * (-len(keys.p256dh) % 4))
        secret = base64.urlsafe_b64decode(keys.auth + "=" * (-len(keys.auth) % 4))
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    except (ValueError, binascii.Error) as exc:
        raise OrbitError("invalid_push_keys", status=422) from exc
    if len(secret) != 16:
        raise OrbitError("invalid_push_keys", status=422)


def subscribe(db: Session, session: LoginSession, endpoint: str, keys: PushKeys, user_agent: str) -> None:
    check_endpoint(endpoint)
    _check_keys(keys)
    values = {"user_id": session.user_id, "session_id": session.id, "p256dh": keys.p256dh, "auth": keys.auth, "user_agent": user_agent[:300]}
    # A browser has one subscription per site; whoever signed in last on that device receives it.
    db.execute(
        insert(PushSubscription)
        .values(id=uuid.uuid4(), endpoint=endpoint, **values)
        .on_conflict_do_update(index_elements=["endpoint"], set_={**values, "updated_at": func.now()})
    )
    rows = select(PushSubscription.id).where(PushSubscription.user_id == session.user_id)
    surplus = db.scalars(rows.order_by(PushSubscription.updated_at.desc(), PushSubscription.id).offset(MAX_SUBSCRIPTIONS)).all()
    if surplus:
        db.execute(delete(PushSubscription).where(PushSubscription.id.in_(surplus)))


def unsubscribe(db: Session, user: User, endpoint: str) -> None:
    db.execute(
        delete(PushSubscription).where(PushSubscription.user_id == user.id, PushSubscription.endpoint == endpoint)
    )


def subscriptions(db: Session, user: User) -> list[PushSubscription]:
    return list(db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)))


# --- delivery --------------------------------------------------------------------------------------


@dataclass(slots=True)
class Outcome:
    sent: int = 0
    failed: int = 0
    removed: int = 0


class _Http:
    """The one method of a session that the library uses. Redirects are not followed and answers are not read."""

    def post(self, url: str, data: bytes | None = None, headers: Any = None, timeout: float = TIMEOUT) -> Any:
        with outbound.client(timeout) as http, http.stream("POST", url, content=data, headers=headers) as r:
            return SimpleNamespace(status_code=r.status_code, reason=r.reason_phrase, text="", headers=r.headers)


def send(db: Session, targets: Sequence[PushSubscription], payload: dict[str, str], ttl: int = _TTL_DEFAULT) -> Outcome:
    """Encrypt and send one message to every device; subscriptions that no longer exist are removed."""
    out = Outcome()
    key = _vapid(settings().data_dir / "vapid.pem")
    http = _Http()
    for sub in list(targets):
        try:
            check_endpoint(sub.endpoint)
            webpush(
                {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=key,
                vapid_claims={"sub": _subject()},
                ttl=ttl,
                timeout=TIMEOUT,
                requests_session=http,  # type: ignore[arg-type]
            )
            out.sent += 1
        except WebPushException as exc:
            if exc.status_code in GONE:
                db.delete(sub)
                out.removed += 1
            else:
                out.failed += 1
                log.warning("push refused with status %s", exc.status_code)
        except (httpx.HTTPError, httpx.InvalidURL, outbound.NotPublic, OrbitError) as exc:
            out.failed += 1
            log.warning("push not delivered: %s", type(exc).__name__)
    db.flush()
    return out


def message(kind: str, title: str, body: str, link: str, tag: str) -> dict[str, str]:
    """Push services accept about 4 KB after encryption, so long texts are cut."""
    return {"title": title[:200], "body": body[:600], "link": link, "tag": tag, "kind": kind}


def deliver(db: Session, user: User, now: datetime | None = None) -> int:
    """Push what has been delivered to the list but not to the user's devices yet. Returns the number of messages."""
    now = now or clock.now()
    prefs = user_prefs(user).notifications
    if not (prefs.enabled and prefs.push):
        return 0
    rows = [
        n
        for n in db.scalars(
            select(Notification)
            .where(
                Notification.user_id == user.id, Notification.pushed_at.is_(None), Notification.read_at.is_(None),
                Notification.deliver_at <= now, Notification.deliver_at > now - LATE_DIGEST - LATE,
            )
            .order_by(Notification.deliver_at)
        )
        if n.deliver_at > now - (LATE_DIGEST if n.kind == "digest" else timedelta()) - LATE
    ]  # fmt: skip
    targets = subscriptions(db, user) if rows else []
    if not targets:
        return 0
    delivered = 0
    for n in rows:
        out = send(db, targets, message(n.kind, n.title, n.body, n.link, n.dedupe_key), _TTL.get(n.kind, _TTL_DEFAULT))
        # A temporary failure everywhere is retried on the next tick while the message is still fresh.
        if out.sent or not out.failed:
            n.pushed_at = now
            delivered += bool(out.sent)
        if out.removed:
            targets = subscriptions(db, user)
    db.flush()
    return delivered
