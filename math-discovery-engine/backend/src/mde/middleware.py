"""
Middleware
==========
Plain ASGI middleware (not Starlette's BaseHTTPMiddleware, which buffers and
delays cancellation of streaming responses such as Server-Sent Events).

- ``ResponseHeaders``: ``X-Process-Time-Ms`` (time to the response headers),
  and ``Deprecation`` plus ``Link`` on pre-v1 paths.
- ``BodySizeLimit``: refuses bodies over the limit with 413, by
  ``Content-Length`` before reading, or while reading a chunked body.
- ``RateLimit``: a token bucket per client address; 429 with ``Retry-After``
  when it is empty. Health checks and CORS preflights are exempt.
"""

from __future__ import annotations

import json
import math
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

EXEMPT_PATHS = frozenset({"/health", "/health/live", "/health/ready", "/metrics", "/docs", "/redoc", "/openapi.json"})


async def _send_json(send: Send, status: int, body: dict[str, Any], headers: list[tuple[bytes, bytes]] = ()) -> None:  # type: ignore[assignment]
    content = json.dumps(body).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(content)).encode()), *headers],
    })
    await send({"type": "http.response.body", "body": content})


class ResponseHeaders:
    def __init__(self, app: ASGIApp, successor_of: Callable[[str], str | None]) -> None:
        self.app = app
        self.successor_of = successor_of

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        successor = self.successor_of(scope["path"])

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-process-time-ms", f"{(time.perf_counter() - started) * 1000:.2f}".encode()))
                if successor is not None:
                    headers.append((b"deprecation", b"true"))
                    headers.append((b"link", f'<{successor}>; rel="successor-version"'.encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class _BodyTooLarge(HTTPException):
    """Raised from receive(). An HTTPException, so FastAPI's body reader passes it on as a 413 response."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(413, f"The request body is larger than the {max_bytes}-byte limit.")


class BodySizeLimit:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    def _refusal(self) -> dict[str, Any]:
        return {"detail": f"The request body is larger than the {self.max_bytes}-byte limit."}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    await _send_json(send, 400, {"detail": "Invalid Content-Length header."})
                    return
                if declared > self.max_bytes:
                    await _send_json(send, 413, self._refusal())
                    return
        received = 0
        started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge(self.max_bytes)
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except _BodyTooLarge:
            if not started:
                await _send_json(send, 413, self._refusal())


class TokenBuckets:
    """Per-key token buckets: ``rate`` tokens a second, holding at most ``capacity``. Keeps the newest keys."""

    def __init__(self, rate: float, capacity: int, max_keys: int = 10_000, clock: Callable[[], float] = time.monotonic) -> None:
        self.rate = rate
        self.capacity = capacity
        self.max_keys = max_keys
        self.clock = clock
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def take(self, key: str) -> float:
        """Take a token for ``key``. Returns 0 on success, else the seconds until a token is available."""
        now = self.clock()
        tokens, last = self._buckets.pop(key, (float(self.capacity), now))
        tokens = min(float(self.capacity), tokens + (now - last) * self.rate)
        wait = 0.0
        if tokens >= 1:
            tokens -= 1
        else:
            wait = (1 - tokens) / self.rate
        self._buckets[key] = (tokens, now)
        while len(self._buckets) > self.max_keys:
            self._buckets.popitem(last=False)  # the least recently seen client: it would have refilled anyway
        return wait


class RateLimit:
    def __init__(self, app: ASGIApp, per_minute: float, burst: int) -> None:
        self.app = app
        self.buckets = TokenBuckets(per_minute / 60.0, burst) if per_minute > 0 else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            self.buckets is None
            or scope["type"] != "http"
            or scope["method"] == "OPTIONS"
            or scope["path"] in EXEMPT_PATHS
        ):
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        wait = self.buckets.take(client[0] if client else "unknown")
        if wait > 0:
            retry_after = max(1, math.ceil(wait))
            await _send_json(
                send, 429,
                {"detail": f"Too many requests. Please retry in {retry_after} s."},
                [(b"retry-after", str(retry_after).encode())],
            )
            return
        await self.app(scope, receive, send)
