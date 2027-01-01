"""Graph polynomials: exact characteristic, Laplacian and chromatic polynomials."""

from __future__ import annotations

from mathcore.graph.polynomials import graph_polynomials
from mathcore.provenance import Status
from mde.domains.contract import DomainPlugin, Workspace
from mde.domains.graph_exports import GRAPH_EXPORTS
from mde.domains.graph_input import parse_graph
from mde.models.polynomials import PolynomialsRequest, PolynomialsResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: PolynomialsRequest) -> PolynomialsResponse:
    graph = parse_graph(payload.input_type, payload.raw_data)
    result = graph_polynomials(graph)
    return PolynomialsResponse(
        **result.unwrap(),
        status="partial" if result.status is Status.PARTIAL else "ok",
        note=result.note,
        provenance=ProvenanceInfo.of(result),
    )


PLUGIN = DomainPlugin(
    id="polynomials",
    name="Graph Polynomials",
    summary="Exact characteristic, Laplacian and chromatic polynomials, spanning trees and chromatic number.",
    category="Algebraic Graph Theory",
    input_model=PolynomialsRequest,
    result_model=PolynomialsResponse,
    compute=compute,
    complete=lambda result: result.status == "ok",
    renderer="invariants-table",
    docs=(
        "Everything is computed over the integers, so every coefficient is the true value (they are returned as "
        "strings because they can exceed 2^53). The number of spanning trees is read off the Laplacian polynomial "
        "by the matrix-tree theorem. The chromatic polynomial is computed block by block; a block that is neither "
        "a cycle nor a clique is limited to 15 vertices, and larger ones make the result partial."
    ),
    cost_model="graph.polynomials",
    examples=(
        {"input_type": "edge_list", "raw_data": "0 1\n1 2\n2 3\n3 4\n4 0\n0 5\n1 6\n2 7\n3 8\n4 9\n5 7\n7 9\n9 6\n6 8\n8 5"},
        {"input_type": "formula", "raw_data": "C_7"},
        {"input_type": "formula", "raw_data": "G_3_4"},
    ),
    exports=GRAPH_EXPORTS,
    workspace=Workspace(label="Graph Polynomials", subtitle="Exact Algebraic Invariants", icon="℘", color="#B08FDB", order=90),
)
