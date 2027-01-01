"""Pydantic models for exact graph polynomials."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from mde.models.base import InputType
from mde.models.limits import MAX_GRAPH_INPUT_CHARS
from mde.models.provenance import DomainResult


class PolynomialsRequest(BaseModel):
    """A graph, in any of the engine's input notations."""

    input_type: InputType = Field("formula", description="Parsing strategy: 'edge_list' | 'formula' | 'json'")
    raw_data: str = Field(
        ..., min_length=1, max_length=MAX_GRAPH_INPUT_CHARS, description="The graph, e.g. K_5 or an edge list"
    )


class PolynomialFactor(BaseModel):
    factor: str = Field(..., description="An irreducible factor over the integers, in LaTeX")
    coefficients: list[str] = Field(..., description="The factor's integer coefficients, highest degree first")
    multiplicity: int
    degree: int


class Polynomial(BaseModel):
    """An integer polynomial in x. Coefficients are decimal strings: they can exceed 2^53."""

    degree: int
    coefficients: list[str] = Field(..., description="Exact integer coefficients, highest degree first")
    latex: str = Field(..., description="Expanded form")
    content: str = Field(..., description="Integer constant multiplying the factors")
    factors: list[PolynomialFactor] = Field(..., description="Irreducible factors over the integers, with multiplicity")
    factored_latex: str = Field(..., description="Factored form")


class PolynomialsResponse(DomainResult):
    """Exact polynomial invariants of a graph."""

    num_vertices: int
    num_edges: int
    characteristic_polynomial: Polynomial = Field(..., description="det(xI - A), A the adjacency matrix")
    laplacian_polynomial: Polynomial = Field(..., description="det(xI - L), L = D - A the Laplacian")
    spanning_trees: str = Field(..., description="Number of spanning trees (matrix-tree theorem), as a decimal string")
    chromatic_polynomial: Polynomial | None = Field(
        None, description="P(G, x): proper colourings with x colours. Null when a block is too large."
    )
    chromatic_number: int | None = Field(None, description="Least k with P(G, k) > 0")
    status: Literal["ok", "partial"] = Field("ok", description="'partial' when the chromatic polynomial was skipped")
    note: str = Field("", description="Caveats, in plain language")
    exactness: Literal["exact"] = "exact"
