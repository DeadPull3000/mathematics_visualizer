"""Manifold & differential geometry routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from mathcore.manifold.surfaces import generate_manifold
from mde.models.manifolds import ManifoldRequest, ManifoldResponse

router = APIRouter(tags=["Topology & Manifolds"])


@router.post(
    "/api/process-manifold",
    response_model=ManifoldResponse,
    summary="Generate 3D manifold mesh and harmonics",
    status_code=status.HTTP_200_OK,
)
def process_manifold(payload: ManifoldRequest) -> ManifoldResponse:
    """Generates a parametric surface mesh with curvature and Laplacian harmonics."""
    try:
        data = generate_manifold(
            shape=payload.shape,
            res=payload.resolution,
            deformation=payload.deformation,
            parameter_t=payload.parameter_t,
            expr_x=payload.expr_x,
            expr_y=payload.expr_y,
            expr_z=payload.expr_z,
            u_min=payload.u_min,
            u_max=payload.u_max,
            v_min=payload.v_min,
            v_max=payload.v_max,
            deleted_nodes=payload.deleted_nodes,
        ).unwrap()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ManifoldResponse(**data)
