"""
Computation Routes
==================
One ``POST /api/v1/domains/{id}`` route per registered domain, generated from
its plugin, plus the domain's pre-v1 path as a hidden alias. Each request
goes through mde.runtime.service: the result cache, then a worker process
under the request time limit.

- A plugin's ``ValueError`` (input the user can fix): 400 with its message.
- Every worker busy and the waiting line full: 503 with ``Retry-After``.
- Past the request time limit: 504; the computation was stopped. A job
  (``POST /api/v1/jobs``) may run longer.
- Anything else, including a result that fails its own schema: 500 with a
  reference id (see mde.errors).

``X-Cache`` says whether the result came from the cache (HIT) or was computed
(MISS); ``X-Result-Complete: false`` marks a degraded result, which is never
cached.
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, ValidationError

from mde.config import settings
from mde.domains.contract import DomainPlugin
from mde.domains.registry import DomainRegistry
from mde.runtime import service
from mde.runtime.pool import Saturated, TimeLimitExceeded

RETRY_AFTER_SECONDS = 2

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"description": "The input cannot be computed with; `detail` says why"},
    503: {"description": "Every worker is busy and the waiting line is full; retry after `Retry-After` seconds"},
    504: {"description": "The computation ran past the request time limit and was stopped; submit it as a job"},
}


def busy() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="The server is busy with other computations. Please retry in a few seconds.",
        headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
    )


def too_slow(plugin: DomainPlugin, exc: TimeLimitExceeded) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        detail=(
            f"{exc} Submit it as a job (POST /api/v1/jobs with domain {plugin.id!r}) to allow up to "
            f"{settings.job_timeout_sec:g} s, or try a smaller input."
        ),
    )


def _endpoint(plugin: DomainPlugin) -> Callable[[BaseModel], Awaitable[Response]]:
    async def compute(payload: BaseModel) -> Response:
        try:
            computed = await service.compute(plugin, payload, timeout=settings.request_timeout_sec)
        except ValidationError:
            raise  # a result that does not fit its model is our bug, not the user's
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except Saturated:
            raise busy() from None
        except TimeLimitExceeded as exc:
            raise too_slow(plugin, exc) from None
        headers = {"X-Result-Complete": "true" if computed.complete else "false"}
        if computed.cache_key is not None:
            headers["X-Cache"] = "HIT" if computed.cache_hit else "MISS"
            headers["X-Cache-Key"] = computed.cache_key[:12]
        return Response(content=computed.body, media_type="application/json", headers=headers)

    # FastAPI reads the request body type from the signature.
    compute.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
        [inspect.Parameter("payload", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=plugin.input_model)],
        return_annotation=plugin.result_model,
    )
    compute.__name__ = plugin.operation_id
    return compute


def build_compute_router(registry: DomainRegistry) -> APIRouter:
    router = APIRouter()
    for plugin in registry:
        endpoint = _endpoint(plugin)
        router.add_api_route(
            plugin.endpoint,
            endpoint,
            methods=["POST"],
            response_model=plugin.result_model,
            status_code=status.HTTP_200_OK,
            summary=plugin.name,
            description=f"{plugin.summary}\n\n{plugin.docs}",
            tags=[plugin.category],
            operation_id=plugin.operation_id,
            name=plugin.operation_id,
            responses=ERROR_RESPONSES,
        )
        if plugin.legacy_path is not None:
            router.add_api_route(
                plugin.legacy_path,
                endpoint,
                methods=["POST"],
                response_model=plugin.result_model,
                status_code=status.HTTP_200_OK,
                include_in_schema=False,
                name=f"legacy_{plugin.operation_id}",
            )
    return router
