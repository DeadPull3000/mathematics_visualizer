"""Pydantic models for Batch Graph Exploration."""

from __future__ import annotations

from pydantic import BaseModel, Field

from mde.models.limits import BATCH_MAX_SAMPLES, BATCH_MIN_SAMPLES
from mde.models.provenance import MAX_SEED, DomainResult


class BatchRequest(BaseModel):
    """Payload for generating a batch of random graphs."""
    num_samples: int = Field(
        100, ge=BATCH_MIN_SAMPLES, le=BATCH_MAX_SAMPLES, description="Number of random graphs to generate"
    )
    seed: int | None = Field(
        None, ge=0, le=MAX_SEED, description="Random seed; omitted, a fresh one is drawn and reported in the provenance"
    )


class BatchResponse(DomainResult):
    """Response containing batch graph dataset."""
    data: list[dict] = Field(..., description="List of dictionaries containing graph properties")
