"""Frontiers: Ihara zeta functions, Ollivier-Ricci curvature and tropical curves."""

from __future__ import annotations

from mathcore.frontiers.ihara import compute_ihara_zeta
from mathcore.frontiers.ricci import compute_ollivier_ricci
from mathcore.frontiers.tropical import analyze_tropical_curve
from mde.domains.contract import DomainPlugin
from mde.domains.graph_input import parse_graph
from mde.models.frontiers import (
    IharaRequest,
    IharaResponse,
    RicciRequest,
    RicciResponse,
    TropicalRequest,
    TropicalResponse,
)
from mde.models.provenance import ProvenanceInfo

PETERSEN = "0 1\n1 2\n2 3\n3 4\n4 0\n0 5\n1 6\n2 7\n3 8\n4 9\n5 7\n7 9\n9 6\n6 8\n8 5"


def compute_ihara(payload: IharaRequest) -> IharaResponse:
    graph = parse_graph(payload.input_type, payload.raw_data)
    result = compute_ihara_zeta(graph)
    return IharaResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


def compute_ricci(payload: RicciRequest) -> RicciResponse:
    graph = parse_graph(payload.input_type, payload.raw_data)
    result = compute_ollivier_ricci(graph, alpha=payload.alpha)
    return RicciResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


def compute_tropical(payload: TropicalRequest) -> TropicalResponse:
    result = analyze_tropical_curve(payload.formula)
    return TropicalResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


IHARA = DomainPlugin(
    id="ihara",
    name="Ihara Zeta Function",
    summary="Bass determinant formula, zeta poles and a Ramanujan certificate for regular graphs.",
    category="Mathematical Frontiers",
    input_model=IharaRequest,
    result_model=IharaResponse,
    compute=compute_ihara,
    renderer="zeta-poles",
    docs=(
        "zeta_G(u)^-1 = (1 - u^2)^(|E| - |V|) det(I - Au + (D - I)u^2). Returns the polynomial's coefficients, "
        "its poles, and for regular graphs whether the graph is Ramanujan."
    ),
    cost_model="frontiers.ihara",
    examples=({"input_type": "edge_list", "raw_data": PETERSEN}, {"input_type": "formula", "raw_data": "K_4"}),
    legacy_path="/api/frontiers/ihara",
)

RICCI = DomainPlugin(
    id="ricci",
    name="Ollivier-Ricci Curvature",
    summary="Edge curvature by optimal transport between neighbourhoods; negative edges are bottlenecks.",
    category="Mathematical Frontiers",
    input_model=RicciRequest,
    result_model=RicciResponse,
    compute=compute_ricci,
    renderer="edge-curvature",
    docs=(
        "kappa(u, v) = 1 - W1(m_u, m_v), where m_x keeps mass alpha at x and spreads the rest over its "
        "neighbours. Each W1 is an exact linear programme."
    ),
    cost_model="frontiers.ricci",
    examples=({"input_type": "edge_list", "raw_data": "0 1\n1 2\n2 0\n2 3\n3 4\n4 5\n5 3", "alpha": 0.5},),
    legacy_path="/api/frontiers/ricci",
)

TROPICAL = DomainPlugin(
    id="tropical",
    name="Tropical Geometry",
    summary="Newton polygon, lattice points and tropical genus of a plane curve f(x, y) = 0.",
    category="Mathematical Frontiers",
    input_model=TropicalRequest,
    result_model=TropicalResponse,
    compute=compute_tropical,
    renderer="newton-polygon",
    docs=(
        "Accepts a polynomial in x and y. The genus of a smooth curve with this Newton polygon equals the number "
        "of interior lattice points (Baker's theorem), which is computed exactly."
    ),
    cost_model="frontiers.tropical",
    examples=({"formula": "y**2 - x**3 - x - 1"},),
    legacy_path="/api/frontiers/tropical",
)

PLUGINS = (IHARA, RICCI, TROPICAL)
