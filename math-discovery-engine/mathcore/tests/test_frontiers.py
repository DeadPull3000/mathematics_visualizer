"""
Mathematical frontiers:
- Ihara zeta function and the graph Riemann hypothesis
- Ollivier-Ricci curvature via optimal transport
- Tropical geometry: Newton polygon and Pick's theorem genus
"""

import networkx as nx
import pytest

from mathcore.frontiers.ihara import MAX_IHARA_NODES, compute_ihara_zeta
from mathcore.frontiers.ricci import MAX_RICCI_EDGES, compute_ollivier_ricci
from mathcore.frontiers.tropical import analyze_tropical_curve
from mathcore.provenance import Exactness, Status


def test_ihara_zeta_petersen_graph():
    """Verify Bass polynomial and Ramanujan expander status for the Petersen graph."""
    G = nx.petersen_graph()
    res = compute_ihara_zeta(G).unwrap()

    assert res["num_vertices"] == 10
    assert res["num_edges"] == 15
    assert res["cyclomatic_rank"] == 6  # Betti 1
    assert res["is_regular"] is True
    assert res["degree"] == 3.0
    assert res["is_ramanujan"] is True
    assert abs(res["ramanujan_bound"] - 2.8284) < 1e-3
    assert abs(res["critical_radius"] - 0.7071) < 1e-3
    assert res["lambda_2"] <= res["ramanujan_bound"]
    assert res["poles_count"] > 0
    assert "mathbf{Z}" in res["latex_formula"]


def test_ollivier_ricci_barbell_graph():
    """Verify Ollivier-Ricci curvature correctly flags bridge as negative bottleneck."""
    G = nx.Graph()
    # Triangle 1
    G.add_edges_from([(0, 1), (1, 2), (2, 0)])
    # Triangle 2
    G.add_edges_from([(3, 4), (4, 5), (5, 3)])
    # Bridge
    G.add_edge(2, 3)

    res = compute_ollivier_ricci(G).unwrap()
    assert len(res["edges"]) == 7
    assert len(res["bottlenecks"]) >= 1
    # Check that bridge (2, 3) has negative curvature
    bridge_edge = next(e for e in res["edges"] if (e["u"] == 2 and e["v"] == 3) or (e["u"] == 3 and e["v"] == 2))
    assert bridge_edge["curvature"] < 0.0
    assert bridge_edge["type"] == "bottleneck"

    # Check that triangle edge has positive curvature
    tri_edge = next(e for e in res["edges"] if (e["u"] == 0 and e["v"] == 1) or (e["u"] == 1 and e["v"] == 0))
    assert tri_edge["curvature"] > 0.0
    assert tri_edge["type"] == "cluster"


def test_tropical_geometry_elliptic_curve():
    """Verify Newton polygon and genus 1 for Weierstrass elliptic curve."""
    formula = "y**2 - x**3 - x - 1"
    res = analyze_tropical_curve(formula).unwrap()

    assert res["area"] == 3.0
    assert res["boundary_points_count"] == 6
    assert res["tropical_genus"] == 1  # Elliptic curve genus = 1!
    assert [1, 1] in res["interior_lattice_points"]
    assert "g_{\\text{trop}} = 1" in res["latex_summary"]


def test_tropical_geometry_quartic_curve():
    """Verify degree 4 Fermat curve has genus 3."""
    formula = "x**4 + y**4 - 1"
    res = analyze_tropical_curve(formula).unwrap()

    assert res["area"] == 8.0
    assert res["boundary_points_count"] == 12
    assert res["tropical_genus"] == 3  # (4-1)(4-2)/2 = 3


def test_size_budgets_skip_instead_of_raising():
    ihara = compute_ihara_zeta(nx.cycle_graph(MAX_IHARA_NODES + 1))
    assert ihara.status is Status.SKIPPED and ihara.value is None and str(MAX_IHARA_NODES) in ihara.note
    with pytest.raises(ValueError, match="limited to"):
        ihara.unwrap()
    ricci = compute_ollivier_ricci(nx.complete_graph(46))  # 1,035 edges
    assert ricci.status is Status.SKIPPED and str(MAX_RICCI_EDGES) in ricci.note


def test_ricci_rejects_invalid_idleness():
    with pytest.raises(ValueError, match="alpha"):
        compute_ollivier_ricci(nx.path_graph(3), alpha=1.0)


@pytest.mark.parametrize("formula", ["sin(x)", "x/y", "0", "x**31 + y"])
def test_tropical_rejects_non_polynomials(formula):
    with pytest.raises(ValueError):
        analyze_tropical_curve(formula)


def test_tropical_provenance_separates_exact_lattice_from_numeric_corners():
    result = analyze_tropical_curve("x**3 + y**3 + 1 + x*y")
    parts = result.provenance.parts
    assert parts["tropical_genus"].exactness is Exactness.EXACT
    assert parts["corner_vertices"].exactness is Exactness.NUMERIC
    assert result.provenance.exactness is Exactness.NUMERIC
    assert result.unwrap()["tropical_genus"] == 1


@pytest.mark.parametrize("formula", ["x + y", "x + x**2 + x**3"])
def test_tropical_degenerate_newton_polygons_have_genus_zero(formula):
    value = analyze_tropical_curve(formula).unwrap()
    assert value["area"] == 0.0 and value["tropical_genus"] == 0 and value["interior_lattice_points"] == []
