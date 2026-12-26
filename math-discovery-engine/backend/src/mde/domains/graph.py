"""Graphs: spectra, homology and families."""

from __future__ import annotations

import logging
from typing import Any

from mathcore.provenance import Result
from mde.config import settings
from mde.domains.contract import DomainPlugin, Workspace
from mde.domains.graph_exports import GRAPH_EXPORTS
from mde.domains.graph_input import parse_graph, sorted_nodes
from mde.models.provenance import ProvenanceInfo
from mde.models.topology import MathRequest, MathResponse
from mde.services.topology import compute_full_topology, compute_metadata

log = logging.getLogger("math-engine.domains.graph")


def compute(payload: MathRequest) -> MathResponse:
    log.info("Graph request: input_type=%r, raw_data_length=%d", payload.input_type, len(payload.raw_data))
    graph = parse_graph(payload.input_type, payload.raw_data)
    results: dict[str, Result[Any]] = {}
    metadata = compute_metadata(graph, planarity_limit=settings.planarity_edge_limit, results=results)
    topology = compute_full_topology(graph, results)
    return MathResponse(
        nodes=sorted_nodes(graph),
        edges=[[u, v] for u, v in graph.edges()],
        metadata=metadata,
        topology=topology,
        provenance=ProvenanceInfo.combine("Graph invariants, each computed separately (see the parts)", results),
    )


PLUGIN = DomainPlugin(
    id="graph",
    name="Spectral Graph Theory & Simplicial Homology",
    summary="Laplacian spectra, Cheeger bounds, heat kernels, Betti numbers of the clique complex and graph families.",
    category="Topology & Networks",
    input_model=MathRequest,
    result_model=MathResponse,
    compute=compute,
    complete=lambda result: result.topology.homology_status == "computed",
    renderer="graph-3d",
    docs=(
        "Accepts an edge list (one `u v` pair per line), a formula (`K_5`, `C_6`, `P_10`, `S_6`, `B_4_2`, "
        "`G_4_5`, `ER_30_0.2` or `ER_30_0.2_7` with a seed) or node-link JSON. Returns the graph with its combinatorial and normalised "
        "Laplacian spectra, Fiedler vector, Cheeger bounds, heat-kernel signatures, Betti numbers of the clique "
        "complex, a family classification, and the Ihara zeta and Ollivier-Ricci summaries for small graphs."
    ),
    cost_model="graph.spectral",
    examples=(
        {"input_type": "edge_list", "raw_data": "0 1\n1 2\n2 3\n3 4\n4 0\n0 2"},
        {"input_type": "formula", "raw_data": "K_5"},
    ),
    legacy_path="/api/process-object",
    exports=GRAPH_EXPORTS,
    workspace=Workspace(label="Combinatorics", subtitle="Graphs & Networks", icon="⬡", color="#D19E4A", order=20),
)
