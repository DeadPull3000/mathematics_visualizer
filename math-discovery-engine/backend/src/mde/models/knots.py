"""Pydantic models for Knot Theory."""

from __future__ import annotations

from pydantic import BaseModel, Field

from mde.models.provenance import DomainResult


class KnotRequest(BaseModel):
    """Payload for Knot Theory computations."""
    formula: str = Field(..., min_length=1, max_length=32, description="Knot formula, e.g., T_3_2")


class KnotResponse(DomainResult):
    """Response containing 3D coordinates and topological invariants of a knot."""
    nodes: list[dict] = Field(..., description="List of nodes with id, fx, fy, fz")
    edges: list[list[int]] = Field(..., description="List of [source, target] edge pairs")
    invariants: dict = Field(..., description="Knot invariants (crossing_number, p, q, type, writhe)")
    saliency_scores: dict[int | str, float] = Field(..., description="Local entanglement saliency scores mapping node ID to [0.0, 1.0].")
    alexander_polynomial: str = Field("", description="Alexander polynomial Delta(t) of the knot")
    genus: int = Field(0, description="Seifert genus g = (p-1)(q-1)/2")
    bridge_index: int = Field(1, description="Bridge index min(p, q)")
