"""Pydantic models for Conjecture Oracle."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from mde.models.limits import ORACLE_MAX_ROWS
from mde.models.provenance import DomainResult


class OracleRequest(BaseModel):
    """Payload for Conjecture Oracle linear law discovery."""
    batch_data: list[dict[str, Any]] = Field(
        ..., max_length=ORACLE_MAX_ROWS, description="List of graph invariants dictionaries"
    )


class OracleResponse(DomainResult):
    """Response containing discovered mathematical conjectures and anomalies."""
    conjectures: list[str] = Field(default_factory=list, description="All discovered mathematical relationships")
    linear_conjectures: list[str] = Field(default_factory=list, description="Discovered linear null-space laws")
    polynomial_conjectures: list[str] = Field(default_factory=list, description="Discovered non-linear polynomial cross-term laws")
    anomalies: list[dict[str, Any]] = Field(default_factory=list, description="Outlier graphs detected via Isolation Forest")
