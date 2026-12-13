"""Knot Theory routes."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, status

from mathcore.knot.torus import generate_torus_knot
from mde.models.knots import KnotRequest, KnotResponse

router = APIRouter(tags=["Knot Theory"])
_TORUS = re.compile(r"^T_(\d{1,3})_(\d{1,3})$", re.IGNORECASE)


@router.post(
    "/api/process-knot",
    response_model=KnotResponse,
    summary="Generate 3D knot coordinates and invariants",
    status_code=status.HTTP_200_OK,
)
def process_knot(payload: KnotRequest) -> KnotResponse:
    """Accepts a torus-knot formula T_p_q (gcd(p, q) = 1) and returns its geometry and invariants."""
    formula = payload.formula.strip()
    match = _TORUS.match(formula)
    if not match:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported knot formula: {formula!r}. Expected T_p_q, e.g. T_3_2 for the trefoil.",
        )
    try:
        return KnotResponse(**generate_torus_knot(int(match.group(1)), int(match.group(2))).unwrap())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
