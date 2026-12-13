"""Topological data analysis routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from mathcore.tda.persistence import process_tda
from mde.models.tda import TDARequest, TDAResponse

router = APIRouter(tags=["Persistent Homology"])


@router.post(
    "/api/process-tda",
    response_model=TDAResponse,
    summary="Compute persistent homology for a 3D point cloud",
    status_code=status.HTTP_200_OK,
)
def api_process_tda(payload: TDARequest) -> TDAResponse:
    """Samples a point cloud and computes its Vietoris-Rips persistence barcodes (H0, H1)."""
    try:
        data = process_tda(payload.shape, payload.num_points, payload.noise_level).unwrap()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TDAResponse(**data)
