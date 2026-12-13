"""
Simplicial homology of the clique complex
=========================================
Betti numbers b0, b1, b2 of the clique (flag) complex of a graph, its
triangles, and explicit H1 generators.
"""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np

from mathcore.provenance import Exactness, Provenance, Result, libraries, skipped, timed

# --- Simplicial homology of the clique complex ----------------------------------
#
# Exact budgets: homology needs the triangles and tetrahedra of the clique
# complex, and their number grows combinatorially with density (K_20 alone has
# 1,140 triangles and 4,845 tetrahedra). The previous implementation enumerated
# *every* clique of every size with nx.enumerate_all_cliques, which took 10.8 s
# on K_20 and blocked the server. We now enumerate only cliques of size <= 4,
# stop as soon as a budget is exceeded, and say so instead of guessing.

MAX_HOMOLOGY_SIMPLICES = 5_000        # triangles + tetrahedra
MAX_BOUNDARY_MATRIX_ENTRIES = 1_500_000  # dense rank: ~0.3 s at 600 x 2500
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
    "Clique complex up to dimension 3; b_k = dim C_k - rank d_k - rank d_(k+1), with rank d_1 = |V| - c exactly "
    "and the ranks of d_2, d_3 by SVD (numpy.linalg.matrix_rank) over the reals; H1 generators are cycle-basis "
    "cycles whose components orthogonal to im d_2 are linearly independent"
)


@timed
def compute_simplicial_homology(G: nx.Graph) -> Result[dict[str, Any]]:
    """
    Betti numbers [b0, b1, b2] of the clique (flag) complex of G, its triangles,
    and explicit H1 generators (as vertex cycles).

    The Betti numbers are ranks over the reals, so they are the rational Betti
    numbers: torsion in integral homology is not detected. Returns a SKIPPED
    result (no value) when the complex exceeds MAX_HOMOLOGY_SIMPLICES triangles
    and tetrahedra, or its boundary matrices exceed MAX_BOUNDARY_MATRIX_ENTRIES.
    Errors propagate: a failed computation is never reported as Betti numbers.
    """
    provenance = Provenance(
        HOMOLOGY_ALGORITHM,
        # Integers, but decided by a floating-point rank threshold.
        Exactness.NUMERIC,
        complexity="O(s^3) for s triangles and tetrahedra (dense SVD of the boundary matrices)",
        libraries=libraries("numpy", "networkx"),
    )
    n = G.number_of_nodes()
    if n == 0:
        return Result({"betti_numbers": [0, 0, 0], "triangles": [], "h1_generators": []}, provenance)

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
    tet_faces = sorted({t[:i] + t[i + 1:] for t in tetrahedra for i in range(4)})
    if len(tri_edges) * len(triangles) > MAX_BOUNDARY_MATRIX_ENTRIES or \
            len(tet_faces) * len(tetrahedra) > MAX_BOUNDARY_MATRIX_ENTRIES:
        return skipped(
            provenance,
            "The boundary matrices exceed the exact rank budget; exact homology was not attempted.",
        )

    D2 = _boundary_matrix(tri_edges, triangles)
    D3 = _boundary_matrix(tet_faces, tetrahedra)
    r2 = int(np.linalg.matrix_rank(D2)) if D2.size else 0
    r3 = int(np.linalg.matrix_rank(D3)) if D3.size else 0

    b0 = n - r1
    b1 = m - r1 - r2
    b2 = len(triangles) - r2 - r3

    # Explicit H1 generators: graph cycles whose component orthogonal to im(d2) is independent.
    generators: list[list] = []
    if b1 > 0:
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

    note = "Ranks of real boundary matrices: torsion in integral homology is not detected."
    if b1 > MAX_H1_GENERATORS:
        note += f" Showing {MAX_H1_GENERATORS} of {b1} H1 generators."
    triangle_labels = [[nodes[a], nodes[b], nodes[c]] for a, b, c in triangles]
    value = {"betti_numbers": [int(b0), int(b1), int(b2)], "triangles": triangle_labels, "h1_generators": generators}
    return Result(value, provenance, note=note)


def compute_betti_numbers(G: nx.Graph) -> Result[list[int]]:
    """[b0, b1, b2] of the clique complex of G; SKIPPED exactly when compute_simplicial_homology is."""
    result = compute_simplicial_homology(G)
    betti = None if result.value is None else result.value["betti_numbers"]
    return Result(betti, result.provenance, result.status, result.note)
