"""Certificates: a checkable proof for every yes/no invariant of a graph."""

from __future__ import annotations

from dataclasses import asdict

from mathcore.graph.certificates import graph_certificates
from mathcore.provenance import Status
from mde.domains.contract import DomainPlugin
from mde.domains.graph_input import parse_graph
from mde.models.certificates import CertificateInfo, CertificatesRequest, CertificatesResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: CertificatesRequest) -> CertificatesResponse:
    graph = parse_graph(payload.input_type, payload.raw_data)
    result = graph_certificates(graph)
    return CertificatesResponse(
        nodes=list(graph.nodes()),
        edges=[list(edge) for edge in graph.edges()],
        certificates=[CertificateInfo(**asdict(certificate)) for certificate in result.unwrap()],
        note=result.note,
        provenance=ProvenanceInfo.of(result),
    )


PLUGIN = DomainPlugin(
    id="certificates",
    name="Graph Certificates",
    summary="A short, checkable proof of every yes/no invariant: connected, acyclic, bipartite, Eulerian, regular, chordal, planar.",
    category="Combinatorics",
    input_model=CertificatesRequest,
    result_model=CertificatesResponse,
    compute=compute,
    complete=lambda result: result.provenance.status == Status.OK,
    renderer="invariants-table",
    docs=(
        "Each answer comes with a witness that settles it: a spanning tree or a set of vertices that no edge leaves, a "
        "two-colouring or an odd cycle, a drawing (the order of the edges around each vertex) or a subdivision of K5 or "
        "K3,3, and so on. Every witness is checked from the definition, by code that shares nothing with the search, "
        "before it is returned."
    ),
    examples=(
        {"input_type": "formula", "raw_data": "K_5"},
        {"input_type": "formula", "raw_data": "C_6"},
    ),
)
