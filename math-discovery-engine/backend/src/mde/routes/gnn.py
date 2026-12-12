"""
GNN Playground Routes
=====================
Untrained, fixed-seed GCN / GAT / GraphSAGE inspection.
"""

from __future__ import annotations

import networkx as nx
from fastapi import APIRouter, HTTPException, status

from mde.models.gnn import GNNInspectRequest, GNNInspectResponse
from mde.models.limits import GNN_MAX_NODES
from mde.services.gnn import compute_gnn_comparison

router = APIRouter(tags=["GNN Playground"])


@router.post(
    "/api/gnn-inspect",
    response_model=GNNInspectResponse,
    summary="Inspect GNN representations, attention weights, and saliency",
    status_code=status.HTTP_200_OK,
)
def inspect_gnn_architecture(payload: GNNInspectRequest) -> GNNInspectResponse:
    """Runs one untrained, fixed-seed forward/backward pass and returns attention, embeddings and saliency."""
    G = nx.Graph()
    G.add_nodes_from(payload.nodes)
    for edge in payload.edges:
        if len(edge) != 2:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Edge {edge!r} must have exactly two endpoints.")
        if edge[0] != edge[1]:
            G.add_edge(edge[0], edge[1])
    if G.number_of_nodes() > GNN_MAX_NODES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"The GNN playground is limited to {GNN_MAX_NODES} vertices (this graph has {G.number_of_nodes()}).",
        )
    return GNNInspectResponse(**compute_gnn_comparison(G, model_type=payload.model_type))
