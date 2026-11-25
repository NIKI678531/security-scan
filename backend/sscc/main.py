"""FastAPI application factory: routers, security middleware and error handling."""

from __future__ import annotations

import logging
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm.exc import StaleDataError

from sscc import __version__
from sscc.api import (
    applications,
    auth,
    findings,
    gateway,
    identity,
    manual_uploads,
    overview,
    reports,
    scan_runs,
    system,
)
from sscc.config import Environment, get_settings
from sscc.context import client_ip_var, request_id_var
from sscc.github import webhook
from sscc.health import router as health
from sscc.identity.passwords import PasswordPolicyError

log = logging.getLogger("sscc")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class RateLimiter:
    """Per-client sliding window. Front Door/WAF limits apply in Azure; this is defence in depth."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        window = self.hits[key]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.per_minute:
            return False
        window.append(now)
        return True


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    docs = settings.environment in (Environment.DEV, Environment.TEST)
    app = FastAPI(
        title="Security Scan Control Center API",
        version=__version__,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    limiter = RateLimiter(settings.rate_limit_per_minute)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("X-Request-ID", "")
        request_id = (
            incoming if 8 <= len(incoming) <= 64 and incoming.replace("-", "").isalnum() else uuid.uuid4().hex
        )
        client_ip = (request.client.host if request.client else "unknown")[:64]
        request_id_var.set(request_id)
        client_ip_var.set(client_ip)

        length = request.headers.get("content-length")
        # Manual uploads (Spec 0016) carry files up to SSCC_UPLOAD_MAX_MB; everything else stays small.
        is_upload = request.method == "POST" and request.url.path == "/api/manual-uploads"
        limit = (settings.upload_max_mb + 16) * 1024 * 1024 if is_upload else settings.max_request_bytes
        if length and length.isdigit() and int(length) > limit:
            if is_upload:
                return JSONResponse({"detail": "file_too_large"}, status_code=422)
            return JSONResponse({"detail": "request too large"}, status_code=413)
        if request.url.path.startswith("/api/") and not limiter.allow(client_ip):
            return JSONResponse(
                {"detail": "rate limit exceeded"}, status_code=429, headers={"Retry-After": "60"}
            )

        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        if settings.environment in (Environment.UAT, Environment.PRODUCTION):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        log.info(
            "request method=%s path=%s status=%s ms=%.1f rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept-Language",
            "X-Request-ID",
            "X-SSCC-Dev-User",
            "X-SSCC-Request",
        ],
        expose_headers=["X-Request-ID", "Content-Disposition"],
        max_age=600,
    )

    @app.exception_handler(StaleDataError)
    async def stale(_: Request, __: StaleDataError) -> JSONResponse:
        return JSONResponse(
            {"detail": "This record changed since you opened it. Reload and retry."}, status_code=409
        )

    @app.exception_handler(PasswordPolicyError)
    async def password_policy(_: Request, exc: PasswordPolicyError) -> JSONResponse:
        return JSONResponse({"detail": "password_policy", "rule": exc.rule}, status_code=422)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI echoes the submitted value in ``input`` (and limits in ``ctx``); a password must never
        # travel back in an error body (Spec 0013 §API).
        issues = [{k: v for k, v in e.items() if k not in ("input", "ctx", "url")} for e in exc.errors()]
        return JSONResponse({"detail": jsonable_encoder(issues)}, status_code=422)

    for module in (
        auth,
        identity,
        overview,
        scan_runs,
        manual_uploads,
        findings,
        applications,
        reports,
        gateway,
        system,
    ):
        app.include_router(module.router)
    app.include_router(webhook.router)
    app.include_router(health.router)
    return app


app = create_app()


def main() -> None:
    uvicorn.run("sscc.main:app", host="127.0.0.1", port=8001)
