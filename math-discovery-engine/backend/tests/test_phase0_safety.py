"""
Phase 0 regression suite: security and mathematical correctness.

Each test pins down one finding from docs/AUDIT-AND-ARCHITECTURE.md so it
cannot silently come back.
"""

from __future__ import annotations

import inspect
import time

import networkx as nx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from mde.app import app
from mde.expressions import ExpressionError, evaluate, parse_expression, polynomial_degree, to_sympy
from mde.parsers import parse_formula
from mde.services.circuits import parse_boolean_circuit
from mde.services.classifier import classify_graph
from mde.services.gnn import compute_gnn_comparison
from mde.services.graph_invariants import compute_simplicial_homology, compute_structural_saliency
from mde.services.knots import compute_alexander_polynomial
from mde.services.wl import compute_wl_test, exact_isomorphism

# --------------------------------------------------------------------------------------------
# 0.1  No user formula reaches eval (was: RCE via sympy.sympify)
# --------------------------------------------------------------------------------------------

INJECTIONS = [
    "__import__('os').system('echo pwned')",
    "__import__('sys').version_info[0]",
    "open('secrets.txt').read()",
    "x.__class__.__bases__",
    "(lambda: 1)()",
    "[c for c in ()]",
    "getattr(x, 'real')",
    "exec('1')",
    "x if y else z",
    "'abc'",
    "sin(x, y)",
    "sin(x=1)",
]


@pytest.mark.parametrize("payload", INJECTIONS)
def test_expression_parser_rejects_code(payload):
    with pytest.raises(ExpressionError):
        parse_expression(payload, ("x", "y", "z", "t"))


@pytest.mark.parametrize("payload", INJECTIONS)
def test_algebraic_endpoint_rejects_code(client, payload):
    assert client.post("/api/process-algebraic", json={"formula": payload, "resolution": 12}).status_code == 400


@pytest.mark.parametrize("payload", INJECTIONS)
def test_tropical_endpoint_rejects_code(client, payload):
    assert client.post("/api/frontiers/tropical", json={"formula": payload}).status_code == 400


@pytest.mark.parametrize("payload", INJECTIONS[:4])
def test_manifold_custom_expressions_reject_code(client, payload):
    body = {"shape": "Custom", "expr_x": payload, "expr_y": "v", "expr_z": "u", "u_min": 0, "u_max": 1, "v_min": 0, "v_max": 1}
    assert client.post("/api/process-manifold", json=body).status_code == 400


def test_injected_code_has_no_side_effect(client, tmp_path):
    marker = tmp_path / "pwned.txt"
    payload = f"__import__('pathlib').Path(r'{marker}').write_text('x')"
    client.post("/api/process-algebraic", json={"formula": payload, "resolution": 12})
    client.post("/api/frontiers/tropical", json={"formula": payload})
    assert not marker.exists()


@pytest.mark.parametrize("payload", ["2**2**2**2**2", "exp(1000)", "10**200", "(10**60)**60", "1/0", "sqrt(-1)"])
def test_constant_blowups_are_rejected(payload):
    with pytest.raises(ExpressionError):
        parse_expression(payload, ("x",))


def test_expression_engine_semantics():
    e = parse_expression("x^2 + 2*x*y - sin(pi*z) / 4", ("x", "y", "z"))
    assert str(to_sympy(e).expand()) == "x**2 + 2*x*y - sin(pi*z)/4"
    value = evaluate(e, {"x": np.array([1.0]), "y": 2.0, "z": 0.5})
    assert np.allclose(value, [1 + 4 - 0.25])
    assert polynomial_degree(parse_expression("(x + y)**3 * z", ("x", "y", "z"))) == 4
    assert polynomial_degree(parse_expression("x / y", ("x", "y"))) is None
    assert polynomial_degree(parse_expression("sin(x)", ("x",))) is None
    assert to_sympy(parse_expression("0.1*x", ("x",))).as_coeff_Mul()[0] == to_sympy(parse_expression("x/10", ("x",))).as_coeff_Mul()[0]


def test_algebraic_still_finds_cone_apex(client):
    data = client.post("/api/process-algebraic", json={"formula": "x^2 + y^2 - z^2", "resolution": 15}).json()
    assert data["symbolic_status"] == "complete"
    assert {"x": "0", "y": "0", "z": "0"} in data["exact_singularities"]


def test_algebraic_reports_skipped_symbolic_analysis(client):
    data = client.post("/api/process-algebraic", json={"formula": "sin(x) + y^2 + z^2 - 1", "resolution": 15}).json()
    assert data["symbolic_status"] == "partial"
    assert data["grobner_basis"] == []
    assert "not a polynomial" in data["symbolic_note"]


# --------------------------------------------------------------------------------------------
# 0.2  WL never claims isomorphism it has not proved
# --------------------------------------------------------------------------------------------

def _shrikhande() -> nx.Graph:
    G = nx.Graph()
    steps = [(1, 0), (3, 0), (0, 1), (0, 3), (1, 1), (3, 3)]
    for a in range(4):
        for b in range(4):
            for da, db in steps:
                G.add_edge((a, b), ((a + da) % 4, (b + db) % 4))
    return G


@pytest.mark.parametrize(
    "g1, g2",
    [
        (nx.cycle_graph(6), nx.disjoint_union(nx.cycle_graph(3), nx.cycle_graph(3))),
        (_shrikhande(), nx.cartesian_product(nx.complete_graph(4), nx.complete_graph(4))),
    ],
    ids=["C6-vs-2C3", "Shrikhande-vs-rook4x4"],
)
def test_wl_indistinguishable_non_isomorphic_pairs(g1, g2):
    _s1, _s2, indistinguishable = compute_wl_test(g1, g2)
    assert indistinguishable is True
    verdict, method = exact_isomorphism(g1, g2, indistinguishable)
    assert verdict is False and "VF2++" in method


def test_wl_endpoint_reports_c6_vs_two_triangles_correctly(client):
    data = client.post("/api/process-wl", json={"formula1": "C_6", "formula2": "0 1\n1 2\n2 0\n3 4\n4 5\n5 3"}).json()
    assert data["wl_indistinguishable"] is True
    assert data["is_isomorphic"] is False


def test_wl_endpoint_confirms_true_isomorphism(client):
    data = client.post("/api/process-wl", json={"formula1": "C_6", "formula2": "0 3\n3 1\n1 4\n4 2\n2 5\n5 0"}).json()
    assert data["wl_indistinguishable"] is True and data["is_isomorphic"] is True


# --------------------------------------------------------------------------------------------
# 0.3  Saliency is deterministic and never silently all-zero
# --------------------------------------------------------------------------------------------

def test_structural_saliency_is_closed_form_and_deterministic():
    G = nx.barbell_graph(4, 2)
    first = compute_structural_saliency(G)["scores"]
    assert all(compute_structural_saliency(G)["scores"] == first for _ in range(5))
    # The value the old random GCN produced on its non-degenerate draws (audit, section 1.1).
    assert [first[v] for v in G.nodes()] == [0.318, 0.318, 0.318, 1.0, 0.0, 0.0, 1.0, 0.318, 0.318, 0.318]


def test_structural_saliency_explains_uniform_graphs():
    result = compute_structural_saliency(nx.cycle_graph(7))
    assert set(result["scores"].values()) == {0.0} and "Uniform" in result["note"]


@pytest.mark.parametrize("model", ["GCN", "GAT", "GraphSAGE"])
def test_gnn_playground_is_reproducible_and_not_degenerate(model):
    G = nx.lollipop_graph(5, 3)
    runs = [compute_gnn_comparison(G, model) for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]
    assert runs[0]["saliency_status"] == "computed"
    assert max(runs[0]["saliency_scores"].values()) == 1.0
    if model == "GAT":
        weights = {round(a["weight"], 4) for a in runs[0]["attention_weights"]}
        assert len(weights) > 3, "attention must not be the uniform 1/degree it was with constant features"


def test_topology_endpoint_reports_saliency_method(client):
    topology = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "B_4_2"}).json()["topology"]
    assert "random-walk" in topology["saliency_method"]
    assert max(topology["saliency_scores"].values()) == 1.0


# --------------------------------------------------------------------------------------------
# 0.4  Failures are reported, never converted into plausible values
# --------------------------------------------------------------------------------------------

def test_alexander_polynomial_known_values():
    assert compute_alexander_polynomial(3, 2) == "t**2 - t + 1"
    assert compute_alexander_polynomial(5, 2) == "t**4 - t**3 + t**2 - t + 1"
    assert compute_alexander_polynomial(1, 7) == "1"
    with pytest.raises(ArithmeticError):
        compute_alexander_polynomial(2, 4)


def test_torus_link_is_not_reported_as_a_knot(client):
    response = client.post("/api/process-knot", json={"formula": "T_2_4"})
    assert response.status_code == 400 and "link" in response.json()["detail"]


def test_homology_failure_is_reported_not_guessed(monkeypatch):
    def boom(*_args, **_kwargs):
        raise np.linalg.LinAlgError("forced")
    monkeypatch.setattr(np.linalg, "matrix_rank", boom)
    result = compute_simplicial_homology(nx.complete_graph(5))
    assert result["homology_status"] == "failed" and result["betti_numbers"] is None


def test_homology_handles_mixed_node_labels():
    G = nx.Graph([(0, "a"), ("a", "b"), ("b", 0), ("b", 1)])
    result = compute_simplicial_homology(G)
    assert result["homology_status"] == "computed" and result["betti_numbers"] == [1, 0, 0]


def test_homology_known_values():
    # Octahedron = 2-sphere: b = (1, 0, 1). Cycle C_5: b = (1, 1, 0). K_4 (solid tetrahedron): (1, 0, 0).
    assert compute_simplicial_homology(nx.octahedral_graph())["betti_numbers"] == [1, 0, 1]
    assert compute_simplicial_homology(nx.cycle_graph(5))["betti_numbers"] == [1, 1, 0]
    assert compute_simplicial_homology(nx.complete_graph(4))["betti_numbers"] == [1, 0, 0]


def test_girth_is_exact_not_cycle_basis_minimum():
    G = nx.gnm_random_graph(14, 22, seed=55)  # cycle-basis minimum is 4 here; the true girth is 3
    assert min(map(len, nx.cycle_basis(G))) == 4
    assert classify_graph(G)["girth"] == nx.girth(G) == 3


def test_ricci_lp_failure_raises(monkeypatch):
    import mde.services.ricci as ricci

    class Failed:
        success = False
        message = "forced"
    monkeypatch.setattr(ricci, "linprog", lambda *a, **k: Failed())
    with pytest.raises(RuntimeError):
        ricci.compute_ollivier_ricci(nx.cycle_graph(4))


# --------------------------------------------------------------------------------------------
# Circuit precedence (was: borrowed Python precedence, so AND XOR parsed wrongly)
# --------------------------------------------------------------------------------------------

def _root_gate(result) -> str:
    sources = {u for u, _v in result["edges"]}
    roots = [n["gate_type"] for n in result["nodes"] if n["id"] not in sources]
    assert len(roots) == 1
    return roots[0]


@pytest.mark.parametrize(
    "formula, root",
    [
        ("a AND b XOR c", "XOR"),
        ("a XOR b AND c", "XOR"),
        ("a | b & c", "OR"),
        ("a ^ b | c", "OR"),
        ("~a & b", "AND"),
        ("NOT (a OR b)", "NOT"),
        ("(x1 & x2) | (~x3 & x4)", "OR"),
    ],
)
def test_circuit_precedence(formula, root):
    assert _root_gate(parse_boolean_circuit(formula)) == root


def test_circuit_fan_in_and_parentheses():
    flat = parse_boolean_circuit("a & b & c")
    grouped = parse_boolean_circuit("(a & b) & c")
    assert flat["invariants"]["num_gates"] == 1 and flat["invariants"]["max_fan_in"] == 3
    assert grouped["invariants"]["num_gates"] == 2 and grouped["invariants"]["depth"] == 2


def test_circuit_ids_are_deterministic():
    assert parse_boolean_circuit("a & (b | c)") == parse_boolean_circuit("a & (b | c)")


@pytest.mark.parametrize("formula", ["a b", "(a & b", "a &", "& a", "a $ b", "(" * 150 + "a" + ")" * 150])
def test_circuit_malformed_input_is_400(client, formula):
    assert client.post("/api/process-circuit", json={"formula": formula}).status_code == 400


# --------------------------------------------------------------------------------------------
# 0.5 / 0.6  Inputs are bounded before work begins
# --------------------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "path, body",
    [
        ("/api/process-algebraic", {"formula": "x", "resolution": 2000}),
        ("/api/process-algebraic", {"formula": "x" * 5000}),
        ("/api/process-tda", {"num_points": 10**6}),
        ("/api/process-batch", {"num_samples": 10**6}),
        ("/api/process-manifold", {"shape": "Sphere", "resolution": 1000}),
        ("/api/process-manifold", {"shape": "Klein"}),
        ("/api/frontiers/ricci", {"raw_data": "0 1", "alpha": 1.5}),
        ("/api/gnn-inspect", {"nodes": list(range(10_000)), "edges": []}),
        ("/api/process-circuit", {"formula": "a|" * 5000 + "a"}),
        ("/api/process-object", {"input_type": "edge_list", "raw_data": "0 1\n" * 300_000}),
    ],
)
def test_oversized_requests_are_rejected(client, path, body):
    assert client.post(path, json=body).status_code == 422


@pytest.mark.parametrize("formula", ["G_400_400", "K_142", "ER_100000_0.5", "S_5000", "B_800_10"])
def test_formula_graphs_are_rejected_before_construction(formula):
    start = time.perf_counter()
    with pytest.raises(ValueError, match="limits"):
        parse_formula(formula)
    assert time.perf_counter() - start < 0.05


def test_dense_homology_is_skipped_fast():
    start = time.perf_counter()
    result = compute_simplicial_homology(nx.complete_graph(25))
    assert time.perf_counter() - start < 0.5
    assert result["homology_status"] == "skipped" and result["betti_numbers"] is None


def test_dense_graph_endpoint_reports_skipped_homology(client):
    start = time.perf_counter()
    response = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "K_25"})
    assert response.status_code == 200 and time.perf_counter() - start < 5
    topology = response.json()["topology"]
    assert topology["homology_status"] == "skipped" and topology["betti_numbers"] is None


def test_erdos_renyi_formula_is_deterministic():
    a, b = parse_formula("ER_30_0.2"), parse_formula("ER_30_0.2")
    assert sorted(a.edges()) == sorted(b.edges())
    assert sorted(parse_formula("ER_30_0.2_7").edges()) != sorted(a.edges())


# --------------------------------------------------------------------------------------------
# 0.7  No CPU work on the event loop
# --------------------------------------------------------------------------------------------

def test_no_async_route_handlers_except_streaming():
    async_routes = sorted(
        route.path for route in app.routes
        if getattr(route, "endpoint", None) is not None and inspect.iscoroutinefunction(route.endpoint)
        and route.path.startswith(("/api", "/health"))
    )
    assert async_routes == ["/api/stream-batch"]


# --------------------------------------------------------------------------------------------
# 0.8  Internal errors expose a reference id, never exception text
# --------------------------------------------------------------------------------------------

def test_internal_errors_do_not_leak_details(monkeypatch):
    import mde.routes.topology

    def explode(_graph):
        raise RuntimeError(r"secret internal detail C:\srv\engine\topology.py")
    monkeypatch.setattr(mde.routes.topology, "compute_full_topology", explode)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "C_5"})
    assert response.status_code == 500
    body = response.json()
    assert "secret" not in response.text and "topology.py" not in response.text
    assert len(body["error_id"]) == 12 and body["error_id"] in body["detail"]


def test_narrator_handles_skipped_homology(client):
    result = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "K_25"}).json()
    response = client.post("/api/narrate", json={"domain": "topology", "invariants": result})
    assert response.status_code == 200
    assert "not computed" in response.json()["summary"]
