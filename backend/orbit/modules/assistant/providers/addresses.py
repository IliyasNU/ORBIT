"""Which addresses the server may contact on behalf of a user.

* The administrator's own `ORBIT_LLM_BASE_URL` may point anywhere, typically to a model on the same machine.
* An address typed by a user could be used to reach services inside the server's network. It is therefore accepted only
  when it is on the administrator's server as well, or when it is public and uses https. Outside of production, plain
  http to this machine is allowed too, so that a local model can be tried out without touching the environment.

Requiring https also closes the gap between checking a name and connecting to it: a name that later resolves to an
internal service cannot present a certificate for itself.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import SplitResult, urlsplit

from orbit.core.config import settings
from orbit.core.errors import OrbitError

LOCAL = ("localhost", "127.0.0.1", "::1")


class AddressNotAllowed(OrbitError):
    status = 422
    code = "ai_address_not_allowed"


def clean(url: str) -> str:
    """Normalise a base address; people paste them with a trailing slash or with the full method path."""
    url = url.strip().rstrip("/")
    for suffix in ("/chat/completions", "/v1/messages", "/messages"):
        url = url.removesuffix(suffix)
    return url


def _split(url: str) -> SplitResult:
    try:
        parts = urlsplit(url)
        _ = parts.port
    except ValueError as exc:
        raise AddressNotAllowed() from exc
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise AddressNotAllowed()
    return parts


def check(url: str, *, trusted: bool) -> None:
    """Raise unless a request may be sent to this address. `trusted` means it comes from the server's environment."""
    parts = _split(url)
    if trusted:
        return
    own = settings().llm_base_url
    if own and _origin(_split(own)) == _origin(parts):
        return
    if parts.hostname in LOCAL and settings().env != "production":
        return
    if parts.scheme != "https":
        raise AddressNotAllowed()
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise OrbitError("ai_unavailable", status=502) from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global or ip.is_multicast:
            raise AddressNotAllowed()


def _origin(parts: SplitResult) -> tuple[str, str | None, int]:
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)
