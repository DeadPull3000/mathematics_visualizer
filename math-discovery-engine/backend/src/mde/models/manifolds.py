"""Pydantic models for Manifolds and Differential Geometry."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from mde.models.limits import (
    MANIFOLD_MAX_DELETED_NODES,
    MANIFOLD_MAX_RESOLUTION,
    MANIFOLD_MIN_RESOLUTION,
    MAX_FORMULA_CHARS,
    PARAMETER_ABS_MAX,
)
from mde.models.provenance import DomainResult


class ManifoldRequest(BaseModel):
    """Payload for Manifold computations."""
    shape: Literal["Sphere", "Torus", "Custom", "sphere", "torus", "custom"] = Field(
        ..., description="Manifold shape: 'Sphere', 'Torus', or 'Custom'"
    )
    resolution: int = Field(
        15, ge=MANIFOLD_MIN_RESOLUTION, le=MANIFOLD_MAX_RESOLUTION, description="Resolution of the parametric grid"
    )
    deformation: Literal["none", "stretch", "ripple"] = Field("none", description="Deformation type")
    parameter_t: float = Field(0.0, ge=-PARAMETER_ABS_MAX, le=PARAMETER_ABS_MAX, description="Morphing parameter t")
    expr_x: str = Field("", max_length=MAX_FORMULA_CHARS, description="Custom parametric equation for X(u, v)")
    expr_y: str = Field("", max_length=MAX_FORMULA_CHARS, description="Custom parametric equation for Y(u, v)")
    expr_z: str = Field("", max_length=MAX_FORMULA_CHARS, description="Custom parametric equation for Z(u, v)")
    u_min: float = Field(0.0, ge=-PARAMETER_ABS_MAX, le=PARAMETER_ABS_MAX, description="Minimum value for u")
    u_max: float = Field(6.28318, ge=-PARAMETER_ABS_MAX, le=PARAMETER_ABS_MAX, description="Maximum value for u")
    v_min: float = Field(0.0, ge=-PARAMETER_ABS_MAX, le=PARAMETER_ABS_MAX, description="Minimum value for v")
    v_max: float = Field(6.28318, ge=-PARAMETER_ABS_MAX, le=PARAMETER_ABS_MAX, description="Maximum value for v")
    deleted_nodes: list[int] = Field(
        default_factory=list, max_length=MANIFOLD_MAX_DELETED_NODES, description="Node IDs to excise from the mesh"
    )

    @model_validator(mode="after")
    def _domain_is_ordered(self) -> ManifoldRequest:
        if self.shape.lower() == "custom" and (self.u_min >= self.u_max or self.v_min >= self.v_max):
            raise ValueError("The parameter domain must satisfy u_min < u_max and v_min < v_max.")
        return self


class ManifoldResponse(DomainResult):
    """Response containing 3D coordinates and invariants of a manifold mesh."""
    nodes: list[dict] = Field(..., description="List of nodes with id, fx, fy, fz")
    edges: list[list[int | str]] = Field(..., description="List of [source, target] edge pairs")
    faces: list[list[int]] = Field(..., description="List of [node_i, node_j, node_k] triangular faces")
    invariants: dict = Field(..., description="Manifold invariants (vertices, edges, euler_characteristic)")
    harmonics: dict[int | str, float] = Field(..., description="2nd non-zero eigenvector of the Combinatorial Laplacian")
    gaussian_curvature: dict[int | str, float] = Field(default_factory=dict, description="Discrete Gaussian curvature K_i per vertex")
    mean_curvature: dict[int | str, float] = Field(default_factory=dict, description="Discrete Mean curvature H_i per vertex")
