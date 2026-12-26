"""Graph isomorphism: 1-WL colour refinement with an exact verdict."""

from __future__ import annotations

from mathcore.graph.isomorphism import compute_wl_test, exact_isomorphism
from mde.domains.contract import DomainPlugin, Workspace
from mde.domains.graph_input import parse_formula_or_edges
from mde.models.provenance import ProvenanceInfo
from mde.models.wl import WLRequest, WLResponse


def compute(payload: WLRequest) -> WLResponse:
    g1 = parse_formula_or_edges(payload.formula1)
    g2 = parse_formula_or_edges(payload.formula2)
    wl = compute_wl_test(g1, g2)
    steps1, steps2, indistinguishable = wl.unwrap()
    exact = exact_isomorphism(g1, g2, indistinguishable)
    # A skipped exact check (graphs too large) has no verdict; its note says why.
    verdict = exact.value.isomorphic if exact.value is not None else None
    method = exact.value.reason if exact.value is not None else exact.note
    return WLResponse(
        graph1_nodes=[{"id": n} for n in g1.nodes()],
        graph1_edges=[[u, v] for u, v in g1.edges()],
        graph2_nodes=[{"id": n} for n in g2.nodes()],
        graph2_edges=[[u, v] for u, v in g2.edges()],
        wl_steps1=steps1,
        wl_steps2=steps2,
        wl_indistinguishable=indistinguishable,
        is_isomorphic=verdict,
        isomorphism_method=method,
        provenance=ProvenanceInfo.combine(
            "1-WL colour refinement, then an exact isomorphism check",
            {"wl_indistinguishable": wl, "is_isomorphic": exact},
        ),
    )


PLUGIN = DomainPlugin(
    id="isomorphism",
    name="Weisfeiler-Lehman Graph Isomorphism",
    summary="Colour refinement on two graphs, then an exact VF2++ verdict when refinement cannot separate them.",
    category="Graph Isomorphism",
    input_model=WLRequest,
    result_model=WLResponse,
    compute=compute,
    complete=lambda result: result.is_isomorphic is not None,
    renderer="graph-pair",
    docs=(
        "Each graph is a formula (`C_6`) or an edge list. If 1-WL colour refinement separates the graphs they "
        "are certainly not isomorphic. If it does not, that proves nothing (C_6 and two triangles look alike to "
        "1-WL), so the exact verdict decides."
    ),
    cost_model="graph.isomorphism",
    examples=({"formula1": "C_6", "formula2": "0 1\n1 2\n2 0\n3 4\n4 5\n5 3"},),
    legacy_path="/api/process-wl",
    workspace=Workspace(label="Graph Isomorphism (WL Test)", subtitle="The Twin Test", icon="⋍", color="#D19E4A", order=80),
)
