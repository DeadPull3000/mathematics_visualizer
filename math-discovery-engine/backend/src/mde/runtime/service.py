"""
Computation service
===================
The one path every domain computation takes, from a synchronous request or
from a job:

1. Look the validated input up in the result cache (cacheable domains only).
2. Otherwise run the plugin's ``compute`` on the runtime, under a time limit.
3. Check the result against the plugin's result model and serialise it.
4. Store it if the domain is cacheable and the result is complete.

Results are kept and served as JSON bytes, exactly as FastAPI would render
the result model.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from pydantic import BaseModel

import mathcore
from mde.cache import math_cache, result_key
from mde.domains.contract import DomainPlugin
from mde.runtime.state import get_runner

log = logging.getLogger("math-engine.service")


@dataclass(frozen=True)
class Computed:
    body: bytes
    cache_key: str | None
    cache_hit: bool
    complete: bool


def cache_key(plugin: DomainPlugin, payload: BaseModel) -> str | None:
    """The result cache key of a computation, or None when the domain is not cacheable."""
    if not plugin.cacheable:
        return None
    return result_key(plugin.id, plugin.version, mathcore.__version__, payload.model_dump_json())


def render(result: BaseModel) -> bytes:
    """Serialise like FastAPI's JSONResponse: compact, UTF-8, no NaN or infinity."""
    return json.dumps(
        result.model_dump(mode="json"), ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":")
    ).encode("utf-8")


async def compute(plugin: DomainPlugin, payload: BaseModel, *, timeout: float, bounded: bool = True) -> Computed:
    """
    Compute (or recall) one domain result.

    Raises ValueError for input the user can fix, and the runtime's Saturated, TimeLimitExceeded and
    RemoteError; anything else is a bug.
    """
    key = cache_key(plugin, payload)
    if key is not None:
        cached = math_cache.get(key)
        if cached is not None:
            return Computed(cached, key, cache_hit=True, complete=True)

    result = await get_runner().run(plugin.compute, payload, timeout=timeout, bounded=bounded)
    # A result of the wrong shape is our bug: model_validate raises ValidationError, which is an internal error.
    result = plugin.result_model.model_validate(result)
    body = render(result)
    complete = plugin.is_complete(result)
    if key is not None and complete:
        if not math_cache.set(key, body):
            log.info("Not caching a %d-byte %s result: over the per-entry cap", len(body), plugin.id)
    return Computed(body, key, cache_hit=False, complete=complete)
