"""
Property-based tests: relationships between invariants that must hold for every input.

A known-answer test checks one value of one object. These tests let Hypothesis generate many small objects
(graphs on at most 12 vertices, torus knots T(p, q) with p, q <= 12, lattice polygons in [0, 6]^2, sphere and
torus meshes up to resolution 12) and check a theorem on each: the Euler-Poincare formula, the handshake lemma,
Cheeger's inequality, Pick's theorem, the symmetry of the Alexander polynomial, invariance under relabelling,
and so on (docs/AUDIT-AND-ARCHITECTURE.md, section 2.1). A bug that shows only on some inputs, as most bugs in
the audit did, gets many chances to surface here.

Each test's comment says why its property holds. The number of examples comes from the Hypothesis profile
selected in conftest.py.
"""

import functools
import itertools
import math
from collections import Counter
from fractions import Fraction

import networkx as nx
import pytest
import sympy as sp
from hypothesis import given
from hypothesis import strategies as st

from mathcore.frontiers.ricci import compute_ollivier_ricci
from mathcore.frontiers.tropical import analyze_tropical_curve
from mathcore.graph.families import classify_graph
from mathcore.graph.homology import compute_simplicial_homology
from mathcore.graph.isomorphism import compute_wl_test, exact_isomorphism
from mathcore.graph.saliency import compute_structural_saliency
from mathcore.graph.spectral import compute_spectral_topology
from mathcore.knot.torus import compute_alexander_polynomial, generate_torus_knot
from mathcore.manifold.surfaces import generate_manifold
from mathcore.provenance import Status

MAX_NODES = 12

# --------------------------------------------------------------------------------------------
# Strategies
# --------------------------------------------------------------------------------------------


class PrintableGraph(nx.Graph):
    """An nx.Graph whose repr lists its vertices and edges, so Hypothesis prints falsifying examples usefully."""

    def __repr__(self) -> str:
        return f"Graph(nodes={list(self)}, edges={list(self.edges())})"


def _graph(n: int, edges=()) -> PrintableGraph:
    G = PrintableGraph()
    G.add_nodes_from(range(n))
    G.add_edges_from(edges)
    return G


def _vertex_pairs(n: int) -> list[tuple[int, int]]:
    return list(itertools.combinations(range(n), 2))


def _vertex_pairs_in(vertices: tuple[int, ...]) -> list[tuple[int, int]]:
    return list(itertools.combinations(vertices, 2))


def _draw_subset(draw: st.DrawFn, items: list) -> list:
    """Any subset of ``items``, one independent coin per item; shrinks towards the empty subset."""
    keep = draw(st.lists(st.booleans(), min_size=len(items), max_size=len(items)))
    return [item for item, kept in zip(items, keep, strict=True) if kept]


@st.composite
def simple_graphs(draw: st.DrawFn, min_nodes: int = 1, max_nodes: int = MAX_NODES) -> PrintableGraph:
    """Every simple graph on n vertices, min_nodes <= n <= max_nodes: any subset of the n(n - 1)/2 possible edges."""
    n = draw(st.integers(min_nodes, max_nodes))
    return _graph(n, _draw_subset(draw, _vertex_pairs(n)))


@st.composite
def trees(draw: st.DrawFn, min_nodes: int = 1, max_nodes: int = MAX_NODES) -> PrintableGraph:
    """Every labelled tree: sequences of length n - 2 over range(n) are in bijection with the trees on range(n)
    (Pruefer 1918)."""
    n = draw(st.integers(min_nodes, max_nodes))
    if n == 1:
        return _graph(1)
    sequence = draw(st.lists(st.integers(0, n - 1), min_size=n - 2, max_size=n - 2))
    return PrintableGraph(nx.from_prufer_sequence(sequence))


@st.composite
def connected_graphs(draw: st.DrawFn, min_nodes: int = 1, max_nodes: int = MAX_NODES) -> PrintableGraph:
    """A random spanning tree plus any further edges. Every connected graph has a spanning tree, so every connected
    graph can be drawn."""
    G = draw(trees(min_nodes, max_nodes))
    G.add_edges_from(_draw_subset(draw, [e for e in _vertex_pairs(len(G)) if not G.has_edge(*e)]))
    return G


def _closes_triangle(G: nx.Graph, u: int, v: int) -> bool:
    return not G[u].keys().isdisjoint(G[v])


def _closes_k4(G: nx.Graph, u: int, v: int) -> bool:
    common = G[u].keys() & G[v].keys()
    return any(G.has_edge(a, b) for a, b in itertools.combinations(common, 2))


@st.composite
def _greedy_clique_free_graphs(draw: st.DrawFn, closes_clique) -> PrintableGraph:
    """Any set of candidate edges, added in order, skipping each edge that would complete the forbidden clique. A
    candidate set without that clique passes unchanged, so every graph without it can be drawn."""
    n = draw(st.integers(1, MAX_NODES))
    G = _graph(n)
    for u, v in _draw_subset(draw, _vertex_pairs(n)):
        if not closes_clique(G, u, v):
            G.add_edge(u, v)
    return G


def triangle_free_graphs() -> st.SearchStrategy[PrintableGraph]:
    return _greedy_clique_free_graphs(_closes_triangle)


def k4_free_graphs() -> st.SearchStrategy[PrintableGraph]:
    """Graphs without K_4: uv is skipped when u and v already have two adjacent common neighbours."""
    return _greedy_clique_free_graphs(_closes_k4)


def coprime_pairs(max_value: int = 12) -> st.SearchStrategy[tuple[int, int]]:
    """(p, q) with 1 <= p, q <= max_value and gcd(p, q) = 1, so that T(p, q) is a knot and not a link."""
    values = range(1, max_value + 1)
    return st.sampled_from([(p, q) for p in values for q in values if math.gcd(p, q) == 1])


@st.composite
def relabelled_pairs(draw: st.DrawFn) -> tuple[PrintableGraph, PrintableGraph, dict[int, int]]:
    """(G, H, phi): H is G with its vertices renamed by a random bijection phi, and with its vertices and edges added
    in a random order, so every matrix built from H lists the vertices in a different order."""
    G = draw(simple_graphs())
    phi = dict(zip(G, draw(st.permutations(list(G))), strict=True))
    H = PrintableGraph()
    H.add_nodes_from(draw(st.permutations(list(phi.values()))))
    H.add_edges_from(draw(st.permutations([(phi[u], phi[v]) for u, v in G.edges()])))
    return G, H, phi


@st.composite
def wl_pairs(draw: st.DrawFn) -> tuple[PrintableGraph, PrintableGraph]:
    """Pairs that colour refinement runs on for several rounds: G and a relabelling of G (refined until stable), or G
    and any graph on as many vertices (refined until the colour histograms first differ)."""
    G, H, _ = draw(relabelled_pairs())
    if draw(st.booleans()):
        H = _graph(len(G), _draw_subset(draw, _vertex_pairs(len(G))))
    return G, H


EXPONENTS = [(i, j) for i in range(7) for j in range(7)]


def _twice_signed_area(a: tuple[int, int], b: tuple[int, int], c: tuple[int, int]) -> int:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _unsigned_term(coefficient: int, i: int, j: int) -> str:
    """|coefficient| x^i y^j as the parser reads it, e.g. '3*x**2*y' or 'y**4'."""
    factors = [str(abs(coefficient))] if abs(coefficient) != 1 or i == j == 0 else []
    factors += [var if k == 1 else f"{var}**{k}" for var, k in (("x", i), ("y", j)) if k > 0]
    return "*".join(factors)


@st.composite
def tropical_polynomials(draw: st.DrawFn) -> tuple[str, list[tuple[int, int]]]:
    """(formula, support): a polynomial in x and y with exponents 0..6, nonzero integer coefficients and a Newton
    polygon of positive area. Two exponent vectors, a third off their line, and up to 13 more. At most 16 terms of at
    most 17 syntax nodes each (' - 9*x**6*y**6') stay under the expression parser's limit of 300 nodes."""
    a, b = draw(st.lists(st.sampled_from(EXPONENTS), min_size=2, max_size=2, unique=True))
    c = draw(st.sampled_from([p for p in EXPONENTS if _twice_signed_area(a, b, p) != 0]))
    support = draw(st.permutations(sorted({a, b, c} | draw(st.sets(st.sampled_from(EXPONENTS), max_size=13)))))
    magnitudes = draw(st.lists(st.integers(1, 9), min_size=len(support), max_size=len(support)))
    negative = draw(st.lists(st.booleans(), min_size=len(support), max_size=len(support)))
    coefficients = [-k if minus else k for k, minus in zip(magnitudes, negative, strict=True)]
    terms = [
        f"{'-' if k < 0 else '+'} {_unsigned_term(k, i, j)}" for k, (i, j) in zip(coefficients, support, strict=True)
    ]
    return " ".join(terms).removeprefix("+ "), support


# --------------------------------------------------------------------------------------------
# Helpers that compute expected values independently of mathcore
# --------------------------------------------------------------------------------------------


def _conductance(G: nx.Graph) -> Fraction:
    """h(G) = min |E(S, V - S)| / vol(S) over vertex sets S with 0 < vol(S) <= vol(V)/2, trying every subset."""
    nodes = list(G)
    bit = {v: 1 << i for i, v in enumerate(nodes)}
    degrees = [G.degree(v) for v in nodes]
    edges = [(bit[u], bit[v]) for u, v in G.edges()]
    total = sum(degrees)
    best = None
    for subset in range(1, 1 << len(nodes)):
        volume = sum(d for i, d in enumerate(degrees) if subset >> i & 1)
        if 0 < volume and 2 * volume <= total:
            cut = sum(1 for a, b in edges if bool(subset & a) != bool(subset & b))
            if best is None or Fraction(cut, volume) < best:
                best = Fraction(cut, volume)
    assert best is not None
    return best


def _rank(matrix: list[list[int]]) -> int:
    """Rank over the rationals, by Gaussian elimination in exact arithmetic."""
    rows = [[Fraction(x) for x in row] for row in matrix]
    rank = 0
    for col in range(len(rows[0]) if rows else 0):
        pivot = next((r for r in range(rank, len(rows)) if rows[r][col] != 0), None)
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        for r in range(rank + 1, len(rows)):
            factor = rows[r][col] / rows[rank][col]
            if factor != 0:
                rows[r] = [x - factor * y for x, y in zip(rows[r], rows[rank], strict=True)]
        rank += 1
    return rank


@functools.cache
def _closed_mesh(shape: str, res: int) -> dict:
    result = generate_manifold(shape, res)
    assert result.status is Status.OK
    return result.value


# --------------------------------------------------------------------------------------------
# 1-3  Homology of the clique complex
# --------------------------------------------------------------------------------------------


@given(simple_graphs())
def test_beta0_counts_connected_components(G):
    # H_0 is free on the path components (Hatcher, Algebraic Topology, Props. 2.7 and 2.8), and the clique complex has
    # the same 1-skeleton as G, hence the same components.
    result = compute_simplicial_homology(G)
    assert result.status is Status.OK
    assert result.value["betti_numbers"][0] == nx.number_connected_components(G)


@given(triangle_free_graphs())
def test_triangle_free_clique_complex_has_the_cycle_space_as_h1(G):
    # Without triangles the clique complex is the graph itself: H_2 = 0, and H_1 = ker d_1 is the cycle space, of
    # dimension m - rank d_1 = m - n + c, as the incidence matrix has rank n - c (Biggs, Algebraic Graph Theory, ch. 4).
    n, m, c = G.number_of_nodes(), G.number_of_edges(), nx.number_connected_components(G)
    result = compute_simplicial_homology(G)
    assert result.status is Status.OK
    assert result.value["triangles"] == []
    assert result.value["betti_numbers"][1:] == [m - n + c, 0]


@given(k4_free_graphs())
def test_euler_poincare_formula_on_k4_free_clique_complexes(G):
    # A K4-free clique complex has no simplices above dimension 2, so V - E + T = b0 - b1 + b2 (Euler-Poincare
    # formula, Hatcher, Algebraic Topology, Theorem 2.44).
    triangles = sum(nx.triangles(G).values()) // 3
    result = compute_simplicial_homology(G)
    assert result.status is Status.OK
    b0, b1, b2 = result.value["betti_numbers"]
    assert len(result.value["triangles"]) == triangles
    assert b0 - b1 + b2 == G.number_of_nodes() - G.number_of_edges() + triangles


@given(k4_free_graphs())
def test_k4_free_betti_numbers_match_exact_boundary_ranks(G):
    # Euler-Poincare alone cannot see a wrong rank of d_2: b1 = m - (n - c) - rank d_2 and b2 = T - rank d_2 both
    # subtract it, so it cancels in b0 - b1 + b2. Without tetrahedra these two formulas are rank-nullity, so check them
    # with rank d_2 computed exactly over the rationals.
    n, m, components = G.number_of_nodes(), G.number_of_edges(), nx.number_connected_components(G)
    triangles = [t for t in itertools.combinations(range(n), 3) if all(G.has_edge(*e) for e in _vertex_pairs_in(t))]
    edge_row = {e: i for i, e in enumerate(sorted(tuple(sorted(e)) for e in G.edges()))}
    d2 = [[0] * len(triangles) for _ in edge_row]  # oriented boundary: d(a, b, c) = (b, c) - (a, c) + (a, b)
    for col, (a, b, c) in enumerate(triangles):
        for sign, face in ((1, (b, c)), (-1, (a, c)), (1, (a, b))):
            d2[edge_row[face]][col] = sign
    rank_d2 = _rank(d2)
    result = compute_simplicial_homology(G)
    assert result.status is Status.OK
    assert result.value["betti_numbers"] == [components, m - (n - components) - rank_d2, len(triangles) - rank_d2]


# --------------------------------------------------------------------------------------------
# 4-5  Laplacian spectra and Cheeger's inequality
# --------------------------------------------------------------------------------------------


@given(simple_graphs())
def test_laplacian_spectra_obey_trace_gershgorin_and_component_count(G):
    # L = D - A = B B^T (B an oriented incidence matrix) is positive semidefinite, and Gershgorin's discs [0, 2 d_v]
    # contain the spectrum, so it lies in [0, 2 max degree]. Its trace is the degree sum 2m (handshake lemma). The
    # multiplicity of 0 is the number of components, so lambda_2 > 0 iff G is connected (Fiedler 1973). The
    # normalised Laplacian has its spectrum in [0, 2] (Chung, Spectral Graph Theory, Lemma 1.7).
    n, m = G.number_of_nodes(), G.number_of_edges()
    result = compute_spectral_topology(G)
    assert result.status is Status.OK
    eigenvalues = result.value["laplacian_eigenvalues"]
    assert len(eigenvalues) == n
    assert eigenvalues == sorted(eigenvalues)
    max_degree = max(d for _, d in G.degree())
    assert all(-1e-4 <= lam <= 2 * max_degree + 1e-4 for lam in eigenvalues)
    assert math.fsum(eigenvalues) == pytest.approx(2 * m, abs=n * 1e-5)
    # Nonzero eigenvalues are at least 4 / (n diam) >= 4/132 for n <= 12 (Mohar 1991), far above this threshold.
    assert sum(abs(lam) < 1e-4 for lam in eigenvalues) == nx.number_connected_components(G)
    if n >= 2:
        assert (result.value["algebraic_connectivity"] > 0) == nx.is_connected(G)
    normalised = result.value["normalized_eigenvalues"]
    assert len(normalised) == n
    assert all(-1e-5 <= nu <= 2 + 1e-5 for nu in normalised)


@given(connected_graphs(min_nodes=2, max_nodes=10))
def test_cheeger_bounds_bracket_the_conductance(G):
    # Cheeger's inequality for the normalised Laplacian of a connected graph: nu_2 / 2 <= h(G) <= sqrt(2 nu_2)
    # (Chung, Spectral Graph Theory, Lemma 2.1 and Theorem 2.2). The bounds are rounded to 5 decimals.
    result = compute_spectral_topology(G)
    assert result.status is Status.OK
    bounds = result.value["cheeger_bounds"]
    h = _conductance(G)
    assert bounds["lower"] <= h + Fraction(1, 10**5)
    assert h <= bounds["upper"] + Fraction(1, 10**5)


# --------------------------------------------------------------------------------------------
# 6-7  Weisfeiler-Lehman, exact isomorphism, invariance under relabelling
# --------------------------------------------------------------------------------------------


@given(wl_pairs())
def test_wl_refinement_never_merges_colour_classes(pair):
    # A round's colour hashes the previous colour together with the multiset of neighbour colours, so each colouring
    # refines the previous one, jointly over both graphs since colours are shared: a colour determines its colour one
    # round earlier. A refinement cannot have fewer classes.
    result = compute_wl_test(*pair)
    assert result.status is Status.OK
    steps1, steps2 = result.value.steps1, result.value.steps2
    assert len(steps1) == len(steps2) >= 1
    for r in range(1, len(steps1)):
        earlier: dict[int, int] = {}
        for steps in (steps1, steps2):
            for v, colour in steps[r].items():
                assert earlier.setdefault(colour, steps[r - 1][v]) == steps[r - 1][v]
    for steps in (steps1, steps2):
        classes = [len(set(colouring.values())) for colouring in steps]
        assert classes == sorted(classes)


@given(relabelled_pairs())
def test_relabelled_graph_is_wl_indistinguishable_and_vf2_finds_an_isomorphism(pair):
    # 1-WL colours are defined from the graph structure alone, so G and a relabelling of G have equal colour histograms
    # in every round. They are isomorphic, and VF2++ is an exact search, so it must return an isomorphism.
    G, H, _ = pair
    wl = compute_wl_test(G, H)
    assert wl.status is Status.OK
    assert wl.value.indistinguishable is True
    verdict = exact_isomorphism(G, H, wl.value.indistinguishable)
    assert verdict.status is Status.OK
    assert verdict.value.isomorphic is True
    mapping = verdict.value.mapping
    assert set(mapping) == set(G)
    assert len(set(mapping.values())) == len(mapping) and set(mapping.values()) == set(H)
    assert {frozenset((mapping[u], mapping[v])) for u, v in G.edges()} == {frozenset(e) for e in H.edges()}


@given(relabelled_pairs())
def test_invariants_do_not_depend_on_vertex_labels(pair):
    # Spectra, Betti numbers, girth, diameter, bipartiteness and the family label are all defined from the isomorphism
    # class of G, so a relabelled copy must give the same values.
    G, H, _ = pair
    spectra = [compute_spectral_topology(X) for X in (G, H)]
    homology = [compute_simplicial_homology(X) for X in (G, H)]
    families = [classify_graph(X) for X in (G, H)]
    assert all(result.status is Status.OK for result in (*spectra, *homology, *families))
    for key in ("laplacian_eigenvalues", "normalized_eigenvalues"):
        # Both lists approximate the same sorted spectrum, each within its stated error bound.
        tolerance = sum(result.provenance.parts[key].error_bound for result in spectra)
        assert spectra[1].value[key] == pytest.approx(spectra[0].value[key], abs=tolerance)
    assert homology[1].value["betti_numbers"] == homology[0].value["betti_numbers"]
    for key in ("family_name", "girth", "diameter", "is_bipartite"):
        assert families[1].value[key] == families[0].value[key]


# --------------------------------------------------------------------------------------------
# 8  Alexander polynomials of torus knots
# --------------------------------------------------------------------------------------------


@given(coprime_pairs())
def test_torus_knot_alexander_polynomial_is_symmetric_monic_and_of_degree_twice_the_genus(pq):
    # Delta(t) = (t^pq - 1)(t - 1) / ((t^p - 1)(t^q - 1)) is a product of cyclotomic polynomials Phi_d with d > 1, each
    # palindromic and monic. Near t = 1 each t^k - 1 ~ k (t - 1), so Delta(1) = pq / (p q) = 1. Its degree is
    # pq + 1 - p - q = (p - 1)(q - 1), twice the genus (p - 1)(q - 1)/2 of T(p, q) (Seifert); torus knots are fibred,
    # and a fibred knot's Alexander polynomial is monic of degree 2g (Rolfsen, Knots and Links, ch. 10). T(p, q) and
    # T(q, p) are the same knot, and the formula is symmetric in p and q.
    p, q = pq
    t = sp.Symbol("t")
    results = [compute_alexander_polynomial(p, q), compute_alexander_polynomial(q, p)]
    assert all(result.status is Status.OK for result in results)
    delta, swapped = (sp.Poly(sp.sympify(result.value), t) for result in results)
    coefficients = delta.all_coeffs()
    assert all(coefficient.is_integer for coefficient in coefficients)
    assert coefficients == coefficients[::-1]
    assert delta.eval(1) == 1
    assert delta.LC() == 1
    knot = generate_torus_knot(p, q)
    assert knot.status is Status.OK
    assert delta.degree() == (p - 1) * (q - 1) == 2 * knot.value["genus"]
    assert swapped == delta


# --------------------------------------------------------------------------------------------
# 9  Ollivier-Ricci curvature
# --------------------------------------------------------------------------------------------


@given(simple_graphs(max_nodes=8))  # one optimal-transport LP per edge: up to 8 vertices keeps this test fast
def test_ollivier_ricci_curvature_lies_between_minus_two_and_one(G):
    # kappa(u, v) = 1 - W_1(m_u, m_v) on an edge (d(u, v) = 1). W_1 >= 0 gives kappa <= 1. A neighbour x of u and a
    # neighbour y of v are joined by the walk x, u, v, y, so all transport costs are <= 3, W_1 <= 3 and kappa >= -2.
    result = compute_ollivier_ricci(G, alpha=0.0)
    assert result.status is Status.OK
    curvatures = [edge["curvature"] for edge in result.value["edges"]]
    assert len(curvatures) == G.number_of_edges()
    assert all(-2.0 <= kappa <= 1.0 for kappa in curvatures)


@given(trees(min_nodes=2))
def test_ollivier_ricci_curvature_of_tree_edges(T):
    # On a tree, kappa(u, v) = -2 max(0, 1 - 1/d_u - 1/d_v) (Jost and Liu 2014, sharpness of their Theorem 3 on trees).
    # Transport argument: let a = 1/d_u, b = 1/d_v. m_u puts a on v and on each other neighbour x of u; m_v puts b on u
    # and on each other neighbour y of v; in a tree d(x, y) = 3. If a + b <= 1, move a from v to the y's (cost 1),
    # b of the x-mass to u (cost 1) and the remaining 1 - a - b from x's to y's (cost 3): W_1 <= 3 - 2a - 2b. The
    # function f = 1 - d(., u) on u's side of the edge and 1 + d(., v) on v's side is 1-Lipschitz, and
    # E_{m_v} f - E_{m_u} f = b + 3(1 - b) - 2a, so W_1 = 3 - 2a - 2b by Kantorovich duality. If a + b > 1, one end is
    # a leaf, say d_u = 1: m_u is the point mass at v, all of m_v is at distance 1 from v, and W_1 = 1.
    result = compute_ollivier_ricci(T, alpha=0.0)
    assert result.status is Status.OK
    assert len(result.value["edges"]) == T.number_of_edges()
    for edge in result.value["edges"]:
        d_u, d_v = T.degree(edge["u"]), T.degree(edge["v"])
        expected = -2 * max(0.0, 1 - 1 / d_u - 1 / d_v)
        assert edge["curvature"] == pytest.approx(expected, abs=1e-3)


# --------------------------------------------------------------------------------------------
# 10  Tropical curves: Newton polygons and Pick's theorem
# --------------------------------------------------------------------------------------------


@given(tropical_polynomials())
def test_newton_polygon_satisfies_picks_theorem(polynomial):
    # Pick's theorem: a lattice polygon has area I + B/2 - 1, with I interior and B boundary lattice points (Pick 1899).
    # The tropical genus is the number of interior lattice points of the Newton polygon (Baker's theorem; Khovanskii).
    formula, support = polynomial
    result = analyze_tropical_curve(formula)
    assert result.status is Status.OK
    value = result.value
    assert {(m["x_pow"], m["y_pow"]) for m in value["monomials"]} == set(support)
    assert {tuple(vertex) for vertex in value["newton_polygon_vertices"]} <= set(support)
    interior, boundary = len(value["interior_lattice_points"]), value["boundary_points_count"]
    assert value["area"] > 0
    assert value["area"] == interior + boundary / 2 - 1
    assert value["tropical_genus"] == interior


# --------------------------------------------------------------------------------------------
# 11  Triangulated surfaces
# --------------------------------------------------------------------------------------------

CLOSED_SURFACES = {"sphere": 2, "torus": 0}


@pytest.mark.parametrize("res", range(3, 13), ids=lambda res: f"res{res}")
@pytest.mark.parametrize(("shape", "chi"), CLOSED_SURFACES.items(), ids=list(CLOSED_SURFACES))
def test_closed_surface_meshes_have_the_euler_characteristic_of_their_surface(shape, chi, res):
    # The Euler characteristic is a topological invariant: every triangulation of the sphere has V - E + F = 2 and
    # every triangulation of the torus has V - E + F = 0. The mesh must be closed: every edge on exactly two triangles.
    result = generate_manifold(shape, res)
    assert result.status is Status.OK
    value = result.value
    invariants = value["invariants"]
    triangles_per_edge = Counter(frozenset(e) for face in value["faces"] for e in itertools.combinations(face, 2))
    assert set(triangles_per_edge.values()) == {2}
    assert len(triangles_per_edge) == invariants["edges"]
    assert invariants["vertices"] == len(value["nodes"])
    assert invariants["vertices"] - invariants["edges"] + len(value["faces"]) == chi
    assert invariants["euler_characteristic"] == chi


@given(st.sampled_from(sorted(CLOSED_SURFACES)), st.integers(3, 12), st.data())
def test_deleting_a_vertex_of_a_closed_surface_lowers_euler_characteristic_by_one(shape, res, data):
    # In a closed triangulated surface the link of a vertex v is a cycle, so v lies on d edges and d triangles.
    # Deleting v removes 1 vertex, d edges and d triangles; every other edge keeps its other triangle. So
    # chi drops by 1 - d + d = 1.
    closed = _closed_mesh(shape, res)
    v = data.draw(st.sampled_from([node["id"] for node in closed["nodes"]]), label="deleted vertex")
    d = sum(v in edge for edge in closed["edges"])
    assert sum(v in face for face in closed["faces"]) == d
    result = generate_manifold(shape, res, deleted_nodes=[v])
    assert result.status is Status.OK
    before, after = closed["invariants"], result.value["invariants"]
    assert after["vertices"] == before["vertices"] - 1
    assert after["edges"] == before["edges"] - d
    assert len(result.value["faces"]) == len(closed["faces"]) - d
    assert after["euler_characteristic"] == before["euler_characteristic"] - 1


# --------------------------------------------------------------------------------------------
# 12  Structural saliency
# --------------------------------------------------------------------------------------------


@given(relabelled_pairs())
def test_structural_saliency_lies_in_unit_interval_and_ignores_vertex_labels(pair):
    # The scores are min-max scaled into [0, 1]. The in-flow 1^T P^2 with P the row-normalised A + I is defined from
    # the graph alone, so corresponding vertices of a relabelled copy get the same score; both are rounded to 4
    # decimals, so a value near a rounding tie may differ by one unit in the last place.
    G, H, phi = pair
    scores = [compute_structural_saliency(X) for X in (G, H)]
    assert all(result.status is Status.OK for result in scores)
    by_vertex_G, by_vertex_H = scores[0].value, scores[1].value
    assert set(by_vertex_G) == set(G) and set(by_vertex_H) == set(H)
    assert all(0.0 <= s <= 1.0 for s in (*by_vertex_G.values(), *by_vertex_H.values()))
    for v in G:
        assert by_vertex_H[phi[v]] == pytest.approx(by_vertex_G[v], abs=1e-4 + 1e-9)
