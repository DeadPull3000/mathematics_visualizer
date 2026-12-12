"""Algebraic geometry & exact symbolic computation routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from mde.models.algebraic import AlgebraicRequest, AlgebraicResponse
from mde.services.algebraic import generate_algebraic_variety

router = APIRouter(tags=["Algebraic Geometry"])


@router.post(
    "/api/process-algebraic",
    response_model=AlgebraicResponse,
    summary="Extract the isosurface F(x, y, z) = 0 and its exact singular locus",
    status_code=status.HTTP_200_OK,
)
def process_algebraic(payload: AlgebraicRequest) -> AlgebraicResponse:
    """Evaluates F on a voxel grid, extracts F = 0 with Marching Cubes, and analyses singularities exactly."""
    try:
        data = generate_algebraic_variety(
            formula=payload.formula,
            res=payload.resolution,
            bounds=payload.bounds,
            parameter_t=payload.parameter_t,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return AlgebraicResponse(**data)
