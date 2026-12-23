from __future__ import annotations

from typing import Any


class OrbitError(Exception):
    status = 400
    code = "error"

    def __init__(self, code: str | None = None, *, status: int | None = None, **params: Any):
        self.code = code or self.code
        self.status = status or self.status
        self.params = params
        super().__init__(self.code)


class NotFound(OrbitError):
    status = 404

    def __init__(self, what: str = ""):
        super().__init__("not_found", what=what)


class Conflict(OrbitError):
    status = 409
    code = "conflict"


class Forbidden(OrbitError):
    status = 403
    code = "forbidden"
