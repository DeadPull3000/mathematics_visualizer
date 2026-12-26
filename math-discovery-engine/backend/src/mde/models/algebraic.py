"""Pydantic models for Algebraic Geometry and Symbolic Computation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from mde.models.limits import (
    ALGEBRAIC_MAX_BOUNDS,
    ALGEBRAIC_MAX_RESOLUTION,
    ALGEBRAIC_MIN_RESOLUTION,
    MAX_FORMULA_CHARS,
    PARAMETER_ABS_MAX,
)
from mde.models.provenance import DomainResult


class AlgebraicRequest(BaseModel):
    """Payload for Algebraic Geometry computations."""
    formula: str = Field(..., min_length=1, max_length=MAX_FORMULA_CHARS, description="Implicit equation F(x, y, z) = 0")
    resolution: int = Field(
        30, ge=ALGEBRAIC_MIN_RESOLUTION, le=ALGEBRAIC_MAX_RESOLUTION, description="Grid resolution for marching cubes"
    )
    bounds: float = Field(3.0, gt=0.0, le=ALGEBRAIC_MAX_BOUNDS, description="Spatial bounds for x, y, z [-bounds, bounds]")
    parameter_t: float = Field(
        0.0, ge=-PARAMETER_ABS_MAX, le=PARAMETER_ABS_MAX, description="Continuous parameter t for morphing"
    )


class AlgebraicResponse(DomainResult):
    """Response containing extracted isosurface of an algebraic variety."""
    nodes: list[dict] = Field(..., description="List of nodes with id, fx, fy, fz")
    faces: list[list[int]] = Field(..., description="List of [node_i, node_j, node_k] triangular faces")
    edges: list[list[int]] = Field(..., description="List of [source, target] edge pairs")
    invariants: dict = Field(..., description="Invariants (num_vertices, num_faces)")
    saliency_scores: dict[int, float] = Field(..., description="Singularity Score mapping node ID to [0.0, 1.0]")
    jacobian: list[str] = Field(default_factory=list, description="Symbolic Jacobian [Fx, Fy, Fz]")
    exact_singularities: list[dict] = Field(default_factory=list, description="Exact symbolic singular points")
    grobner_basis: list[str] = Field(default_factory=list, description="Gröbner basis under lexicographic term order")
    hessian_determinant: str = Field("", description="Determinant of the Hessian matrix det(H(F))")
    symbolic_status: Literal["complete", "partial", "timeout", "failed"] = Field(
        "complete", description="How much of the exact symbolic analysis completed"
    )
    symbolic_note: str = Field("", description="Why symbolic analysis is partial, timed out or failed")
