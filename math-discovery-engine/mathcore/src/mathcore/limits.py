"""
Cost models and budgets
=======================
How long each mathcore algorithm takes for a given input size, and the
largest input it accepts::

    from mathcore.limits import estimate_seconds, max_input_for

    estimate_seconds("graph.spectral", 500)   # about 0.13 s on the reference machine
    max_input_for("frontiers.ricci", 1.0)     # edges that fit in one second

Each model is a power law t(n) = c * n^k, fitted by least squares in log-log
space to the timings in ``measured``. ``python -m mathcore.calibrate`` takes
those timings on the reference machine below, with one BLAS thread (see
:mod:`mathcore.threads`). The exponents describe the algorithms. The constants
describe the machine, so scale them for other hardware. Outside the measured
range a model is an extrapolation.

A hard limit is the size above which mathcore returns a SKIPPED result, or the
graph parser refuses the input. The limits are written out here so that this
module imports no algorithm. The tests check that each equals the constant its
module enforces.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

REFERENCE_MACHINE = (
    "Intel64 Family 6 Model 170 (18 logical CPUs), Windows 11, Python 3.13.7, NumPy 2.1.3, SciPy 1.18.0, "
    "1 BLAS thread"
)
CALIBRATED_ON = "2026-12-12"


def fit_power_law(sizes: Sequence[float], seconds: Sequence[float]) -> tuple[float, float]:
    """Least-squares fit of log t = log c + k log n. Returns (c, k)."""
    if len(sizes) != len(seconds) or len(sizes) < 2:
        raise ValueError("A power-law fit needs at least two (size, seconds) pairs.")
    if min(sizes) <= 0 or min(seconds) <= 0:
        raise ValueError("A power-law fit needs positive sizes and times.")
    xs = [math.log(n) for n in sizes]
    ys = [math.log(t) for t in seconds]
    x_mean, y_mean = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - x_mean) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("A power-law fit needs at least two different sizes.")
    k = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True)) / sxx
    return math.exp(y_mean - k * x_mean), k


@dataclass(frozen=True)
class CostModel:
    key: str
    algorithm: str
    size: str
    """What n counts."""
    hard_limit: int
    measured: tuple[tuple[int, float], ...]
    """(n, seconds) pairs from the calibration."""
    note: str = ""
    coefficient: float = field(init=False)
    exponent: float = field(init=False)

    def __post_init__(self) -> None:
        sizes, seconds = zip(*self.measured, strict=True)
        c, k = fit_power_law(sizes, seconds)
        object.__setattr__(self, "coefficient", c)
        object.__setattr__(self, "exponent", k)

    @property
    def calibrated(self) -> tuple[int, int]:
        """The smallest and largest sizes measured."""
        sizes = [n for n, _ in self.measured]
        return min(sizes), max(sizes)

    def seconds(self, n: float) -> float:
        """Predicted wall-clock seconds for an input of size n."""
        if n < 0:
            raise ValueError("Input sizes are non-negative.")
        return self.coefficient * n**self.exponent

    def max_size(self, budget_seconds: float) -> int:
        """The largest input predicted to finish within the budget, capped at the hard limit."""
        if budget_seconds <= 0:
            raise ValueError("The time budget must be positive.")
        log_n = (math.log(budget_seconds) - math.log(self.coefficient)) / self.exponent
        if log_n >= math.log(self.hard_limit):
            return self.hard_limit
        return math.floor(math.exp(log_n))


def _model(key: str, algorithm: str, size: str, hard_limit: int, measured: str, note: str = "") -> CostModel:
    """``measured`` as calibrate prints it: "n: t ms, n: t ms, ..."."""
    pairs = []
    for item in measured.split(","):
        n, t = item.split(":")
        pairs.append((int(n), float(t.strip().removesuffix("ms")) / 1000.0))
    return CostModel(key, algorithm, size, hard_limit, tuple(pairs), note)


_MODELS = (
    _model(
        "graph.spectral", "Dense eigendecompositions of the Laplacian and normalised Laplacian", "vertices", 1000,
        "100: 3.5 ms, 200: 14.0 ms, 400: 75.6 ms, 700: 285.8 ms, 1000: 881.9 ms",
    ),
    _model(
        "graph.homology", "Smith normal forms of the boundary matrices of the clique complex", "triangles + tetrahedra", 5000,
        "120: 1.4 ms, 330: 6.5 ms, 715: 10.4 ms, 1365: 24.7 ms, 2380: 56.9 ms",
        "Measured on complete graphs, the densest complexes per vertex. Complexes with holes take longer: finding "
        "H1 generators needs a dense SVD of up to 1.5 million entries.",
    ),
    _model(
        "graph.families", "Family classification: chordality, diameter, radius, girth, clustering", "vertices", 1000,
        "100: 13.2 ms, 250: 64.7 ms, 500: 295.9 ms, 750: 696.5 ms, 1000: 1227.1 ms",
    ),
    _model(
        "graph.isomorphism", "Exact isomorphism by VF2++", "vertices", 150,
        "30: 3.1 ms, 60: 52.1 ms, 90: 438.1 ms, 120: 59.3 ms, 150: 261.5 ms",
        "The search time depends on the instance and is exponential in the worst case. The model fits pairs of "
        "random 3-regular graphs, which 1-WL cannot tell apart.",
    ),
    _model(
        "graph.polynomials",
        "Exact characteristic and Laplacian polynomials over the integers; chromatic polynomial block by block",
        "vertices", 60,
        "15: 505.1 ms, 30: 893.3 ms, 45: 1336.5 ms, 60: 2498.9 ms",
        "Measured on disjoint 4-regular blocks of 15 vertices, the largest block the exponential chromatic "
        "programme accepts. Larger blocks are skipped, so the chromatic part never dominates.",
    ),
    _model(
        "frontiers.ihara", "Bass polynomial by 2n + 1 determinants; Hashimoto eigenvalues", "vertices", 200,
        "20: 2.4 ms, 50: 15.1 ms, 100: 91.0 ms, 150: 363.9 ms, 200: 1535.5 ms",
    ),
    _model(
        "frontiers.ricci", "Ollivier-Ricci curvature: one optimal-transport LP per edge", "edges", 1000,
        "100: 192.5 ms, 250: 522.7 ms, 500: 1117.1 ms, 750: 2072.9 ms, 1000: 3567.5 ms",
    ),
    _model(
        "frontiers.tropical", "Newton polygon, lattice points and tropical corner locus", "monomials", 40,
        "4: 1.8 ms, 9: 3.6 ms, 16: 17.5 ms, 25: 66.9 ms, 36: 200.0 ms",
    ),
    _model(
        "knot.torus", "Torus knot: Alexander polynomial and the Gauss linking integral", "sample points", 720,
        "200: 6.3 ms, 300: 13.0 ms, 450: 33.2 ms, 600: 56.3 ms, 720: 78.6 ms",
    ),
    _model(
        "manifold.surface", "Mesh, curvatures and cotangent-Laplacian harmonics", "vertices", 1024,
        "64: 48.4 ms, 144: 139.4 ms, 256: 229.9 ms, 576: 662.3 ms, 1024: 1593.4 ms",
    ),
    _model(
        "variety.isosurface", "Marching cubes on a res^3 grid, plus the symbolic analysis", "voxels", 64**3,
        "4096: 24.6 ms, 13824: 30.0 ms, 32768: 37.7 ms, 110592: 73.5 ms, 262144: 119.4 ms",
        "Excludes the symbolic analysis of hard equations, which stops at its own timeout (5 s by default).",
    ),
    _model(
        "tda.persistence", "Vietoris-Rips persistent homology (ripser), H0 and H1", "points", 600,
        "100: 7.9 ms, 200: 37.4 ms, 300: 135.8 ms, 450: 340.9 ms, 600: 1394.8 ms",
    ),
    _model(
        "gnn.playground", "One forward pass of an untrained GCN or GAT", "vertices", 500,
        "50: 2.8 ms, 100: 4.7 ms, 200: 8.8 ms, 350: 11.3 ms, 500: 25.0 ms",
    ),
    _model(
        "oracle.laws", "Null-space law discovery with small-graph counterexamples, and an isolation forest", "samples", 5000,
        "100: 289.1 ms, 500: 346.4 ms, 1000: 343.3 ms, 2500: 388.8 ms, 5000: 573.7 ms",
        "Dominated by the fixed cost of fitting the isolation forest. The first call in a process also tabulates the "
        "1,252 small graphs used as counterexamples, about 1 s.",
    ),
)

COST_MODELS: Mapping[str, CostModel] = MappingProxyType({model.key: model for model in _MODELS})


def cost_model(key: str) -> CostModel:
    """The model for ``key`` (for example "graph.spectral"). Raises KeyError for unknown keys."""
    try:
        return COST_MODELS[key]
    except KeyError:
        raise KeyError(f"No cost model {key!r}; the models are {', '.join(COST_MODELS)}.") from None


def estimate_seconds(key: str, n: float) -> float:
    """Predicted seconds for an input of size n on the reference machine."""
    return cost_model(key).seconds(n)


def max_input_for(key: str, budget_seconds: float) -> int:
    """The largest input predicted to finish within the budget, capped at the hard limit."""
    return cost_model(key).max_size(budget_seconds)
