"""
Server-Sent Events
==================
Formatting, and keep-alive comments while a stream waits: proxies and load
balancers close connections that stay silent (often after 30 to 60 seconds),
and a comment line is ignored by every client.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable
from typing import Any

HEARTBEAT = ": keep-alive\n\n"
#: How long a client waits before reconnecting (the SSE ``retry`` field).
RETRY_MS = 3000
STREAM_HEADERS = {"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"}


def event(data: Any, *, name: str | None = None, id: str | int | None = None, retry_ms: int | None = None) -> str:
    """One event. ``data`` is sent as compact JSON on a single line."""
    lines = []
    if retry_ms is not None:
        lines.append(f"retry: {retry_ms}")
    if id is not None:
        lines.append(f"id: {id}")
    if name is not None:
        lines.append(f"event: {name}")
    lines.append("data: " + json.dumps(data, separators=(",", ":")))
    return "\n".join(lines) + "\n\n"


async def await_with_heartbeats[T](awaitable: Awaitable[T], interval: float) -> AsyncIterator[str | T]:
    """
    Await ``awaitable``, yielding HEARTBEAT every ``interval`` seconds until it finishes, then its result.
    If the consumer stops early (the client went away), the awaitable is cancelled.
    """
    task = asyncio.ensure_future(awaitable)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=interval)
            if done:
                yield task.result()
                return
            yield HEARTBEAT
    finally:
        if not task.done():
            task.cancel()
