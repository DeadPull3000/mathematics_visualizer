"""Smith normal form: against sympy, against the definition, and on complexes with known torsion."""

from __future__ import annotations

import itertools
import math

import networkx as nx
from hypothesis import given
from hypothesis import strategies as st
from sympy import ZZ, Matrix
from sympy.matrices.normalforms import smith_normal_form

from mathcore.graph.homology import compute_simplicial_homology
from mathcore.provenance import Exactness, Status
from mathcore.smith import invariant_factors


def _columns(rows: list[list[int]]) -> list[dict[int, int]]:
    return [{i: row[j] for i, row in enumerate(rows)} for j in range(len(rows[0]))]


matrices = st.integers(1, 5).flatmap(
    lambda width: st.lists(st.lists(st.integers(-9, 9), min_size=width, max_size=width), min_size=1, max_size=5)
)


@given(matrices)
def test_matches_sympy(rows):
    normal = smith_normal_form(Matrix(rows), domain=ZZ)
    expected = [abs(int(normal[i, i])) for i in range(min(normal.shape)) if normal[i, i] != 0]
    assert invariant_factors(_columns(rows)) == sorted(expected)


@given(matrices)
def test_factors_divide_and_their_product_is_the_gcd_of_maximal_minors(rows):
    # The product of the first r invariant factors is the gcd of the r x r minors, r the rank (Newman, Integral
    # Matrices, Theorem II.9).
    factors = invariant_factors(_columns(rows))
    assert all(b % a == 0 for a, b in itertools.pairwise(factors))
    matrix, r = Matrix(rows), len(factors)
    assert matrix.rank() == r
    minors = [
        int(matrix.extract(list(i), list(j)).det())
        for i in itertools.combinations(range(matrix.rows), r)
        for j in itertools.combinations(range(matrix.cols), r)
    ]
    assert math.prod(factors) == math.gcd(*minors)


def test_entries_beyond_machine_integers():
    big = 10**40
    assert invariant_factors([{0: 2 * big}, {1: 3 * big}]) == [big, 6 * big]
    assert invariant_factors([]) == invariant_factors([{}, {0: 0}]) == []


def _clique_complex_graph(facets: list[tuple[int, ...]]) -> nx.Graph:
    """The 1-skeleton of the barycentric subdivision, whose clique complex is that subdivision."""
    faces = {f for facet in facets for k in range(1, len(facet) + 1) for f in itertools.combinations(sorted(facet), k)}
    return nx.Graph([(a, b) for a, b in itertools.permutations(faces, 2) if set(a) < set(b)])


def test_klein_bottle():
    # H1 = Z + Z/2, H2 = 0 (Hatcher, Algebraic Topology, Example 2.47). A 4 x 4 grid of squares, each cut into two
    # triangles, glued by (i, 4) ~ (i, 0) and (4, j) ~ (0, -j).
    def vertex(i: int, j: int) -> int:
        return (i % 4) * 4 + (-j if i >= 4 else j) % 4

    facets = []
    for i, j in itertools.product(range(4), range(4)):
        a, b, c, d = vertex(i, j), vertex(i + 1, j), vertex(i + 1, j + 1), vertex(i, j + 1)
        facets += [(a, b, c), (a, c, d)]
    result = compute_simplicial_homology(_clique_complex_graph(facets))
    assert result.status is Status.OK
    assert result.value["betti_numbers"] == [1, 1, 0]
    assert result.value["torsion"] == [[], [2], []]
    assert result.provenance.parts["torsion"].exactness is Exactness.EXACT


def test_moore_space_has_the_torsion_it_is_built_with():
    # A disc glued to a circle along the 3-fold cover z -> z^3: H1 = Z/3, H2 = 0 (Hatcher, Example 2.40).
    rim = [f"r{i}" for i in range(9)]
    names = {r: i % 3 for i, r in enumerate(rim)}  # the rim wraps three times around the triangle 0, 1, 2
    facets = []
    for i in range(9):
        a, b = names[rim[i]], names[rim[(i + 1) % 9]]
        facets += [(a, b, 10 + i), (b, 10 + i, 10 + (i + 1) % 9), (10 + i, 10 + (i + 1) % 9, 99)]
    result = compute_simplicial_homology(_clique_complex_graph(facets))
    assert result.value["betti_numbers"] == [1, 0, 0]
    assert result.value["torsion"] == [[], [3], []]
