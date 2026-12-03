"""Middleware: request-id logging, security headers, per-IP rate limits.

Rate limiting is implemented as custom middleware (spec allows slowapi or
custom) with correct X-Forwarded-For handling behind reverse proxies.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from typing import ClassVar

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("app")

# --- request id + structured JSON logs + security headers ---------------------
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-Permitted-Cross-Domain-Policies": "none",
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            json.dumps(
                {
                    "event": "request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round(elapsed_ms, 1),
                }
            )
        )
        response.headers["X-Request-ID"] = request_id
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response


# --- rate limiting --------------------------------------------------------------
class SlidingWindow:
    """Simple in-process sliding-window counter (sufficient for 1 container)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        dq = self._hits.setdefault(key, deque())
        while dq and now - dq[0] > window_seconds:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
            return False, retry_after
        dq.append(now)
        return True, 0

    def clear(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindow()


def client_ip(request: Request, trust_proxy: bool) -> str:
    """Resolve the client IP.

    Behind a reverse proxy every visitor shares the proxy's socket IP, so the
    leftmost X-Forwarded-For entry (set by the platform) is used when trusted.
    """
    if trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Buckets: auth endpoints (per min, all editions) and chat (demo only)."""

    AUTH_PATHS: ClassVar[set[str]] = {"/api/auth/login", "/api/auth/register"}

    def __init__(self, app, settings) -> None:
        super().__init__(app)
        self.settings = settings

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        s = self.settings
        path = request.url.path
        ip = client_ip(request, s.trust_proxy_headers)

        if request.method == "POST" and path in self.AUTH_PATHS:
            ok, retry = rate_limiter.check(f"auth:{ip}", s.auth_rate_per_min, 60)
            if not ok:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many attempts. Please try again shortly."},
                    headers={"Retry-After": str(retry)},
                )

        if s.demo_mode and request.method == "POST" and path == "/api/chat/stream":
            ok, retry = rate_limiter.check(
                f"chat:{ip}", s.demo_chat_per_hour, 3600
            )
            if not ok:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Demo limit reached (10 messages/hour per IP). "
                        "The local edition has no chat limits."
                    },
                    headers={"Retry-After": str(retry)},
                )

        return await call_next(request)
