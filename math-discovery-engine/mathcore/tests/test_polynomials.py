"""
Graph polynomials: known closed forms, and properties checked against
independent computations (brute-force colouring counts, exact determinants).
"""

from __future__ import annotations

import itertools
import math

import networkx as nx
import pytest
import sympy as sp
from hypothesis import given
from hypothesis import strategies as st

from mathcore.graph import polynomials as gp
from mathcore.provenance import Exactness, Status

x = sp.symbols("x")


def as_expr(coefficients: list[int]) -> sp.Expr:
    return sp.Poly(list(reversed(coefficients)), x).as_expr()


def brute_force_colourings(G: nx.Graph, k: int) -> int:
    nodes = list(G.nodes())
    index = {v: i for i, v in enumerate(nodes)}
    edges = [(index[u], index[v]) for u, v in G.edges()]
    return sum(all(c[u] != c[v] for u, v in edges) for c in itertools.product(range(k), repeat=len(nodes)))


@st.composite
def small_graphs(draw, max_nodes: int = 7) -> nx.Graph:
    n = draw(st.integers(min_value=1, max_value=max_nodes))
    pairs = list(itertools.combinations(range(n), 2))
    chosen = draw(st.lists(st.sampled_from(pairs), unique=True)) if pairs else []
    G = nx.empty_graph(n)
    G.add_edges_from(chosen)
    return G


# --- known answers -------------------------------------------------------------------------------------------


def test_petersen_graph():
    result = gp.graph_polynomials(nx.petersen_graph())
    assert result.status is Status.OK and result.provenance.exactness is Exactness.EXACT
    value = result.value
    char = sp.Poly([int(c) for c in value["characteristic_polynomial"]["coefficients"]], x)
    assert sp.expand(char.as_expr() - (x - 3) * (x - 1) ** 5 * (x + 2) ** 4) == 0
    assert value["spanning_trees"] == "2000"
    assert value["chromatic_number"] == 3
    chromatic = sp.Poly([int(c) for c in value["chromatic_polynomial"]["coefficients"]], x).as_expr()
    known = x * (x - 1) * (x - 2) * (x**7 - 12 * x**6 + 67 * x**5 - 230 * x**4 + 529 * x**3 - 814 * x**2 + 775 * x - 352)
    assert sp.expand(chromatic - known) == 0
    assert chromatic.subs(x, 3) == 120  # the Petersen graph has 120 proper 3-colourings
    assert value["characteristic_polynomial"]["factored_latex"] == (
        r"\left(x + 2\right)^{4} \left(x - 1\right)^{5} \left(x - 3\right)"
    )


@pytest.mark.parametrize("n", range(1, 11))
def test_cayley_formula_for_complete_graphs(n):
    expected = n ** (n - 2) if n >= 2 else 1  # K_1 has one (empty) spanning tree
    assert gp.graph_polynomials(nx.complete_graph(n)).value["spanning_trees"] == str(expected)


@pytest.mark.parametrize(("m", "n"), [(1, 1), (2, 3), (3, 3), (3, 5), (4, 6)])
def test_spanning_trees_of_complete_bipartite_graphs(m, n):
    value = gp.graph_polynomials(nx.complete_bipartite_graph(m, n)).value
    assert value["spanning_trees"] == str(m ** (n - 1) * n ** (m - 1))


def test_spanning_tree_counts_beyond_float_precision_are_exact():
    count = int(gp.graph_polynomials(nx.complete_graph(60)).value["spanning_trees"])
    assert count == 60**58 and count > 2**53


@pytest.mark.parametrize("n", range(3, 16))
def test_cycle_closed_form_agrees_with_the_subset_programme(n):
    cycle = nx.cycle_graph(n)
    closed = gp._block_polynomial(cycle)
    assert closed == gp._block_by_partitions(cycle)
    assert sp.expand(as_expr(closed) - ((x - 1) ** n + (-1) ** n * (x - 1))) == 0


@pytest.mark.parametrize("n", range(1, 9))
def test_complete_graphs_have_falling_factorial_chromatic_polynomials(n):
    expected = sp.expand(math.prod((x - i for i in range(n)), start=sp.Integer(1)))
    assert sp.expand(as_expr(gp.chromatic_polynomial(nx.complete_graph(n))) - expected) == 0
    assert gp.chromatic_polynomial(nx.complete_graph(n)) == gp._block_by_partitions(nx.complete_graph(n))


@pytest.mark.parametrize("seed", range(4))
def test_trees_have_chromatic_polynomial_x_times_x_minus_one_to_the_n_minus_one(seed):
    tree = nx.random_labeled_tree(12, seed=seed)
    assert sp.expand(as_expr(gp.chromatic_polynomial(tree)) - x * (x - 1) ** 11) == 0


def test_edgeless_graphs():
    for n in range(4):
        value = gp.graph_polynomials(nx.empty_graph(n)).value
        assert value["characteristic_polynomial"]["coefficients"] == ["1"] + ["0"] * n
        assert value["chromatic_polynomial"]["coefficients"] == ["1"] + ["0"] * n
        assert value["chromatic_number"] == (1 if n else 0)
        assert value["spanning_trees"] == ("1" if n == 1 else "0")


def test_string_labels_and_isolated_vertices():
    G = nx.Graph([("a", "b"), ("b", "c")])
    G.add_node("lonely")
    value = gp.graph_polynomials(G).value
    assert value["num_vertices"] == 4 and value["spanning_trees"] == "0"
    assert sp.expand(sp.Poly([int(c) for c in value["chromatic_polynomial"]["coefficients"]], x).as_expr()
                     - x * x * (x - 1) ** 2) == 0


def test_self_loops_are_ignored_and_reported():
    G = nx.Graph([(0, 0), (0, 1)])
    result = gp.graph_polynomials(G)
    assert result.status is Status.OK and "self-loop" in result.note
    assert result.value["num_edges"] == 1 and result.value["chromatic_number"] == 2
    with pytest.raises(ValueError, match="self-loops"):
        gp.chromatic_polynomial(G)


# --- budgets ---------------------------------------------------------------------------------------------------


def test_a_large_block_skips_only_the_chromatic_polynomial():
    G = nx.random_regular_graph(3, gp.MAX_CHROMATIC_BLOCK + 1, seed=1)  # 2-connected, neither cycle nor clique
    assert nx.is_biconnected(G)
    result = gp.graph_polynomials(G)
    assert result.status is Status.PARTIAL
    assert result.value["chromatic_polynomial"] is None and result.value["chromatic_number"] is None
    assert str(gp.MAX_CHROMATIC_BLOCK) in result.note
    assert result.value["characteristic_polynomial"]["degree"] == gp.MAX_CHROMATIC_BLOCK + 1


def test_large_cycles_and_cliques_use_closed_forms_beyond_the_block_limit():
    assert gp.chromatic_polynomial(nx.cycle_graph(40)) is not None
    assert gp.chromatic_polynomial(nx.complete_graph(30)) is not None


def test_graphs_over_the_vertex_limit_are_skipped():
    result = gp.graph_polynomials(nx.path_graph(gp.MAX_VERTICES + 1))
    assert result.status is Status.SKIPPED and result.value is None
    assert str(gp.MAX_VERTICES) in result.note


@pytest.mark.parametrize("graph", [nx.DiGraph([(0, 1)]), nx.MultiGraph([(0, 1), (0, 1)])])
def test_directed_and_multigraphs_are_refused(graph):
    with pytest.raises(ValueError, match="simple undirected"):
        gp.graph_polynomials(graph)


def test_characteristic_polynomial_needs_a_square_matrix():
    with pytest.raises(ValueError, match="square"):
        gp.characteristic_polynomial([[1, 2]])
    assert gp.characteristic_polynomial([]) == [1]


# --- properties --------------------------------------------------------------------------------------------------


@given(small_graphs())
def test_chromatic_polynomial_counts_colourings(G):
    p = gp.chromatic_polynomial(G)
    for k in range(4):
        assert gp.evaluate(p, k) == brute_force_colourings(G, k)


@given(small_graphs(max_nodes=8))
def test_block_decomposition_agrees_with_the_whole_graph_programme(G):
    assert gp.chromatic_polynomial(G) == gp._block_by_partitions(G)


@given(small_graphs(max_nodes=9))
def test_chromatic_polynomial_coefficients(G):
    n, m = G.number_of_nodes(), G.number_of_edges()
    p = gp.chromatic_polynomial(G)
    assert len(p) == n + 1 and p[n] == 1 and p[n - 1] == -m
    # Coefficients alternate in sign, and the lowest non-zero one is at x^(number of components).
    components = nx.number_connected_components(G)
    assert all(c == 0 for c in p[:components]) and p[components] != 0
    assert all(c * (-1) ** (n - i) >= 0 for i, c in enumerate(p))


@given(small_graphs(max_nodes=9))
def test_chromatic_number_is_consistent(G):
    chi = gp.chromatic_number(gp.chromatic_polynomial(G))
    max_degree = max((d for _, d in G.degree()), default=0)
    assert 1 <= chi <= max_degree + 1
    assert (chi <= 2) == nx.is_bipartite(G)


@given(small_graphs(max_nodes=9))
def test_characteristic_polynomial_counts_edges_and_triangles(G):
    n, m = G.number_of_nodes(), G.number_of_edges()
    triangles = sum(nx.triangles(G).values()) // 3
    adjacency = nx.to_numpy_array(G, nodelist=sorted(G), dtype=int).tolist()
    p = gp.characteristic_polynomial(adjacency)
    assert p[n] == 1 and p[n - 1] == 0
    if n >= 2:
        assert p[n - 2] == -m
    if n >= 3:
        assert p[n - 3] == -2 * triangles


@given(small_graphs(max_nodes=8))
def test_spanning_trees_equal_a_reduced_laplacian_determinant(G):
    value = gp.graph_polynomials(G).value
    laplacian = sp.Matrix(nx.laplacian_matrix(G, nodelist=sorted(G)).toarray().astype(int).tolist())
    expected = laplacian[1:, 1:].det() if G.number_of_nodes() > 1 else 1
    assert int(value["spanning_trees"]) == expected
    # trace(L) = 2|E|
    assert int(value["laplacian_polynomial"]["coefficients"][1]) == -2 * G.number_of_edges()


@given(small_graphs(max_nodes=8))
def test_factorisation_multiplies_back(G):
    value = gp.graph_polynomials(G).value
    for key in ("characteristic_polynomial", "laplacian_polynomial", "chromatic_polynomial"):
        described = value[key]
        product = sp.Integer(int(described["content"]))
        for f in described["factors"]:
            factor = sp.Poly([int(c) for c in f["coefficients"]], x)
            assert factor.degree() == f["degree"] and factor.is_irreducible
            product *= factor.as_expr() ** f["multiplicity"]
        expanded = sp.Poly([int(c) for c in described["coefficients"]], x).as_expr()
        assert sp.expand(expanded - product) == 0
