"""
Regression suite for the Phase 0 findings that live in the mathematics:
security of the expression engine and mathematical correctness.

Each test pins down one finding from docs/AUDIT-AND-ARCHITECTURE.md so it
cannot silently come back. The HTTP-level half of the suite is in
backend/tests/test_phase0_safety.py.
"""

from __future__ import annotations

import time

import networkx as nx
import numpy as np
import pytest

from mathcore.circuit.boolean import parse_boolean_circuit
from mathcore.expressions import ExpressionError, evaluate, parse_expression, polynomial_degree, to_sympy
from mathcore.graph.families import classify_graph
from mathcore.graph.homology import compute_simplicial_homology
from mathcore.graph.isomorphism import compute_wl_test, exact_isomorphism
from mathcore.graph.parsing import parse_formula
from mathcore.graph.saliency import compute_structural_saliency
from mathcore.knot.torus import compute_alexander_polynomial
from mathcore.provenance import Status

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
    wl = compute_wl_test(g1, g2).unwrap()
    assert wl.indistinguishable is True
    verdict = exact_isomorphism(g1, g2, wl.indistinguishable).unwrap()
    assert verdict.isomorphic is False and "VF2++" in verdict.reason and verdict.mapping is None


def test_exact_isomorphism_returns_a_checkable_bijection():
    g1 = nx.petersen_graph()
    perm = dict(zip(g1.nodes(), [3, 7, 1, 9, 0, 5, 2, 8, 6, 4], strict=True))
    g2 = nx.relabel_nodes(g1, perm)
    verdict = exact_isomorphism(g1, g2, True).unwrap()
    assert verdict.isomorphic is True
    mapping = verdict.mapping
    assert sorted(mapping) == sorted(g1) and sorted(mapping.values()) == sorted(g2)
    assert all(g2.has_edge(mapping[u], mapping[v]) for u, v in g1.edges())


def test_exact_isomorphism_skips_large_graphs():
    big = nx.cycle_graph(200)
    result = exact_isomorphism(big, big, True)
    assert result.status is Status.SKIPPED and result.value is None and "skipped" in result.note


# --------------------------------------------------------------------------------------------
# 0.3  Saliency is deterministic and never silently all-zero
# --------------------------------------------------------------------------------------------

def test_structural_saliency_is_closed_form_and_deterministic():
    G = nx.barbell_graph(4, 2)
    first = compute_structural_saliency(G).unwrap()
    assert all(compute_structural_saliency(G).value == first for _ in range(5))
    # The value the old random GCN produced on its non-degenerate draws (audit, section 1.1).
    assert [first[v] for v in G.nodes()] == [0.318, 0.318, 0.318, 1.0, 0.0, 0.0, 1.0, 0.318, 0.318, 0.318]


def test_structural_saliency_explains_uniform_graphs():
    result = compute_structural_saliency(nx.cycle_graph(7))
    assert set(result.unwrap().values()) == {0.0} and "Uniform" in result.note


# --------------------------------------------------------------------------------------------
# 0.4  Failures are reported, never converted into plausible values
# --------------------------------------------------------------------------------------------

def test_alexander_polynomial_known_values():
    assert compute_alexander_polynomial(3, 2).value == "t**2 - t + 1"
    assert compute_alexander_polynomial(5, 2).value == "t**4 - t**3 + t**2 - t + 1"
    assert compute_alexander_polynomial(1, 7).value == "1"
    with pytest.raises(ValueError, match="gcd"):
        compute_alexander_polynomial(2, 4)


def test_homology_failure_raises_instead_of_guessing(monkeypatch):
    def boom(*_args, **_kwargs):
        raise np.linalg.LinAlgError("forced")
    monkeypatch.setattr(np.linalg, "svd", boom)
    prism = nx.Graph([(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3), (0, 3), (1, 4), (2, 5)])  # b1 = 2, two triangles
    with pytest.raises(np.linalg.LinAlgError):
        compute_simplicial_homology(prism)


def test_homology_handles_mixed_node_labels():
    G = nx.Graph([(0, "a"), ("a", "b"), ("b", 0), ("b", 1)])
    result = compute_simplicial_homology(G)
    assert result.ok and result.unwrap()["betti_numbers"] == [1, 0, 0]


def test_homology_known_values():
    # Octahedron = 2-sphere: b = (1, 0, 1). Cycle C_5: b = (1, 1, 0). K_4 (solid tetrahedron): (1, 0, 0).
    assert compute_simplicial_homology(nx.octahedral_graph()).unwrap()["betti_numbers"] == [1, 0, 1]
    assert compute_simplicial_homology(nx.cycle_graph(5)).unwrap()["betti_numbers"] == [1, 1, 0]
    assert compute_simplicial_homology(nx.complete_graph(4)).unwrap()["betti_numbers"] == [1, 0, 0]


def test_girth_is_exact_not_cycle_basis_minimum():
    G = nx.gnm_random_graph(14, 22, seed=55)  # cycle-basis minimum is 4 here; the true girth is 3
    assert min(map(len, nx.cycle_basis(G))) == 4
    assert classify_graph(G).unwrap()["girth"] == nx.girth(G) == 3


def test_ricci_lp_failure_raises(monkeypatch):
    import mathcore.frontiers.ricci as ricci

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
    assert _root_gate(parse_boolean_circuit(formula).unwrap()) == root


def test_circuit_fan_in_and_parentheses():
    flat = parse_boolean_circuit("a & b & c").unwrap()
    grouped = parse_boolean_circuit("(a & b) & c").unwrap()
    assert flat["invariants"]["num_gates"] == 1 and flat["invariants"]["max_fan_in"] == 3
    assert grouped["invariants"]["num_gates"] == 2 and grouped["invariants"]["depth"] == 2


def test_circuit_ids_are_deterministic():
    assert parse_boolean_circuit("a & (b | c)").value == parse_boolean_circuit("a & (b | c)").value


@pytest.mark.parametrize("formula", ["a b", "(a & b", "a &", "& a", "a $ b", "(" * 150 + "a" + ")" * 150, "a|" * 1100])
def test_circuit_malformed_input_raises(formula):
    with pytest.raises(ValueError):
        parse_boolean_circuit(formula)


# --------------------------------------------------------------------------------------------
# 0.5 / 0.6  Inputs are bounded before work begins
# --------------------------------------------------------------------------------------------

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
    assert result.status is Status.SKIPPED and result.value is None and "not attempted" in result.note


def test_erdos_renyi_formula_is_deterministic():
    a, b = parse_formula("ER_30_0.2"), parse_formula("ER_30_0.2")
    assert sorted(a.edges()) == sorted(b.edges())
    assert sorted(parse_formula("ER_30_0.2_7").edges()) != sorted(a.edges())
