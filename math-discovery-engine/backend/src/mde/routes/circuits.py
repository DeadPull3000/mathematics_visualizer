"""Boolean circuit complexity routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from mathcore.circuit.boolean import parse_boolean_circuit
from mde.models.circuits import CircuitRequest, CircuitResponse

router = APIRouter(tags=["Complexity"])


@router.post(
    "/api/process-circuit",
    response_model=CircuitResponse,
    summary="Parse boolean formula and compute circuit depth/critical path",
    status_code=status.HTTP_200_OK,
)
def process_circuit(payload: CircuitRequest) -> CircuitResponse:
    """Parses a Boolean formula (NOT > AND > XOR > OR) into a circuit DAG with depth and critical path."""
    try:
        data = parse_boolean_circuit(payload.formula).unwrap()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return CircuitResponse(**data)
