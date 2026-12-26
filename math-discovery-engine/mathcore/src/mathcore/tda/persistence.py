"""
Persistent homology of point clouds
===================================
Sampled point clouds (circle, sphere, uniform noise) and their Vietoris-Rips
persistence barcodes in dimensions 0 and 1.
"""

from __future__ import annotations

import math
import secrets
from typing import Any

import numpy as np
from ripser import ripser

from mathcore.provenance import Exactness, Provenance, Result, libraries, skipped, timed

# Budget: Vietoris-Rips persistence grows roughly cubically with the number of points.
MAX_POINTS = 600

PERSISTENCE_ALGORITHM = (
    "Vietoris-Rips filtration of the Euclidean distances, persistent homology in dimensions 0 and 1 over Z/2 "
    "(ripser); infinite deaths are drawn at 1.2 times the largest finite death"
)


def generate_point_cloud(
    shape: str, num_points: int, noise_level: float, rng: np.random.Generator | None = None
) -> np.ndarray:
    """
    Generate an N x 3 point cloud scaled by 50 for the 3D visualizer, drawing
    from ``rng`` (a fresh, unseeded generator when None).
    
    Supported shapes:
    - 'noisy_circle': Points sampled along a 2D circle with Gaussian noise.
    - 'noisy_sphere': Points sampled across a 3D sphere using spherical coordinates with Gaussian noise.
    - 'random_noise': Points uniformly distributed in a 3D bounding box.
    """
    shape_norm = (shape or "").lower().strip()
    noise_scale = max(0.0, float(noise_level))
    rng = np.random.default_rng() if rng is None else rng

    if shape_norm in ("noisy_circle", "circle"):
        theta = rng.uniform(0.0, 2.0 * math.pi, size=num_points)
        x = np.cos(theta)
        y = np.sin(theta)
        z = np.zeros(num_points)
        if noise_scale > 0:
            x += rng.normal(scale=noise_scale, size=num_points)
            y += rng.normal(scale=noise_scale, size=num_points)
            z += rng.normal(scale=noise_scale, size=num_points)
        points = np.column_stack([x, y, z])
    elif shape_norm in ("noisy_sphere", "sphere"):
        u = rng.uniform(0.0, 1.0, size=num_points)
        v = rng.uniform(0.0, 1.0, size=num_points)
        theta = 2.0 * math.pi * u
        phi = np.arccos(2.0 * v - 1.0)
        x = np.sin(phi) * np.cos(theta)
        y = np.sin(phi) * np.sin(theta)
        z = np.cos(phi)
        if noise_scale > 0:
            x += rng.normal(scale=noise_scale, size=num_points)
            y += rng.normal(scale=noise_scale, size=num_points)
            z += rng.normal(scale=noise_scale, size=num_points)
        points = np.column_stack([x, y, z])
    elif shape_norm in ("random_noise", "noise", "box"):
        points = rng.uniform(-1.0, 1.0, size=(num_points, 3))
    else:
        raise ValueError(
            f"Unsupported shape '{shape}'. Expected 'noisy_circle', 'noisy_sphere', or 'random_noise'."
        )

    # Scale coordinates by 50 for the visualizer
    return points * 50.0


@timed
def compute_persistent_homology(points: np.ndarray) -> Result[dict[str, list[list[float]]]]:
    """
    Persistence barcodes (birth, death) in dimensions 0 and 1 of the Vietoris-Rips
    filtration of ``points``. Infinite death times are replaced by 1.2 times the
    largest finite death, so every bar can be drawn. Returns a SKIPPED result
    for more than MAX_POINTS points.
    """
    if len(points) > MAX_POINTS:
        return skipped(_persistence_provenance(), _too_many_points(len(points)))
    diagrams = ripser(points, maxdim=1)["dgms"]
    
    # Collect all finite death times to compute a finite replacement for np.inf
    finite_deaths = []
    for dgm in diagrams[:2]:
        if len(dgm) > 0:
            fin = dgm[~np.isinf(dgm[:, 1]), 1]
            if len(fin) > 0:
                finite_deaths.extend(fin)

    max_death = float(np.max(finite_deaths)) if finite_deaths else 10.0
    inf_replacement = float(max_death * 1.2) if max_death > 0 else 10.0

    # Process H0 (0D components)
    h0 = np.array(diagrams[0], dtype=float, copy=True)
    if len(h0) > 0:
        h0[np.isinf(h0)] = inf_replacement

    # Process H1 (1D loops)
    if len(diagrams) > 1 and len(diagrams[1]) > 0:
        h1 = np.array(diagrams[1], dtype=float, copy=True)
        h1[np.isinf(h1)] = inf_replacement
    else:
        h1 = np.empty((0, 2), dtype=float)

    return Result({"H0": h0.tolist(), "H1": h1.tolist()}, _persistence_provenance())


def _persistence_provenance() -> Provenance:
    return Provenance(
        PERSISTENCE_ALGORITHM,
        Exactness.NUMERIC,
        "O(N^3) in the worst case for N points",
        libraries=libraries("numpy", "ripser"),
    )


def _too_many_points(n: int) -> str:
    return f"Persistent homology is limited to {MAX_POINTS} points (this cloud has {n})."


@timed
def process_tda(shape: str, num_points: int, noise_level: float, seed: int | None = None) -> Result[dict[str, Any]]:
    """
    Sample a point cloud of the given shape and compute its persistence barcodes.
    The value holds the points as nodes plus the H0 and H1 barcodes. ``seed=None``
    draws a fresh seed; either way it is recorded in the provenance.
    """
    if num_points < 1:
        raise ValueError("A point cloud needs at least one point.")
    if num_points > MAX_POINTS:
        return skipped(_persistence_provenance(), _too_many_points(num_points))
    seed = secrets.randbits(53) if seed is None else seed  # exact as a JSON number
    points = generate_point_cloud(shape, num_points, noise_level, np.random.default_rng(seed))
    persistence = compute_persistent_homology(points)
    barcodes = persistence.unwrap()
    nodes = [
        {
            "id": i,
            "fx": float(points[i, 0]),
            "fy": float(points[i, 1]),
            "fz": float(points[i, 2]),
        }
        for i in range(len(points))
    ]
    provenance = Provenance(
        f"{num_points} points sampled from {shape} with Gaussian noise {noise_level:g} (numpy PCG64, scaled by 50); "
        f"{PERSISTENCE_ALGORITHM}",
        persistence.provenance.exactness,
        persistence.provenance.complexity,
        libraries=libraries("numpy", "ripser"),
        seed=seed,
    )
    return Result({"nodes": nodes, "barcodes": barcodes}, provenance)
