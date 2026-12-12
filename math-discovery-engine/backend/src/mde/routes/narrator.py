"""
Mathematical Narrator Routes
============================
Templated commentary on computed invariants.
"""

from __future__ import annotations

from fastapi import APIRouter, status

from mde.models.narrator import NarratorRequest, NarratorResponse
from mde.services.narrator import generate_narrative

router = APIRouter(tags=["Mathematical Narrator"])


@router.post(
    "/api/narrate",
    response_model=NarratorResponse,
    summary="Generate mathematical commentary",
    status_code=status.HTTP_200_OK,
)
def narrate_mathematics(payload: NarratorRequest) -> NarratorResponse:
    """Generates structured notes, theoretical connections and open questions for the computed invariants."""
    return generate_narrative(domain=payload.domain, invariants=payload.invariants, formula=payload.formula)
