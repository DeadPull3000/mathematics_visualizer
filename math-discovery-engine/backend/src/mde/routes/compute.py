"""
Computation Routes
==================
One ``POST /api/v1/domains/{id}`` route per registered domain, generated from
its plugin, plus the domain's pre-v1 path as a hidden alias. A plugin's
``ValueError`` (input the user can fix) becomes HTTP 400 with its message;
anything else, including a result that fails its own schema, is an internal
error (HTTP 500 with a reference id, see mde.errors).
"""

from __future__ import annotations

import inspect
from collections.abc import Callable

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ValidationError

from mde.domains.contract import DomainPlugin
from mde.domains.registry import DomainRegistry


def _endpoint(plugin: DomainPlugin) -> Callable[[BaseModel], BaseModel]:
    def compute(payload: BaseModel) -> BaseModel:
        try:
            return plugin.compute(payload)
        except ValidationError:
            raise  # a result that does not fit its model is our bug, not the user's
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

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
            responses={400: {"description": "The input cannot be computed with; `detail` says why"}},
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
