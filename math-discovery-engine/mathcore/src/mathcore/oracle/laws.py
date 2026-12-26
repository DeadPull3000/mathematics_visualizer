"""
Conjecture oracle
=================
Proposes linear and quadratic laws connecting graph invariants, and flags
anomalous samples with an isolation forest.

A law is an exact rational relation. It is found as a null vector of the
sample matrix, on part of the samples; it must then hold on *every* sample,
those held out included, to within the rounding of the data. Last, it is
tried on all 1,252 graphs with 1 to 7 vertices, which often refutes it as a
statement about graphs in general: a sample of connected graphs satisfies
b0 = 1, but two isolated vertices do not.

Everything here is heuristic: surviving is evidence, not proof.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Literal, NamedTuple

import networkx as nx
import numpy as np
from sklearn.ensemble import IsolationForest

from mathcore.provenance import Exactness, Provenance, Result, libraries, skipped, timed

# Budget: the regressions and the isolation forest grow with the number of samples.
MAX_ROWS = 5_000
#: Half a unit in the last place of the rounded invariants (mathcore.graph.sampling rounds to 4 decimals).
ROUNDING = 5e-5
HOLDOUT_FRACTION = 0.3
SPLIT_SEED = 0
#: Coefficients are rationals with denominators up to this.
MAX_DENOMINATOR = 60
#: Samples beyond the number of columns that a search needs. Fewer, and chance relations are likely.
SPARE_ROWS = 2
ATLAS_MAX_VERTICES = 7

_SEARCH = (
    "each column scaled by its largest entry; null space by SVD (numpy.linalg.svd) of 70% of the samples (split with "
    f"seed {SPLIT_SEED}); reduced to one law per leading term, with coefficients rounded to fractions with denominators "
    f"up to {MAX_DENOMINATOR}; kept only if every sample, the held-out 30% included, satisfies it to within the "
    f"rounding of the data; then tested on all graphs with 1 to {ATLAS_MAX_VERTICES} vertices"
)
LINEAR_ALGORITHM = f"Laws among V, E, b0, lambda_2 and 1: {_SEARCH}"
POLYNOMIAL_ALGORITHM = (
    f"Laws among V, E, b0, V^2, E^2, V E, rho binom(V, 2) and 1: {_SEARCH}. Consequences of the linear laws are left out"
)
ANOMALY_ALGORITHM = (
    "Isolation forest (scikit-learn, contamination 0.08, random_state 42) on [V, E, rho, b0, lambda_2]; the "
    "lowest decision scores are reported with rule-based reasons"
)

Columns = Mapping[str, np.ndarray]


class Feature(NamedTuple):
    """One column of the sample matrix."""

    name: str
    needs: tuple[str, ...]
    """Invariants it is computed from; without them in the data, the column is left out."""
    value: Callable[[Columns], np.ndarray]
    uncertainty: Callable[[Columns], np.ndarray | float]
    """Largest error of the value caused by rounding in the data."""


def _binomial(c: Columns) -> np.ndarray:
    return c["vertices"] * (c["vertices"] - 1) / 2


_V = Feature("V", ("vertices",), lambda c: c["vertices"], lambda c: 0.0)
_E = Feature("E", ("edges",), lambda c: c["edges"], lambda c: 0.0)
_B0 = Feature("β₀", ("betti_0",), lambda c: c["betti_0"], lambda c: 0.0)
_LAMBDA = Feature("λ₂", ("algebraic_connectivity",), lambda c: c["algebraic_connectivity"], lambda c: ROUNDING)
_V2 = Feature("V²", ("vertices",), lambda c: c["vertices"] ** 2, lambda c: 0.0)
_E2 = Feature("E²", ("edges",), lambda c: c["edges"] ** 2, lambda c: 0.0)
_VE = Feature("V·E", ("vertices", "edges"), lambda c: c["vertices"] * c["edges"], lambda c: 0.0)
_RHO = Feature(
    "ρ·binom(V,2)", ("density", "vertices"), lambda c: c["density"] * _binomial(c), lambda c: ROUNDING * _binomial(c)
)
_ONE = Feature("1", (), lambda c: np.ones_like(next(iter(c.values()))), lambda c: 0.0)

LINEAR_FEATURES = (_V, _E, _B0, _LAMBDA, _ONE)
POLYNOMIAL_FEATURES = (_V, _E, _B0, _V2, _E2, _VE, _RHO, _ONE)
#: Which term a law is solved for, most complicated first, so that laws read "E = V - 1", not "1 = V - E".
_LEADING = ("ρ·binom(V,2)", "E²", "V·E", "V²", "λ₂", "E", "β₀", "V", "1")

Law = dict[str, Fraction]
"""Nonzero coefficients by feature name; the law says that the combination is zero."""


@dataclass(frozen=True, slots=True)
class Conjecture:
    """A law that every sample satisfies, and what happened when it was tried on small graphs."""

    kind: Literal["linear", "polynomial"]
    equation: str
    coefficients: dict[str, str]
    """Feature name -> integer coefficient, as text."""
    max_residual: float
    """Largest absolute value of the left-hand side over the samples; nonzero only through rounding."""
    training_samples: int
    held_out_samples: int
    graphs_tested: int
    counterexample: dict[str, Any] | None
    """The first small graph that violates the law: its vertices, edges and invariants. None: none does."""


def _provenance(algorithm: str, complexity: str) -> Provenance:
    return Provenance(
        algorithm, Exactness.HEURISTIC, complexity, libraries=libraries("numpy", "networkx", "scikit-learn")
    )


def _too_many_rows(batch_data: list[dict]) -> str | None:
    if len(batch_data) <= MAX_ROWS:
        return None
    return f"Law discovery is limited to {MAX_ROWS:,} samples (this batch has {len(batch_data):,})."


def _columns(batch_data: list[dict]) -> dict[str, np.ndarray]:
    """The invariants that every sample has, as columns."""
    columns = {}
    for name in ("vertices", "edges", "density", "algebraic_connectivity", "betti_0"):
        if all(name in row for row in batch_data):
            try:
                column = np.array([float(row[name]) for row in batch_data])
            except (TypeError, ValueError):
                raise ValueError(f"Every sample's {name!r} must be a number.") from None
            if not np.isfinite(column).all():
                raise ValueError(f"Every sample's {name!r} must be finite.")
            columns[name] = column
    return columns


def _matrices(features: Sequence[Feature], columns: Columns) -> tuple[np.ndarray, np.ndarray]:
    """The sample matrix, and the uncertainty of each of its entries."""
    values = [f.value(columns) for f in features]
    errors = [np.broadcast_to(f.uncertainty(columns), v.shape) for f, v in zip(features, values, strict=True)]
    return np.column_stack(values), np.column_stack(errors)


def _violations(law: Law, features: Sequence[Feature], X: np.ndarray, D: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The law's left-hand side on every row, and whether it is too large to be rounding."""
    a = np.array([float(law.get(f.name, 0)) for f in features])
    residual = X @ a
    allowed = D @ np.abs(a) + 1e-9 * (1 + np.abs(X) @ np.abs(a))
    return residual, np.abs(residual) > allowed


def _reduce(N: np.ndarray, order: Sequence[int], tolerance: float) -> list[tuple[int, np.ndarray]]:
    """Gauss-Jordan elimination of the rows of N, taking pivots in the given order of columns: (pivot, row) pairs."""
    N = N.copy()
    pivots: list[int] = []
    for j in order:
        r = len(pivots)
        if r == len(N):
            break
        best = r + int(np.argmax(np.abs(N[r:, j])))
        if abs(N[best, j]) <= tolerance:
            continue
        N[[r, best]] = N[[best, r]]
        N[r] /= N[r, j]
        others = np.arange(len(N)) != r
        N[others] -= np.outer(N[others, j], N[r])
        pivots.append(j)
    return list(zip(pivots, N, strict=False))


def _search(features: Sequence[Feature], columns: Columns) -> tuple[list[tuple[Law, float]], int, int]:
    """Laws with their largest residual, and the sizes of the training and held-out sets. No laws if there are too few."""
    X, D = _matrices(features, columns)
    n, k = X.shape
    rows = np.random.default_rng(SPLIT_SEED).permutation(n)
    held_out = int(n * HOLDOUT_FRACTION)
    train = rows[held_out:]
    if len(train) < k + SPARE_ROWS:
        return [], len(train), held_out
    scale = np.abs(X[train]).max(axis=0)
    scale[scale == 0] = 1.0
    noise = max(1e-9, 3 * float(np.sqrt((D[train] / scale) ** 2).mean(axis=0).max()))
    _, s, Vt = np.linalg.svd(X[train] / scale, full_matrices=False)
    null = Vt[s <= noise * math.sqrt(len(train))]
    order = sorted(range(k), key=lambda j: _LEADING.index(features[j].name))
    laws = []
    for _pivot, row in _reduce(null, order, tolerance=max(1e-6, 10 * noise)):
        law = {
            f.name: Fraction(float(a)).limit_denominator(MAX_DENOMINATOR)
            for f, a in zip(features, row / scale * scale[_pivot], strict=True)
        }
        law = {name: a for name, a in law.items() if a}
        residual, violated = _violations(law, features, X, D)  # on every sample, held out or not
        if law and not violated.any():
            laws.append((law, float(np.abs(residual).max())))
    return laws, len(train), held_out


def _integral(law: Law) -> dict[str, int]:
    """The same law with coprime integer coefficients, the first one positive."""
    multiple = math.lcm(*(a.denominator for a in law.values()))
    integers = {name: int(a * multiple) for name, a in law.items()}
    divisor = math.gcd(*integers.values())
    if next(iter(integers.values())) < 0:
        divisor = -divisor
    return {name: a // divisor for name, a in integers.items()}


def _equation(integers: Mapping[str, int]) -> str:
    text = ""
    for name, a in integers.items():
        size = str(abs(a)) if name == "1" else name if abs(a) == 1 else f"{abs(a)} {name}"
        sign = ("-" if a < 0 else "") if not text else (" - " if a < 0 else " + ")
        text += sign + size
    return f"{text} = 0"


class _Atlas(NamedTuple):
    graphs: list[nx.Graph]
    columns: dict[str, np.ndarray]


@functools.cache
def _atlas() -> _Atlas:
    """Every graph with 1 to 7 vertices up to isomorphism, smallest first (Read and Wilson's atlas), with invariants."""
    graphs = nx.graph_atlas_g()[1:]
    connectivity = []
    for G in graphs:
        # Written out: networkx builds a sparse matrix per graph, which takes ten times as long at this size.
        laplacian = np.zeros((len(G), len(G)))  # the atlas numbers its vertices from 0
        for u, v in G.edges():
            laplacian[u, v] = laplacian[v, u] = -1.0
        np.fill_diagonal(laplacian, -laplacian.sum(axis=1))
        spectrum = np.linalg.eigvalsh(laplacian)
        connectivity.append(float(spectrum[1]) if len(spectrum) > 1 else 0.0)
    columns = {
        "vertices": np.array([G.number_of_nodes() for G in graphs], dtype=float),
        "edges": np.array([G.number_of_edges() for G in graphs], dtype=float),
        "density": np.array([nx.density(G) for G in graphs]),
        "algebraic_connectivity": np.array(connectivity),
        "betti_0": np.array([nx.number_connected_components(G) for G in graphs], dtype=float),
    }
    return _Atlas(graphs, columns)


def _counterexample(law: Law, features: Sequence[Feature]) -> tuple[int, dict[str, Any] | None]:
    """How many small graphs were tried, and the first that violates the law."""
    atlas = _atlas()
    X, _ = _matrices(features, atlas.columns)
    # The atlas is not rounded; 1e-6 is far above eigenvalue error and far below any real difference at this size.
    _, violated = _violations(law, features, X, np.full_like(X, 1e-6))
    if not violated.any():
        return len(atlas.graphs), None
    i = int(np.argmax(violated))
    G = atlas.graphs[i]
    return len(atlas.graphs), {
        "vertices": sorted(G.nodes()),
        "edges": [list(e) for e in G.edges()],
        "invariants": {name: round(float(column[i]), 4) for name, column in atlas.columns.items()},
    }


def _in_span(vector: Law, basis: list[Law]) -> bool:
    """Whether the vector is a rational combination of the basis. ``basis`` is left in echelon form."""
    rest = dict(vector)
    for row in basis:
        lead = next(iter(row))
        if factor := rest.get(lead, Fraction(0)):
            for name, a in row.items():
                rest[name] = rest.get(name, Fraction(0)) - factor * a / row[lead]
    rest = {name: a for name, a in rest.items() if a}
    if not rest:
        return True
    basis.append(rest)
    return False


#: Density is |E| / binom(|V|, 2). Tried first, so that the other laws are reduced by it and not the other way round.
_DENSITY_LAW: Law = {"E": Fraction(1), "ρ·binom(V,2)": Fraction(-1)}

_PRODUCTS = {
    "V": {"V": "V²", "E": "V·E", "1": "V"},
    "E": {"V": "V·E", "E": "E²", "1": "E"},
}


def _consequences(linear: Sequence[Law]) -> list[Law]:
    """An echelon basis of the quadratic laws that the linear ones imply: themselves, and their products with V and E."""
    basis: list[Law] = []
    for law in linear:
        if "λ₂" not in law:
            _in_span(law, basis)
        for product in _PRODUCTS.values():
            if set(law) <= set(product):
                _in_span({product[name]: a for name, a in law.items()}, basis)
    return basis


def _discover(batch_data: list[dict]) -> tuple[list[Conjecture], list[Conjecture], str]:
    """Linear laws, the polynomial laws they do not imply, and a note when there were too few samples."""
    if not batch_data:
        return [], [], "There are no samples."
    columns = _columns(batch_data)
    if not columns:
        return [], [], "The samples have none of the invariants that the oracle knows."
    found: dict[str, list[Conjecture]] = {"linear": [], "polynomial": []}
    notes = []
    known: list[Law] = []
    for kind, candidates in (("linear", LINEAR_FEATURES), ("polynomial", POLYNOMIAL_FEATURES)):
        features = [f for f in candidates if set(f.needs) <= set(columns)]
        laws, train, held_out = _search(features, columns)
        if train < len(features) + SPARE_ROWS:
            notes.append(
                f"Too few samples for {kind} laws: {len(features)} terms need {len(features) + SPARE_ROWS} training "
                f"samples, and there are {train}."
            )
            continue
        if kind == "polynomial" and set(_DENSITY_LAW) <= {f.name for f in features}:
            residuals, violated = _violations(_DENSITY_LAW, features, *_matrices(features, columns))
            if not violated.any():
                laws.insert(0, (_DENSITY_LAW, float(np.abs(residuals).max())))
        for law, residual in laws:
            if kind == "polynomial" and _in_span(law, known):
                continue
            integers = _integral(law)
            tested, counterexample = _counterexample(law, features)
            found[kind].append(
                Conjecture(
                    kind,  # type: ignore[arg-type]
                    _equation(integers),
                    {name: str(a) for name, a in integers.items()},
                    round(residual, 6),
                    train,
                    held_out,
                    tested,
                    counterexample,
                )
            )
        if kind == "linear":
            known = _consequences([law for law, _ in laws])
    return found["linear"], found["polynomial"], " ".join(notes)


@timed
def discover_linear_laws(batch_data: list[dict]) -> Result[list[Conjecture]]:
    """Linear relations among V, E, β₀ and λ₂ that hold on every sample."""
    provenance = _provenance(LINEAR_ALGORITHM, "O(s) for s samples")
    if note := _too_many_rows(batch_data):
        return skipped(provenance, note)
    linear, _, note = _discover(batch_data)
    return Result(linear, provenance, note=note)


@timed
def discover_polynomial_laws(batch_data: list[dict]) -> Result[list[Conjecture]]:
    """
    Quadratic relations among V, E, β₀ and the density that hold on every
    sample, without those that the linear laws already imply.
    """
    provenance = _provenance(POLYNOMIAL_ALGORITHM, "O(s) for s samples")
    if note := _too_many_rows(batch_data):
        return skipped(provenance, note)
    _, polynomial, note = _discover(batch_data)
    return Result(polynomial, provenance, note=note)


@timed
def detect_anomalies(batch_data: list[dict], top_k: int = 4) -> Result[list[dict[str, Any]]]:
    """
    The ``top_k`` most anomalous samples according to an isolation forest, each
    with its score and a rule-based reason.
    """
    provenance = _provenance(ANOMALY_ALGORITHM, "O(t s log s) for t = 100 trees and s samples")
    if note := _too_many_rows(batch_data):
        return skipped(provenance, note)
    return Result(_anomalies(batch_data, top_k), provenance)


def _anomalies(batch_data: list[dict], top_k: int) -> list[dict[str, Any]]:
    if not batch_data or len(batch_data) < 6:
        return []

    features = []
    for d in batch_data:
        v = float(d.get("vertices", 0))
        e = float(d.get("edges", 0))
        rho = float(d.get("density", 0.0))
        b0 = float(d.get("betti_0", 1))
        alg_conn = float(d.get("algebraic_connectivity", 0.0))
        features.append([v, e, rho, b0, alg_conn])

    X = np.array(features, dtype=float)
    iso = IsolationForest(contamination=0.08, random_state=42)
    iso.fit(X)
    scores = iso.decision_function(X)  # lower = more abnormal

    # Rank indices by anomaly severity
    anomaly_indices = np.argsort(scores)[:top_k]
    anomalies = []

    for idx in anomaly_indices:
        item = batch_data[idx]
        v = item.get("vertices", 0)
        e = item.get("edges", 0)
        rho = item.get("density", 0.0)
        b0 = item.get("betti_0", 1)
        ac = item.get("algebraic_connectivity", 0.0)

        # Diagnose anomaly cause
        reasons = []
        if b0 > 2:
            reasons.append(f"Highly disconnected ({b0} components)")
        elif b0 == 1 and ac == 0.0:
            reasons.append("Articulation bottleneck (connected but λ₂=0)")
        if rho > 0.85:
            reasons.append(f"Extreme dense clique cluster (ρ={rho:.2f})")
        elif rho < 0.08 and v > 15:
            reasons.append(f"Sparse degenerate tree structure (ρ={rho:.2f})")
        if not reasons:
            reasons.append("Multi-invariant metric divergence from batch manifold")

        anomalies.append({
            "id": int(item.get("id", idx)),
            "vertices": v,
            "edges": e,
            "density": rho,
            "betti_0": b0,
            "algebraic_connectivity": ac,
            "anomaly_score": round(float(scores[idx]), 4),
            "reason": "; ".join(reasons),
        })

    return anomalies


@timed
def discover_all_laws(batch_data: list[dict]) -> Result[dict[str, Any]]:
    """
    Everything the oracle does: linear laws, the polynomial laws they do not
    imply, and anomalous samples. Returns a SKIPPED result for batches above
    MAX_ROWS samples.
    """
    provenance = Provenance(
        f"{LINEAR_ALGORITHM}. {POLYNOMIAL_ALGORITHM}. {ANOMALY_ALGORITHM}",
        Exactness.HEURISTIC,
        "O(t s log s) for s samples",
        libraries=libraries("numpy", "networkx", "scikit-learn"),
        parts={
            "linear_laws": _provenance(LINEAR_ALGORITHM, "O(s) for s samples"),
            "polynomial_laws": _provenance(POLYNOMIAL_ALGORITHM, "O(s) for s samples"),
            "anomalies": _provenance(ANOMALY_ALGORITHM, "O(t s log s) for t = 100 trees and s samples"),
        },
    )
    if note := _too_many_rows(batch_data):
        return skipped(provenance, note)
    linear, polynomial, note = _discover(batch_data)
    value = {"linear_laws": linear, "polynomial_laws": polynomial, "anomalies": _anomalies(batch_data, top_k=4)}
    return Result(value, provenance, note=note)
