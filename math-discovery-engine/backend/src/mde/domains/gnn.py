"""GNN playground: one untrained, fixed-seed pass of GCN, GAT or GraphSAGE."""

from __future__ import annotations

import networkx as nx

from mathcore.gnn.playground import compute_gnn_comparison
from mde.domains.contract import DomainPlugin
from mde.models.gnn import GNNInspectRequest, GNNInspectResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: GNNInspectRequest) -> GNNInspectResponse:
    graph = nx.Graph()
    graph.add_nodes_from(payload.nodes)
    for edge in payload.edges:
        if len(edge) != 2:
            raise ValueError(f"Edge {edge!r} must have exactly two endpoints.")
        if edge[0] != edge[1]:
            graph.add_edge(edge[0], edge[1])
    # Edges may name vertices missing from `nodes`, so the vertex budget is checked on the built graph.
    result = compute_gnn_comparison(graph, model_type=payload.model_type)
    return GNNInspectResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="gnn",
    name="GNN Playground",
    summary="Attention weights, 2D embeddings and gradient saliency from an untrained, fixed-seed graph network.",
    category="Machine Learning on Graphs",
    input_model=GNNInspectRequest,
    result_model=GNNInspectResponse,
    compute=compute,
    complete=lambda result: result.saliency_status != "unavailable",
    renderer="gnn-attention",
    docs=(
        "The network is untrained: the output shows how each architecture mixes information along edges, not "
        "anything learned. The seed is fixed, so the same graph always gives the same output."
    ),
    cost_model="gnn.playground",
    examples=({"nodes": [0, 1, 2, 3], "edges": [[0, 1], [1, 2], [2, 0], [2, 3]], "model_type": "GAT"},),
    legacy_path="/api/gnn-inspect",
)
