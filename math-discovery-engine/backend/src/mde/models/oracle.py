"""Pydantic models for Conjecture Oracle."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from mde.models.limits import ORACLE_MAX_ROWS
from mde.models.provenance import DomainResult


class OracleRequest(BaseModel):
    """Payload for Conjecture Oracle linear law discovery."""
    batch_data: list[dict[str, Any]] = Field(
        ..., max_length=ORACLE_MAX_ROWS, description="List of graph invariants dictionaries"
    )


class Counterexample(BaseModel):
    """A graph that violates a law."""
    vertices: list[int]
    edges: list[list[int]]
    invariants: dict[str, float]


class ConjecturedLaw(BaseModel):
    """A relation that holds on every row, and what happened when it was tried on small graphs."""
    kind: Literal["linear", "polynomial"]
    equation: str
    coefficients: dict[str, str] = Field(..., description="Term -> integer coefficient; the combination is zero")
    max_residual: float = Field(..., description="Largest deviation from zero over the rows, caused by rounding")
    training_samples: int = Field(..., description="Rows the law was found on")
    held_out_samples: int = Field(..., description="Rows it was only tested on")
    graphs_tested: int = Field(..., description="Small graphs it was tried on: every graph with 1 to 7 vertices")
    counterexample: Counterexample | None = Field(..., description="The smallest of them that violates it, if any")


class OracleResponse(DomainResult):
    """Response containing discovered mathematical conjectures and anomalies."""
    conjectures: list[str] = Field(default_factory=list, description="All discovered mathematical relationships")
    linear_conjectures: list[str] = Field(default_factory=list, description="Discovered linear null-space laws")
    polynomial_conjectures: list[str] = Field(default_factory=list, description="Discovered non-linear polynomial cross-term laws")
    laws: list[ConjecturedLaw] = Field(default_factory=list, description="The same laws, with their evidence")
    anomalies: list[dict[str, Any]] = Field(default_factory=list, description="Outlier graphs detected via Isolation Forest")
