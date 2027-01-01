"""
Structural saliency
===================
A deterministic, closed-form vertex saliency: where a two-step random walk
from a uniformly random start is most likely to arrive.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import networkx as nx
import numpy as np
from scipy.sparse import diags as sparse_diags
from scipy.sparse import identity as sparse_identity

from mathcore.provenance import Exactness, Provenance, Result, libraries, timed

METHOD = "Two-step random-walk in-flow 1ᵀP² (P = row-normalised A + I)"
DECIMALS = 4


@timed
def compute_structural_saliency(G: nx.Graph) -> Result[dict[Any, float]]:
    """
    Two-step random-walk in-flow: s = 1^T P^2 with P = (A + I) row-normalised,
    min-max scaled to [0, 1]. High values are vertices into which a two-step
    random walk from a uniformly random start is most likely to arrive.

    The value maps each vertex to its score. When every vertex receives the
    same flow, all scores are 0 and the note says the graph is uniform.

    This is the exact closed form of the "GCN gradient saliency" the engine
    previously computed with a freshly randomised, untrained network and
    constant input features: whenever that network did not collapse to all
    zeros (25-75% of calls), its output equalled this vector. It is
    deterministic and needs no neural network.
    """
    n = G.number_of_nodes()
    provenance = Provenance(
        f"{METHOD}, min-max scaled to [0, 1]; sparse matrix-vector products (scipy.sparse)",
        Exactness.NUMERIC,
        complexity="O(|V| + |E|)",
        libraries=libraries("numpy", "scipy", "networkx"),
    )
    if n == 0:
        return Result({}, provenance)
    nodes = list(G.nodes())
    A = nx.adjacency_matrix(G, nodelist=nodes).astype(float) + sparse_identity(n, format="csr")
    row_sums = np.asarray(A.sum(axis=1)).ravel()
    P = sparse_diags(1.0 / row_sums) @ A
    inflow = P.T @ (P.T @ np.ones(n))
    lo, hi = float(inflow.min()), float(inflow.max())
    if hi - lo <= 1e-12:
        return Result(
            {node: 0.0 for node in nodes},
            provenance,
            note="Uniform: every vertex receives the same two-step random-walk flow, so no vertex stands out.",
        )
    scores = {node: round(float((v - lo) / (hi - lo)), DECIMALS) for node, v in zip(nodes, inflow, strict=True)}
    # Each in-flow entry is a sum of at most n products of probabilities: absolute error <= 4 n eps hi.
    # Min-max scaling divides that (twice, to first order) by hi - lo; then the display rounding.
    flow_error = 4 * n * float(np.finfo(float).eps) * hi
    bound = 2 * flow_error / (hi - lo) + 0.5 * 10.0**-DECIMALS
    return Result(scores, replace(provenance, error_bound=bound))
