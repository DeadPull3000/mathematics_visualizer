"""Write an object of the engine as a program for another system (Python, SageMath, Macaulay2) or as a TikZ picture."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ValidationError

from mathcore.export import graph_to_python
from mde.domains.contract import ExportFormat
from mde.domains.graph_input import parse_graph
from mde.domains.registry import domain_registry
from mde.models.topology import MathRequest

router = APIRouter(tags=["Export"])
#: Routes that never existed before /api/v1.
v1_router = APIRouter(tags=["Export"])

_SUFFIX: dict[ExportFormat, str] = {"python": "py", "sage": "sage", "macaulay2": "m2", "tikz": "tex"}


class ExportRequest(BaseModel):
    domain: str = Field(..., min_length=1, max_length=40, description="Domain id")
    format: ExportFormat = Field(..., description="One of the domain's `exports`")
    input: dict[str, Any] = Field(..., description="The domain's input, as sent to compute it")


class ExportedFile(BaseModel):
    filename: str
    content: str


@v1_router.post(
    "/export",
    response_model=ExportedFile,
    summary="Export an object to another system",
    responses={400: {"description": "This input cannot be written in this format"},
               404: {"description": "No such domain, or it has no such export"}},
)
def export_object(request: ExportRequest) -> ExportedFile:
    """A program that rebuilds the object and recomputes its invariants there, or a drawing of it."""
    plugin = domain_registry.get(request.domain)
    write = plugin.exports.get(request.format) if plugin is not None else None
    if plugin is None or write is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Domain {request.domain!r} has no {request.format} export.")
    try:
        payload = plugin.input_model.model_validate(request.input)
    except ValidationError as exc:
        reasons = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'input'}: {e['msg']}" for e in exc.errors()[:5])
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, f"Not a valid {plugin.id} input: {reasons}"
        ) from None
    try:
        content = write(payload)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    return ExportedFile(filename=f"{plugin.id}.{_SUFFIX[request.format]}", content=content)


@router.post(
    "/export-python",
    response_class=PlainTextResponse,
    summary="Export a graph to a Python script",
    response_description="A runnable Python script reproducing the graph",
    status_code=status.HTTP_200_OK,
)
def export_python(payload: MathRequest) -> str:
    """The same script as `export` with domain `graph` and format `python`, as plain text."""
    try:
        graph = parse_graph(payload.input_type, payload.raw_data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return graph_to_python(graph)
