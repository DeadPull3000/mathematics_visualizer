"""Pydantic models for graph certificates."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from mde.models.provenance import DomainResult
from mde.models.topology import MathRequest


class CertificatesRequest(MathRequest):
    """A graph whose yes/no invariants are to be proved."""


class CertificateInfo(BaseModel):
    """A short proof of the answer to one yes/no question about the graph."""
    claim: Literal["connected", "acyclic", "bipartite", "eulerian", "regular", "chordal", "planar"]
    holds: bool = Field(..., description="Whether the graph has the property; the witness proves this answer, yes or no")
    kind: str = Field(..., description="What the witness is, e.g. odd_cycle or kuratowski_subdivision")
    witness: dict[str, Any] = Field(..., description="The vertices, edges or numbers that prove it")
    explanation: str = Field(..., description="Why the witness proves the answer")


class CertificatesResponse(DomainResult):
    nodes: list[int | str]
    edges: list[list[int | str]]
    certificates: list[CertificateInfo]
    note: str = Field("", description="What has no certificate, and why")
