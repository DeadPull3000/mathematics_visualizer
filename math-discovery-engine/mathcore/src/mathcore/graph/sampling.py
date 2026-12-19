"""
Random graph samples
====================
Erdős–Rényi graphs of random size and density, with their basic invariants:
the raw material for the conjecture oracle and the batch explorer.

Every sample is reproducible: the seed used is recorded in the provenance,
and passing it back reproduces the same graphs.
"""

from __future__ import annotations

import hashlib
import random
import secrets

import networkx as nx
import numpy as np

from mathcore.graph.spectral import eigenvalue_error_bound
from mathcore.provenance import Exactness, Provenance, Result, libraries, timed

MIN_VERTICES, MAX_VERTICES = 5, 30
MIN_EDGE_PROBABILITY, MAX_EDGE_PROBABILITY = 0.05, 0.95
DECIMALS = 4

Sample = dict[str, float | int]


def new_seed() -> int:
    """A fresh 63-bit seed from the operating system's entropy source."""
    return secrets.randbits(63)


def stream_seed(seed: int, index: int) -> int:
    """
    The seed of sample ``index`` of a streamed ensemble with seed ``seed``. Each sample depends only on
    (seed, index), so a stream can resume at any index and still produce the same ensemble.
    """
    digest = hashlib.sha256(f"mathcore.stream:{seed}:{index}".encode()).digest()
    return int.from_bytes(digest[:8], "big") >> 1


def _sample(sample_id: int, rng: random.Random) -> Sample:
    N = rng.randint(MIN_VERTICES, MAX_VERTICES)
    p = rng.uniform(MIN_EDGE_PROBABILITY, MAX_EDGE_PROBABILITY)
    G = nx.erdos_renyi_graph(N, p, seed=rng)

    L = nx.laplacian_matrix(G).toarray()
    eigenvalues = np.sort(np.linalg.eigvalsh(L))
    alg_conn = float(eigenvalues[1]) if len(eigenvalues) > 1 else 0.0

    return {
        "id": sample_id,
        "vertices": G.number_of_nodes(),
        "edges": G.number_of_edges(),
        "density": round(float(nx.density(G)), DECIMALS),
        "algebraic_connectivity": round(alg_conn, DECIMALS),
        "betti_0": nx.number_connected_components(G),
    }


def _provenance(seed: int) -> Provenance:
    return Provenance(
        f"Erdős–Rényi G(n, p) with n uniform on {{{MIN_VERTICES}..{MAX_VERTICES}}} and p uniform on "
        f"[{MIN_EDGE_PROBABILITY}, {MAX_EDGE_PROBABILITY}] (networkx.erdos_renyi_graph, Python's Mersenne "
        "Twister); density; connected components; algebraic connectivity by numpy.linalg.eigvalsh of L = D - A",
        Exactness.NUMERIC,
        complexity=f"O(n^3) per sample, n <= {MAX_VERTICES}",
        # Largest Laplacian: K_30, ||L||_2 = 30. Density and lambda_2 are rounded to 4 decimals.
        error_bound=eigenvalue_error_bound(MAX_VERTICES, float(MAX_VERTICES), DECIMALS),
        libraries=libraries("networkx", "numpy"),
        seed=seed,
    )


@timed
def generate_single_sample(sample_id: int, seed: int | None = None) -> Result[Sample]:
    """The invariants of one random graph. ``seed=None`` draws a fresh seed; either way it is recorded."""
    seed = new_seed() if seed is None else seed
    return Result(_sample(sample_id, random.Random(seed)), _provenance(seed))


@timed
def generate_batch_data(num_samples: int = 100, seed: int | None = None) -> Result[list[Sample]]:
    """
    The invariants of ``num_samples`` random graphs, all drawn from one generator
    seeded with ``seed`` (``None`` draws a fresh seed; either way it is recorded).
    """
    seed = new_seed() if seed is None else seed
    rng = random.Random(seed)
    return Result([_sample(i, rng) for i in range(num_samples)], _provenance(seed))
