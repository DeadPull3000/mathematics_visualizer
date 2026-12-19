"""Export a graph as a runnable Python script."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import PlainTextResponse

from mde.domains.graph_input import parse_graph
from mde.models.topology import MathRequest
from mde.services.topology import generate_python_export

router = APIRouter(tags=["Export"])


@router.post(
    "/export-python",
    response_class=PlainTextResponse,
    summary="Export a graph to a Python script",
    response_description="A runnable Python script reproducing the graph",
    status_code=status.HTTP_200_OK,
)
def export_python(payload: MathRequest) -> str:
    """Export the parsed graph to a runnable Python script."""
    try:
        graph = parse_graph(payload.input_type, payload.raw_data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return generate_python_export(graph)
