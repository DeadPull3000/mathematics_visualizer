"""Conjecture oracle routes."""

from __future__ import annotations

from fastapi import APIRouter, status

from mathcore.oracle.laws import discover_all_laws
from mde.models.oracle import OracleRequest, OracleResponse

router = APIRouter(tags=["Conjecture Oracle"])


@router.post(
    "/api/process-oracle",
    response_model=OracleResponse,
    summary="Discover linear and non-linear relationships using SVD Null-Space",
    status_code=status.HTTP_200_OK,
)
def process_oracle(payload: OracleRequest) -> OracleResponse:
    """Discovers null-space linear and polynomial relationships and flags batch anomalies."""
    discovery = discover_all_laws(payload.batch_data).unwrap()
    return OracleResponse(
        conjectures=discovery["conjectures"],
        linear_conjectures=discovery["linear_conjectures"],
        polynomial_conjectures=discovery["polynomial_conjectures"],
        anomalies=discovery["anomalies"],
    )
