"""
Visual Mathematical Discovery Engine - Topology Module (Phase 1 Deep Math)
==========================================================================
Computes Combinatorial & Normalized Laplacians, Cheeger Conductance Bounds,
Multi-Scale Heat Kernel Signatures (HKS), and Simplicial Homology with
explicit H1 non-bounding cycle generators.
"""

from __future__ import annotations

import logging

import networkx as nx
import numpy as np
import scipy.linalg as la
from scipy.sparse import diags as sparse_diags
from scipy.sparse import identity as sparse_identity

log = logging.getLogger("math-engine.topology")


def compute_spectral_topology(G: nx.Graph) -> dict:
    """
    Computes spectral graph theory invariants:
    - Combinatorial Laplacian eigenvalues & Fiedler vector
    - Normalized Laplacian eigenvalues & spectral gap
    - Cheeger inequality bounds on graph conductance: h_lower <= h(G) <= h_upper
    - Multi-scale Heat Kernel Signatures (diffusion timescales t = 0.1, 1.0, 10.0)
    """
    n = G.number_of_nodes()
    if n == 0:
        return {
            "laplacian_eigenvalues": [],
            "fiedler_vector": {},
            "algebraic_connectivity": 0.0,
            "normalized_eigenvalues": [],
            "spectral_gap": 0.0,
            "cheeger_bounds": {"lower": 0.0, "upper": 0.0},
            "heat_kernel_signatures": {"0.1": {}, "1.0": {}, "10.0": {}},
        }

    nodes = list(G.nodes())

    # 1. Combinatorial Laplacian L = D - A
    L = nx.laplacian_matrix(G).toarray()
    eigenvalues, eigenvectors = la.eigh(L)

    # Numerical cleanup
    eigenvalues[np.abs(eigenvalues) < 1e-10] = 0.0
    eigenvectors[np.abs(eigenvectors) < 1e-10] = 0.0

    idx = eigenvalues.argsort()
    eigenvalues = eigenvalues[idx]
    eigenvectors = eigenvectors[:, idx]

    alg_conn = float(eigenvalues[1]) if len(eigenvalues) > 1 else 0.0
    fiedler_vec_array = eigenvectors[:, 1] if len(eigenvalues) > 1 else np.zeros(n)
    fiedler_vector = {node: round(float(val), 6) for node, val in zip(nodes, fiedler_vec_array, strict=True)}

    # 2. Normalized Laplacian L_norm = D^{-1/2} L D^{-1/2}
    degrees = np.array([float(d) for _, d in G.degree()])
    inv_sqrt_deg = np.zeros(n)
    non_zero_deg = degrees > 0
    inv_sqrt_deg[non_zero_deg] = 1.0 / np.sqrt(degrees[non_zero_deg])
    D_inv_sqrt = np.diag(inv_sqrt_deg)

    L_norm = D_inv_sqrt @ L @ D_inv_sqrt
    norm_eigenvalues, norm_eigenvectors = la.eigh(L_norm)
    norm_eigenvalues[np.abs(norm_eigenvalues) < 1e-10] = 0.0
    norm_eigenvalues = np.sort(norm_eigenvalues)

    spectral_gap = float(norm_eigenvalues[1]) if len(norm_eigenvalues) > 1 else 0.0

    # 3. Cheeger Conductance Bounds
    # Cheeger Inequality: nu_1 / 2 <= h(G) <= sqrt(2 * nu_1)
    if nx.is_connected(G) and n > 1 and spectral_gap > 0:
        cheeger_lower = round(spectral_gap / 2.0, 5)
        cheeger_upper = round(float(np.sqrt(min(4.0, max(0.0, 2.0 * spectral_gap)))), 5)
    else:
        cheeger_lower = 0.0
        cheeger_upper = 0.0

    # 4. Multi-Scale Heat Kernel Signatures: HKS_t(u) = sum_i exp(-t * lambda_i) * (phi_i(u))^2
    timescales = [0.1, 1.0, 10.0]
    hks_dict = {}
    for t in timescales:
        # Vectorized over all nodes u
        exp_factors = np.exp(-t * eigenvalues)
        hks_vals = np.sum(exp_factors * (eigenvectors ** 2), axis=1)
        max_v = np.max(hks_vals) if np.max(hks_vals) > 0 else 1.0
        min_v = np.min(hks_vals)
        denom = (max_v - min_v) if (max_v - min_v) > 1e-9 else 1.0
        hks_norm = (hks_vals - min_v) / denom
        hks_dict[str(t)] = {node: round(float(val), 5) for node, val in zip(nodes, hks_norm, strict=True)}

    return {
        "laplacian_eigenvalues": [round(float(val), 5) for val in eigenvalues],
        "fiedler_vector": fiedler_vector,
        "algebraic_connectivity": round(alg_conn, 5),
        "normalized_eigenvalues": [round(float(val), 5) for val in norm_eigenvalues],
        "spectral_gap": round(spectral_gap, 5),
        "cheeger_bounds": {"lower": cheeger_lower, "upper": cheeger_upper},
        "heat_kernel_signatures": hks_dict,
    }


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


def _homology_result(betti, triangles, generators, status, note):
    return {
        "betti_numbers": betti,
        "triangles": triangles,
        "h1_generators": generators,
        "homology_status": status,
        "homology_note": note,
    }


def compute_simplicial_homology(G: nx.Graph) -> dict:
    """
    Betti numbers (b0, b1, b2) of the clique (flag) complex of G, its
    triangles, and explicit H1 generators.

    homology_status is one of:
      "computed" - betti_numbers are exact (up to floating-point rank, see note)
      "skipped"  - the complex exceeds the exact budget; betti_numbers is None
      "failed"   - an internal error occurred; betti_numbers is None
    A skipped or failed computation is never reported as Betti numbers.
    """
    n = G.number_of_nodes()
    if n == 0:
        return _homology_result([0, 0, 0], [], [], "computed", "")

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
        return _homology_result(
            None, [], [], "skipped",
            f"The clique complex has more than {MAX_HOMOLOGY_SIMPLICES:,} triangles and tetrahedra; "
            "exact homology was not attempted. b0 (connected components) is reported in the graph metadata.",
        )
    triangles, tetrahedra = cliques

    try:
        # rank d1 is exactly n - (number of components) for any graph: no numerics needed.
        r1 = n - components

        # Only edges that bound a triangle can appear in im(d2); restrict rows to keep matrices small.
        tri_edges = sorted({face for t in triangles for face in ((t[0], t[1]), (t[0], t[2]), (t[1], t[2]))})
        tet_faces = sorted({t[:i] + t[i + 1:] for t in tetrahedra for i in range(4)})
        if len(tri_edges) * len(triangles) > MAX_BOUNDARY_MATRIX_ENTRIES or \
                len(tet_faces) * len(tetrahedra) > MAX_BOUNDARY_MATRIX_ENTRIES:
            return _homology_result(
                None, [], [], "skipped",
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
        return _homology_result([int(b0), int(b1), int(b2)], triangle_labels, generators, "computed", note)

    except Exception:  # noqa: BLE001 - report, never guess
        log.exception("Simplicial homology computation failed")
        return _homology_result(None, [], [], "failed", "Exact homology computation failed for this graph.")


# --- Structural saliency --------------------------------------------------------


def compute_structural_saliency(G: nx.Graph) -> dict:
    """
    Two-step random-walk in-flow: s = 1^T P^2 with P = (A + I) row-normalised,
    min-max scaled to [0, 1]. High values are vertices into which a two-step
    random walk from a uniformly random start is most likely to arrive.

    This is the exact closed form of the "GCN gradient saliency" the engine
    previously computed with a freshly randomised, untrained network and
    constant input features: whenever that network did not collapse to all
    zeros (25-75% of calls), its output equalled this vector. It is
    deterministic and needs no neural network.
    """
    n = G.number_of_nodes()
    if n == 0:
        return {"scores": {}, "note": ""}
    nodes = list(G.nodes())
    A = nx.adjacency_matrix(G, nodelist=nodes).astype(float) + sparse_identity(n, format="csr")
    row_sums = np.asarray(A.sum(axis=1)).ravel()
    P = sparse_diags(1.0 / row_sums) @ A
    inflow = P.T @ (P.T @ np.ones(n))
    lo, hi = float(inflow.min()), float(inflow.max())
    if hi - lo <= 1e-12:
        return {
            "scores": {node: 0.0 for node in nodes},
            "note": "Uniform: every vertex receives the same two-step random-walk flow, so no vertex stands out.",
        }
    return {"scores": {node: round(float((v - lo) / (hi - lo)), 4) for node, v in zip(nodes, inflow, strict=True)}, "note": ""}


def compute_betti_numbers(G: nx.Graph) -> list[int] | None:
    """Backward compatibility wrapper returning [b0, b1, b2], or None if homology was skipped or failed."""
    return compute_simplicial_homology(G)["betti_numbers"]
