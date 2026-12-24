from __future__ import annotations

import importlib
import logging
import pkgutil
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import text
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

import orbit.modules as modules

from . import __version__
from .core import clock
from .core.config import settings
from .core.db import engine
from .core.errors import OrbitError
from .modules import models as _all_models  # noqa: F401  (foreign keys need every table to be known)
from .modules.files.service import UploadRoute

log = logging.getLogger("orbit")

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
    "font-src 'self' data:; connect-src 'self'; media-src 'self' https:; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'; worker-src 'self'"
)


# The largest request that is not an upload is a page with everything on it.
MAX_BODY = 8 * 1024 * 1024


class Guard:
    """Security headers, same-origin check for writes, limited request bodies, and a movable clock in test mode."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}

        if scope["method"] not in ("GET", "HEAD", "OPTIONS") and not _same_origin(headers):
            await _refuse("cross_origin", 403)(scope, receive, send)
            return
        # The framework reads a body to its end before it looks at who is asking.
        if not (headers.get("content-type", "").startswith("multipart/form-data") and UploadRoute.serves(scope["path"])):
            declared = headers.get("content-length", "")
            if declared.isdecimal() and int(declared) > MAX_BODY:
                await _refuse("request_too_large", 413)(scope, receive, send)
                return
            receive = _limited(receive)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"same-origin"),
                    (b"x-frame-options", b"DENY"),
                    (b"permissions-policy", b"camera=(), geolocation=(), microphone=()"),
                ]
                present = {k.lower() for k, _ in message["headers"]}
                if b"content-security-policy" not in present:
                    extra.append((b"content-security-policy", CSP.encode()))
                if scope["path"].startswith("/api") and b"cache-control" not in present:
                    extra.append((b"cache-control", b"no-store"))
                if settings().cookie_secure:
                    extra.append((b"strict-transport-security", b"max-age=31536000"))
                message = {**message, "headers": [*message["headers"], *extra]}
            await send(message)

        token = None
        if settings().env == "test" and (value := headers.get("x-orbit-now")):
            token = clock.set_now(datetime.fromisoformat(value))
        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            if token is not None:
                clock.reset_now(token)


def _refuse(code: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "params": {}}}, status_code=status)


def _limited(receive: Receive) -> Receive:
    received = 0

    async def limited() -> Message:
        nonlocal received
        message = await receive()
        received += len(message.get("body", b""))
        if received > MAX_BODY:
            raise OrbitError("request_too_large", status=413)
        return message

    return limited


def _same_origin(headers: dict[str, str]) -> bool:
    origin = headers.get("origin")
    if not origin:
        # Non-browser clients send no Origin; browsers always do for cross-site writes.
        return headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")
    if origin == "null":  # a page that hides where it comes from
        return headers.get("sec-fetch-site") == "same-origin"
    host = urlsplit(origin).netloc
    return host in (headers.get("host"), urlsplit(settings().public_url).netloc)


def _operation_id(route: APIRoute) -> str:
    tag = str(route.tags[0]) if route.tags else "api"
    return f"{tag}_{route.name}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = None
    if settings().run_worker and settings().env != "test":
        try:
            from .modules.notifications.worker import Worker
        except ImportError:
            pass
        else:
            worker = Worker()
            worker.start()
    yield
    if worker:
        worker.stop()


def create_app() -> FastAPI:
    app = FastAPI(
        title="ORBIT",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=_operation_id,
        lifespan=lifespan,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(Guard)

    @app.exception_handler(OrbitError)
    async def on_orbit_error(_: Request, exc: OrbitError) -> JSONResponse:
        headers = {"Retry-After": str(exc.params["retry_after"])} if "retry_after" in exc.params else None
        return JSONResponse(
            {"error": {"code": exc.code, "params": exc.params}}, status_code=exc.status, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [{"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse({"error": {"code": "validation", "params": {"fields": fields}}}, status_code=422)

    # Every package in orbit.modules that has a router.py is mounted automatically.
    for info in sorted(pkgutil.iter_modules(modules.__path__), key=lambda m: m.name):
        if info.ispkg and (Path(modules.__path__[0]) / info.name / "router.py").exists():
            app.include_router(importlib.import_module(f"orbit.modules.{info.name}.router").router)

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        with engine.connect() as conn:
            conn.execute(text("select 1"))
        return {"status": "ok", "version": __version__}

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    root = settings().static_dir
    if not root or not (root / "index.html").exists():
        return
    root = root.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise OrbitError("not_found", status=404)
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            immutable = path.startswith("assets/")
            cache = "public, max-age=31536000, immutable" if immutable else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cache})
        if path.startswith("assets/"):
            raise OrbitError("not_found", status=404)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


app = create_app()
