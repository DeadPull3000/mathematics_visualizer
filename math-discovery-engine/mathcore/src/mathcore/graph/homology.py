"""
Simplicial homology of the clique complex
=========================================
Integral homology H0, H1, H2 of the clique (flag) complex of a graph: Betti
numbers and torsion, its triangles, and explicit H1 generators.
"""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np

from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, skipped, timed
from mathcore.smith import invariant_factors

# --- Simplicial homology of the clique complex ----------------------------------
#
# Exact budgets: homology needs the triangles and tetrahedra of the clique
# complex, and their number grows combinatorially with density (K_20 alone has
# 1,140 triangles and 4,845 tetrahedra). The previous implementation enumerated
# *every* clique of every size with nx.enumerate_all_cliques, which took 10.8 s
# on K_20 and blocked the server. We now enumerate only cliques of size <= 4,
# stop as soon as a budget is exceeded, and say so instead of guessing.

MAX_HOMOLOGY_SIMPLICES = 5_000        # triangles + tetrahedra
MAX_BOUNDARY_MATRIX_ENTRIES = 1_500_000  # dense SVD for the H1 generators: ~0.3 s at 600 x 2500
MAX_H1_GENERATORS = 50


def _small_cliques(n: int, adjacency: list[set[int]], budget: int):
    """
    Enumerate triangles and tetrahedra on integer vertices 0..n-1, each exactly
    once with increasing vertex order. Returns None if more than ``budget``
    simplices exist (enumeration stops early, so this check is cheap).
    """
    forward = [{w for w in adjacency[v] if w > v} for v in range(n)]
    triangles: list[tuple[int, int, int]] = []
    tetrahedra: list[tuple[int, int, int, int]] = []
    for u in range(n):
        for v in forward[u]:
            common = forward[u] & forward[v]
            for w in common:
                triangles.append((u, v, w))
                for x in common & forward[w]:
                    tetrahedra.append((u, v, w, x))
                if len(triangles) + len(tetrahedra) > budget:
                    return None
    return sorted(triangles), sorted(tetrahedra)


def _boundary_columns(simplices: list[tuple]) -> list[dict[int, int]]:
    """The oriented boundary map, exactly: one sparse column per simplex, with faces numbered as they appear."""
    row: dict[tuple, int] = {}
    return [
        {row.setdefault(s[:i] + s[i + 1:], len(row)): (-1) ** i for i in range(len(s))}
        for s in simplices
    ]


def _boundary_matrix(faces: list[tuple], simplices: list[tuple]) -> np.ndarray:
    """Oriented boundary matrix d_k restricted to the given rows (faces) and columns (simplices)."""
    row = {face: i for i, face in enumerate(faces)}
    M = np.zeros((len(faces), len(simplices)))
    for j, simplex in enumerate(simplices):
        for i in range(len(simplex)):
            face = simplex[:i] + simplex[i + 1:]
            if face in row:
                M[row[face], j] = (-1) ** i
    return M


HOMOLOGY_ALGORITHM = (
    "Clique complex up to dimension 3; b_k = dim C_k - rank d_k - rank d_(k+1), with rank d_1 = |V| - c, and the "
    "torsion of H_k is the invariant factors above 1 of d_(k+1): both from the Smith normal forms of d_2 and d_3 over "
    "the integers (sparse elimination with exact integers)"
)
GENERATORS_ALGORITHM = (
    "Cycle-basis cycles whose components orthogonal to im d_2 (numpy.linalg.svd) are linearly independent"
)


@timed
def compute_simplicial_homology(G: nx.Graph) -> Result[dict[str, Any]]:
    """
    Integral homology of the clique (flag) complex of G. ``betti_numbers`` is
    [b0, b1, b2] and ``torsion`` lists, for H0, H1 and H2, the orders d1 | d2 | ...
    of the finite cyclic summands, so H_k = Z^(b_k) + Z/d1 + Z/d2 + ... The value
    also has the triangles and explicit generators of H1 modulo torsion, as
    vertex cycles.

    Returns a SKIPPED result (no value) when the complex exceeds
    MAX_HOMOLOGY_SIMPLICES triangles and tetrahedra, and a PARTIAL one without
    generators when d_2 exceeds MAX_BOUNDARY_MATRIX_ENTRIES.
    Errors propagate: a failed computation is never reported as Betti numbers.
    """
    exact = Provenance(
        HOMOLOGY_ALGORITHM,
        Exactness.EXACT,
        complexity="O(s^3) for s triangles and tetrahedra; close to linear on sparse complexes",
        libraries=libraries("networkx"),
    )
    provenance = Provenance(
        f"{HOMOLOGY_ALGORITHM}. H1 generators: {GENERATORS_ALGORITHM}",
        Exactness.NUMERIC,  # only the choice of generators is decided by a floating-point threshold
        complexity="O(s^3) for s triangles and tetrahedra",
        libraries=libraries("numpy", "networkx"),
        parts={"betti_numbers": exact, "torsion": exact, "triangles": exact},
    )
    n = G.number_of_nodes()
    if n == 0:
        return Result({"betti_numbers": [0, 0, 0], "torsion": [[], [], []], "triangles": [], "h1_generators": []}, provenance)

    nodes = list(G.nodes())
    index = {node: i for i, node in enumerate(nodes)}  # integer vertices: labels may mix int and str
    adjacency: list[set[int]] = [set() for _ in range(n)]
    for u, v in G.edges():
        adjacency[index[u]].add(index[v])
        adjacency[index[v]].add(index[u])
    edges = sorted(tuple(sorted((index[u], index[v]))) for u, v in G.edges())
    m = len(edges)
    components = nx.number_connected_components(G)

    cliques = _small_cliques(n, adjacency, MAX_HOMOLOGY_SIMPLICES)
    if cliques is None:
        return skipped(
            provenance,
            f"The clique complex has more than {MAX_HOMOLOGY_SIMPLICES:,} triangles and tetrahedra; "
            "exact homology was not attempted. b0 (connected components) is reported in the graph metadata.",
        )
    triangles, tetrahedra = cliques

    # rank d1 is exactly n - (number of components) for any graph: no numerics needed.
    r1 = n - components

    # Only edges that bound a triangle can appear in im(d2); restrict rows to keep matrices small.
    tri_edges = sorted({face for t in triangles for face in ((t[0], t[1]), (t[0], t[2]), (t[1], t[2]))})
    factors2 = invariant_factors(_boundary_columns(triangles))
    factors3 = invariant_factors(_boundary_columns(tetrahedra))
    r2, r3 = len(factors2), len(factors3)
    # H0 is free, and the torsion of H_k = ker d_k / im d_(k+1) is that of C_k / im d_(k+1), as ker d_k is a summand.
    torsion = [[], [d for d in factors2 if d > 1], [d for d in factors3 if d > 1]]

    b0 = n - r1
    b1 = m - r1 - r2
    b2 = len(triangles) - r2 - r3

    # Explicit H1 generators: graph cycles whose component orthogonal to im(d2) is independent.
    generators: list[list] = []
    affordable = len(tri_edges) * len(triangles) <= MAX_BOUNDARY_MATRIX_ENTRIES
    if b1 > 0 and affordable:
        D2 = _boundary_matrix(tri_edges, triangles)
        edge_pos = {e: i for i, e in enumerate(edges)}
        tri_rows = np.array([edge_pos[e] for e in tri_edges], dtype=int)
        if r2 > 0:
            U, _s, _vt = np.linalg.svd(D2, full_matrices=False)
            Q = U[:, :r2]  # orthonormal basis of im(d2), in tri_edges coordinates
        basis: list[np.ndarray] = []
        target = min(b1, MAX_H1_GENERATORS)
        for cycle in nx.cycle_basis(G):
            w = np.zeros(m)
            for k, u_label in enumerate(cycle):
                a, b = index[u_label], index[cycle[(k + 1) % len(cycle)]]
                w[edge_pos[(min(a, b), max(a, b))]] = 1.0 if a < b else -1.0
            if r2 > 0:
                w[tri_rows] -= Q @ (Q.T @ w[tri_rows])
            norm = float(np.linalg.norm(w))
            if norm <= 1e-6:
                continue  # boundary of triangles: trivial in H1
            w /= norm
            for prev in basis:
                w = w - prev * float(prev @ w)
            residual = float(np.linalg.norm(w))
            if residual > 1e-6:
                basis.append(w / residual)
                generators.append(cycle)
                if len(generators) >= target:
                    break

    note, status = "", Status.OK
    if b1 > 0 and not affordable:
        note, status = "H1 generators were not computed: the complex is too large for their budget.", Status.PARTIAL
    elif b1 > MAX_H1_GENERATORS:
        note = f"Showing {MAX_H1_GENERATORS} of {b1} H1 generators."
    triangle_labels = [[nodes[a], nodes[b], nodes[c]] for a, b, c in triangles]
    value = {
        "betti_numbers": [int(b0), int(b1), int(b2)],
        "torsion": torsion,
        "triangles": triangle_labels,
        "h1_generators": generators,
    }
    return Result(value, provenance, status, note)


def compute_betti_numbers(G: nx.Graph) -> Result[list[int]]:
    """[b0, b1, b2] of the clique complex of G; SKIPPED exactly when compute_simplicial_homology is."""
    result = compute_simplicial_homology(G)
    betti = None if result.value is None else result.value["betti_numbers"]
    return Result(betti, result.provenance, result.status, result.note)
