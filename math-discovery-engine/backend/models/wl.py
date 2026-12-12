"""Pydantic models for Weisfeiler-Lehman Graph Isomorphism Testing."""

from __future__ import annotations
from typing import Optional, Union
from pydantic import BaseModel, Field

from .limits import MAX_GRAPH_INPUT_CHARS


class WLRequest(BaseModel):
    """Payload for Weisfeiler-Lehman Isomorphism Test."""
    formula1: str = Field(..., min_length=1, max_length=MAX_GRAPH_INPUT_CHARS, description="First graph formula or edge list")
    formula2: str = Field(..., min_length=1, max_length=MAX_GRAPH_INPUT_CHARS, description="Second graph formula or edge list")


class WLResponse(BaseModel):
    """Response containing two graphs and their WL color steps."""
    graph1_nodes: list[dict] = Field(..., description="List of nodes for Graph 1 with id, fx, fy, fz optional")
    graph1_edges: list[list[Union[int, str]]] = Field(..., description="List of edges for Graph 1")
    graph2_nodes: list[dict] = Field(..., description="List of nodes for Graph 2 with id, fx, fy, fz optional")
    graph2_edges: list[list[Union[int, str]]] = Field(..., description="List of edges for Graph 2")
    wl_steps1: list[dict[Union[int, str], int]] = Field(..., description="WL color evolution for Graph 1")
    wl_steps2: list[dict[Union[int, str], int]] = Field(..., description="WL color evolution for Graph 2")
    wl_indistinguishable: bool = Field(
        ...,
        description=(
            "True when 1-WL colour refinement stabilised without separating the graphs. "
            "This is NOT a proof of isomorphism (e.g. C_6 vs C_3 + C_3)."
        ),
    )
    is_isomorphic: Optional[bool] = Field(
        None,
        description="Exact isomorphism verdict (VF2++). None if the graphs were too large to check exactly.",
    )
    isomorphism_method: str = Field("", description="How the exact verdict was reached, in plain language")
