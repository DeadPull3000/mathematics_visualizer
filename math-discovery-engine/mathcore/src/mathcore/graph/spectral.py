"""
Spectral graph invariants
=========================
Combinatorial and normalised Laplacian spectra, the Fiedler vector, Cheeger
bounds on conductance, and multi-scale heat kernel signatures.
"""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np
import scipy.linalg as la

from mathcore.provenance import Exactness, Provenance, Result, libraries, timed

DECIMALS = 5
HEAT_KERNEL_TIMESCALES = (0.1, 1.0, 10.0)
# Eigenvalues closer to zero than this are reported as exactly zero.
ZERO_CLEANUP = 1e-10


def eigenvalue_error_bound(n: int, spectral_norm: float, decimals: int = DECIMALS) -> float:
    """
    Absolute error bound for eigenvalues of an n x n symmetric matrix computed by
    LAPACK and rounded to ``decimals`` places: backward stability gives
    |computed - true| <= p(n) * eps * ||A||_2 (LAPACK Users' Guide, section 4.7),
    taken here with p(n) = n, plus the zero cleanup and the display rounding.
    """
    return n * float(np.finfo(float).eps) * max(spectral_norm, 1.0) + ZERO_CLEANUP + 0.5 * 10.0**-decimals


def _empty_spectrum() -> dict[str, Any]:
    return {
        "laplacian_eigenvalues": [],
        "fiedler_vector": {},
        "algebraic_connectivity": 0.0,
        "normalized_eigenvalues": [],
        "spectral_gap": 0.0,
        "cheeger_bounds": {"lower": 0.0, "upper": 0.0},
        "heat_kernel_signatures": {str(t): {} for t in HEAT_KERNEL_TIMESCALES},
    }


@timed
def compute_spectral_topology(G: nx.Graph) -> Result[dict[str, Any]]:
    """
    Spectral invariants of G:

    - eigenvalues of the combinatorial Laplacian L = D - A, the algebraic
      connectivity lambda_2 and a Fiedler vector,
    - eigenvalues of the normalised Laplacian D^-1/2 L D^-1/2 and its spectral gap nu_2,
    - Cheeger bounds on the conductance h(G), nu_2 / 2 <= h(G) <= sqrt(2 nu_2)
      (both 0 for disconnected graphs),
    - heat kernel signatures HKS_t(u) = sum_i exp(-t lambda_i) phi_i(u)^2 at
      t = 0.1, 1 and 10, min-max scaled per timescale.
    """
    n = G.number_of_nodes()
    algorithm = (
        "Dense symmetric eigendecomposition (LAPACK via scipy.linalg.eigh) of L = D - A and of "
        "D^-1/2 L D^-1/2; Cheeger inequality nu_2/2 <= h(G) <= sqrt(2 nu_2); heat kernel signatures from "
        "the eigenpairs of L"
    )
    if n == 0:
        return Result(_empty_spectrum(), Provenance(algorithm, Exactness.EXACT, "O(1)", libraries=libraries()))

    nodes = list(G.nodes())

    # 1. Combinatorial Laplacian L = D - A
    L = nx.laplacian_matrix(G).toarray()
    eigenvalues, eigenvectors = la.eigh(L)

    # Numerical cleanup
    eigenvalues[np.abs(eigenvalues) < ZERO_CLEANUP] = 0.0
    eigenvectors[np.abs(eigenvectors) < ZERO_CLEANUP] = 0.0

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
    norm_eigenvalues = la.eigh(L_norm, eigvals_only=True)
    norm_eigenvalues[np.abs(norm_eigenvalues) < ZERO_CLEANUP] = 0.0
    norm_eigenvalues = np.sort(norm_eigenvalues)

    spectral_gap = float(norm_eigenvalues[1]) if len(norm_eigenvalues) > 1 else 0.0

    # 3. Cheeger Conductance Bounds
    # Cheeger Inequality: nu_1 / 2 <= h(G) <= sqrt(2 * nu_1)
    if nx.is_connected(G) and n > 1 and spectral_gap > 0:
        cheeger_lower = round(spectral_gap / 2.0, DECIMALS)
        cheeger_upper = round(float(np.sqrt(min(4.0, max(0.0, 2.0 * spectral_gap)))), DECIMALS)
    else:
        cheeger_lower = 0.0
        cheeger_upper = 0.0

    # 4. Multi-Scale Heat Kernel Signatures: HKS_t(u) = sum_i exp(-t * lambda_i) * (phi_i(u))^2
    hks_dict = {}
    for t in HEAT_KERNEL_TIMESCALES:
        # Vectorized over all nodes u
        exp_factors = np.exp(-t * eigenvalues)
        hks_vals = np.sum(exp_factors * (eigenvectors**2), axis=1)
        max_v = np.max(hks_vals) if np.max(hks_vals) > 0 else 1.0
        min_v = np.min(hks_vals)
        denom = (max_v - min_v) if (max_v - min_v) > 1e-9 else 1.0
        hks_norm = (hks_vals - min_v) / denom
        hks_dict[str(t)] = {node: round(float(val), DECIMALS) for node, val in zip(nodes, hks_norm, strict=True)}

    value = {
        "laplacian_eigenvalues": [round(float(val), DECIMALS) for val in eigenvalues],
        "fiedler_vector": fiedler_vector,
        "algebraic_connectivity": round(alg_conn, DECIMALS),
        "normalized_eigenvalues": [round(float(val), DECIMALS) for val in norm_eigenvalues],
        "spectral_gap": round(spectral_gap, DECIMALS),
        "cheeger_bounds": {"lower": cheeger_lower, "upper": cheeger_upper},
        "heat_kernel_signatures": hks_dict,
    }

    libs = libraries("numpy", "scipy", "networkx")
    laplacian_bound = eigenvalue_error_bound(n, float(eigenvalues[-1]))  # ||L||_2 = lambda_max, L is PSD
    normalized_bound = eigenvalue_error_bound(n, 2.0)  # the normalised Laplacian has norm <= 2
    laplacian = Provenance("scipy.linalg.eigh of L = D - A", Exactness.NUMERIC, "O(n^3)", laplacian_bound, libs)
    normalized = Provenance(
        "scipy.linalg.eigh of D^-1/2 L D^-1/2", Exactness.NUMERIC, "O(n^3)", normalized_bound, libs
    )
    provenance = Provenance(
        algorithm,
        Exactness.NUMERIC,
        complexity="O(n^3) for n vertices",
        # Eigenvectors (Fiedler vector, heat kernel signatures) have no bound: they are ill-conditioned
        # when eigenvalues are close, and not unique when they are repeated.
        error_bound=None,
        libraries=libs,
        parts={
            "laplacian_eigenvalues": laplacian,
            "algebraic_connectivity": laplacian,
            "normalized_eigenvalues": normalized,
            "spectral_gap": normalized,
        },
    )
    return Result(value, provenance)
