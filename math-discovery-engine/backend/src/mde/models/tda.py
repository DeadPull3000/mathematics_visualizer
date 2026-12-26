"""Pydantic models for Topological Data Analysis and Persistent Homology."""

from __future__ import annotations

from pydantic import BaseModel, Field

from mde.models.limits import MAX_SHORT_TEXT, TDA_MAX_NOISE, TDA_MAX_POINTS, TDA_MIN_POINTS
from mde.models.provenance import MAX_SEED, DomainResult


class TDARequest(BaseModel):
    """Payload for Topological Data Analysis (Persistent Homology) computations."""
    shape: str = Field(
        "noisy_circle",
        max_length=MAX_SHORT_TEXT,
        description="Point cloud shape: 'noisy_circle', 'noisy_sphere', or 'random_noise'",
    )
    num_points: int = Field(150, ge=TDA_MIN_POINTS, le=TDA_MAX_POINTS, description="Number of sample points")
    noise_level: float = Field(0.15, ge=0.0, le=TDA_MAX_NOISE, description="Std. dev. of Gaussian coordinate noise")
    seed: int | None = Field(
        None, ge=0, le=MAX_SEED, description="Random seed; omitted, a fresh one is drawn and reported in the provenance"
    )


class TDAResponse(DomainResult):
    """Response containing 3D coordinates and persistence barcodes."""
    nodes: list[dict] = Field(..., description="List of nodes with id, fx, fy, fz")
    barcodes: dict[str, list[list[float]]] = Field(..., description="Persistence barcodes for H0 and H1 with [birth, death] pairs")
