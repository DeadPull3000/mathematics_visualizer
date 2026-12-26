"""
Pydantic models for GNN Architecture Playground (Phase 3)
=========================================================
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from mde.models.limits import GNN_MAX_EDGES, GNN_MAX_NODES
from mde.models.provenance import DomainResult

NodeId = int | str


class GNNInspectRequest(BaseModel):
    """Payload to inspect GNN internal representations, attention weights, and saliency."""
    model_config = {"protected_namespaces": ()}
    nodes: list[NodeId] = Field(..., max_length=GNN_MAX_NODES, description="List of graph node IDs")
    edges: list[list[NodeId]] = Field(
        ..., max_length=GNN_MAX_EDGES, description="List of [source, target] edge pairs"
    )
    model_type: Literal["GCN", "GAT", "GraphSAGE"] = Field("GCN", description="GNN architecture")


class GNNInspectResponse(DomainResult):
    """GNN representations including attention coefficients and projected hidden embeddings."""
    model_config = {"protected_namespaces": ()}
    model_type: str = Field(..., description="Inspected model architecture name")
    saliency_scores: dict[int | str, float] = Field(..., description="Node saliency gradients [0, 1]")
    attention_weights: list[dict[str, Any]] = Field(default_factory=list, description="Attention coefficients per directed edge")
    embeddings_2d: dict[int | str, list[float]] = Field(default_factory=dict, description="2D PCA projection of hidden layer embeddings")
    saliency_status: Literal["computed", "uniform", "unavailable"] = Field(
        "computed", description="'unavailable' means the gradients vanished; saliency_scores is then empty"
    )
    note: str = Field("", description="What the model is and is not, in plain language")
