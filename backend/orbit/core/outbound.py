"""Requests to addresses that came from a user: calendars, push services, an AI endpoint of their own.

Such an address must not lead into the server's own network. Checking it beforehand is not enough, because a name can
resolve to something else a moment later. So the connection itself looks the name up once, checks everything it got and
connects to exactly that. One deadline covers the whole request: a server that sends a byte now and then never runs into
the usual timeouts and would hold a thread for as long as it likes.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Iterable
from functools import lru_cache
from ssl import SSLContext
from urllib.request import getproxies

import httpcore
import httpx

from .config import settings

LOCAL = ("localhost", "127.0.0.1", "::1")
_TESTED = ("localhost", "127.0.0.1")  # where tests run the servers they talk to
_UNICAST = ipaddress.ip_network("2000::/3")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


class NotPublic(Exception):
    """The address belongs to the server's own network."""


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.partition("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        # Some IPv6 addresses only wrap an IPv4 one, and what counts is where that leads.
        teredo = ip.teredo[1] if ip.teredo else None
        if inner := ip.ipv4_mapped or ip.sixtofour or teredo:
            return is_public(str(inner))
        if ip in _NAT64:
            return is_public(str(ipaddress.IPv4Address(int(ip) & 0xFFFF_FFFF)))
        if ip not in _UNICAST:
            return False
    return ip.is_global and not ip.is_multicast


def is_tested(host: str | None) -> bool:
    return settings().env == "test" and host in _TESTED


def resolve(host: str, port: int) -> list[str]:
    """Addresses of a public host. Raises `NotPublic`, or `OSError` when the name leads nowhere."""
    found = [str(info[4][0]) for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    if is_tested(host):
        return found
    if not all(is_public(x) for x in found):
        raise NotPublic(host)
    return list(dict.fromkeys(found))


def client(seconds: float) -> httpx.Client:
    """For one request including its redirects, which the caller follows by hand. `seconds` is for all of it together."""
    timeout = httpx.Timeout(seconds, connect=min(seconds, 8))
    if getproxies().keys() & {"http", "https", "all"}:
        # The administrator lets a proxy decide what may be reached; a connection past it would fail.
        return httpx.Client(timeout=timeout, follow_redirects=False, event_hooks={"request": [_check_request]})
    return httpx.Client(timeout=timeout, follow_redirects=False, transport=_Transport(time.monotonic() + seconds))


def _check_request(request: httpx.Request) -> None:
    try:
        resolve(request.url.host, request.url.port or 443)
    except OSError as exc:
        raise httpx.ConnectError(str(exc), request=request) from exc


@lru_cache(maxsize=1)
def _tls() -> SSLContext:
    return httpx.create_ssl_context()


class _Transport(httpx.HTTPTransport):
    def __init__(self, end: float):
        super().__init__(verify=_tls())
        self._pool = httpcore.ConnectionPool(ssl_context=_tls(), network_backend=_Backend(end))


class _Backend(httpcore.NetworkBackend):
    def __init__(self, end: float):
        self._end, self._inner = end, httpcore.SyncBackend()

    def connect_tcp(
        self, host: str, port: int, timeout: float | None = None, local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.NetworkStream:  # fmt: skip
        try:
            addresses = resolve(host, port)
        except OSError as exc:
            raise httpcore.ConnectError(str(exc)) from exc
        failure: Exception = httpcore.ConnectError("no address")
        for address in addresses:
            try:
                stream = self._inner.connect_tcp(address, port, _left(self._end, timeout), local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                failure = exc
            else:
                return _Stream(stream, self._end)
        raise failure


class _Stream(httpcore.NetworkStream):
    def __init__(self, inner: httpcore.NetworkStream, end: float):
        self._inner, self._end = inner, end

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return self._inner.read(max_bytes, _left(self._end, timeout))

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self._inner.write(buffer, _left(self._end, timeout))

    def close(self) -> None:
        self._inner.close()

    def start_tls(
        self, ssl_context: SSLContext, server_hostname: str | None = None, timeout: float | None = None
    ) -> httpcore.NetworkStream:
        return _Stream(self._inner.start_tls(ssl_context, server_hostname, _left(self._end, timeout)), self._end)

    def get_extra_info(self, info: str) -> object:
        return self._inner.get_extra_info(info)


def _left(end: float, timeout: float | None) -> float:
    left = end - time.monotonic()
    if left <= 0:
        raise httpcore.ReadTimeout("deadline")
    return left if timeout is None else min(left, timeout)
