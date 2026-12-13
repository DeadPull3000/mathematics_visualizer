"""Algebraic geometry & exact symbolic computation routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from mathcore.variety.implicit import generate_algebraic_variety
from mde.config import settings
from mde.models.algebraic import AlgebraicRequest, AlgebraicResponse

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
            solve_timeout=settings.algebraic_solve_timeout_sec,
        ).unwrap()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return AlgebraicResponse(**data)
