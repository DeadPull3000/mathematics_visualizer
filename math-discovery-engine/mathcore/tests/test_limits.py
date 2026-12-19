"""
Cost models and budgets: mathcore.limits.

mathcore.limits is the one place that says how long each algorithm takes and
how large an input it accepts; the API and the calibration both rely on it.
These tests check that it tells the truth:

* every hard limit equals the constant its module enforces, and every
  calibrated benchmark has exactly one model;
* importing mathcore.limits loads no algorithm, so it stays cheap to import;
* the power-law fit and the models built on it behave as the mathematics says
  (exact recovery of t = c n^k, monotonicity, max_size inverting seconds);
* each model reproduces the timings it was fitted to, and none predicts more
  than the 5-second design budget at its hard limit;
* every budget is enforced exactly at its hard limit. One step above it the
  result is SKIPPED with a note naming the limit (the graph parsers and the
  tropical analysis refuse the input with ValueError instead). Where an input
  exactly at the limit is cheap to compute, it is accepted, which rules out
  off-by-one budgets.

The Ihara budget (201 vertices) is already checked in test_frontiers.py.
Homology is not checked at exactly 5,000 simplices: complexes that large
always trip its second budget, on boundary-matrix entries, first.
"""

import dataclasses
import importlib
import json
import math
import re
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from types import ModuleType

import networkx as nx
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from mathcore.calibrate import BENCHMARKS
from mathcore.frontiers.ihara import MAX_IHARA_NODES, compute_ihara_zeta
from mathcore.frontiers.ricci import MAX_RICCI_EDGES, compute_ollivier_ricci
from mathcore.frontiers.tropical import MAX_TROPICAL_MONOMIALS, analyze_tropical_curve
from mathcore.graph import parsing
from mathcore.graph.homology import MAX_HOMOLOGY_SIMPLICES, compute_simplicial_homology
from mathcore.graph.isomorphism import MAX_EXACT_ISOMORPHISM_NODES, exact_isomorphism
from mathcore.knot.torus import MAX_PQ, generate_torus_knot
from mathcore.limits import COST_MODELS, cost_model, estimate_seconds, fit_power_law, max_input_for
from mathcore.manifold import surfaces
from mathcore.oracle import laws
from mathcore.provenance import Result, Status
from mathcore.tda.persistence import MAX_POINTS, compute_persistent_homology, process_tda
from mathcore.variety import implicit

MODEL_KEYS = sorted(COST_MODELS)

# Design rule: at its hard limit, every algorithm finishes within a few seconds on the reference machine.
DESIGN_BUDGET_SECONDS = 5.0

# Model key -> (the module that enforces its hard limit, that limit in the model's unit of size).
ENFORCED_LIMITS: dict[str, tuple[str, Callable[[ModuleType], int]]] = {
    # Parsers refuse larger graphs, and the spectral invariants diagonalise dense |V| x |V| matrices.
    "graph.spectral": ("mathcore.graph.parsing", lambda m: m.MAX_NODES),
    "graph.homology": ("mathcore.graph.homology", lambda m: m.MAX_HOMOLOGY_SIMPLICES),
    "graph.families": ("mathcore.graph.families", lambda m: m.MAX_METRIC_NODES),
    "graph.isomorphism": ("mathcore.graph.isomorphism", lambda m: m.MAX_EXACT_ISOMORPHISM_NODES),
    "graph.polynomials": ("mathcore.graph.polynomials", lambda m: m.MAX_VERTICES),
    "frontiers.ihara": ("mathcore.frontiers.ihara", lambda m: m.MAX_IHARA_NODES),
    "frontiers.ricci": ("mathcore.frontiers.ricci", lambda m: m.MAX_RICCI_EDGES),
    "frontiers.tropical": ("mathcore.frontiers.tropical", lambda m: m.MAX_TROPICAL_MONOMIALS),
    # generate_torus_knot samples max(200, 24 max(p, q)) points by default, so MAX_POINTS = 24 * MAX_PQ.
    "knot.torus": ("mathcore.knot.torus", lambda m: m.MAX_POINTS),
    # A res x res grid of vertices.
    "manifold.surface": ("mathcore.manifold.surfaces", lambda m: m.MAX_RESOLUTION**2),
    # A res x res x res grid of voxels.
    "variety.isosurface": ("mathcore.variety.implicit", lambda m: m.MAX_RESOLUTION**3),
    "tda.persistence": ("mathcore.tda.persistence", lambda m: m.MAX_POINTS),
    "gnn.playground": ("mathcore.gnn.playground", lambda m: m.MAX_NODES),
    "oracle.laws": ("mathcore.oracle.laws", lambda m: m.MAX_ROWS),
}

# Models whose note says the time depends on the instance, not only on its size: their timings scatter
# around the fitted power law far more than the others do.
INSTANCE_DEPENDENT = {"graph.isomorphism"}

ORACLE_FUNCTIONS = ("discover_linear_laws", "discover_polynomial_laws", "detect_anomalies", "discover_all_laws")

# Budgets from 1e-12 s to 1e4 s, log-uniformly: below one item of every model and above every hard limit.
BUDGETS = st.floats(min_value=-12.0, max_value=4.0).map(lambda exponent: 10.0**exponent)


def _load(module_name: str) -> ModuleType:
    """Import a mathcore module. The GNN playground needs the optional 'gnn' extra (PyTorch)."""
    if module_name.startswith("mathcore.gnn."):
        pytest.importorskip("torch", reason="mathcore.gnn needs the optional 'gnn' extra (PyTorch)")
    return importlib.import_module(module_name)


def _mentions(text: str, limit: int) -> bool:
    """Whether the text states the limit, written plainly (1000) or with thousands separators (1,000)."""
    spellings = {str(limit), f"{limit:,}"}
    return any(re.search(rf"(?<![\d,.]){re.escape(spelling)}(?![\d,])", text) for spelling in spellings)


# --------------------------------------------------------------------------------------------
# The models cover every benchmark, and each hard limit is the one its module enforces
# --------------------------------------------------------------------------------------------


def test_every_benchmark_has_one_model_and_every_model_an_enforced_limit():
    benchmark_keys = [benchmark.key for benchmark in BENCHMARKS]
    assert len(benchmark_keys) == len(set(benchmark_keys)), "a benchmark is defined twice"
    assert set(COST_MODELS) == set(benchmark_keys) == set(ENFORCED_LIMITS)
    assert all(model.key == key for key, model in COST_MODELS.items())


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_hard_limit_is_the_constant_its_module_enforces(key):
    module_name, enforced = ENFORCED_LIMITS[key]
    assert COST_MODELS[key].hard_limit == enforced(_load(module_name))


@pytest.mark.parametrize("benchmark", BENCHMARKS, ids=lambda benchmark: benchmark.key)
def test_model_was_measured_at_its_benchmark_sizes_within_the_hard_limit(benchmark):
    model = COST_MODELS[benchmark.key]
    assert tuple(n for n, _seconds in model.measured) == benchmark.sizes
    assert model.calibrated == (min(benchmark.sizes), max(benchmark.sizes))
    # Calibration times inputs that mathcore accepts.
    assert model.calibrated[1] <= model.hard_limit


def test_importing_limits_loads_no_algorithm():
    # A fresh interpreter: this test session has imported everything already.
    heavy = ("networkx", "numpy", "scipy", "sympy", "sklearn", "skimage", "ripser", "torch")
    code = (
        "import json, sys\n"
        "import mathcore.limits\n"
        f"heavy = {heavy!r}\n"
        "print(json.dumps({\n"
        "    'libraries': sorted(m for m in sys.modules if m.partition('.')[0] in heavy),\n"
        "    'mathcore': sorted(m for m in sys.modules if m.startswith('mathcore.') and m != 'mathcore.limits'),\n"
        "}))\n"
    )
    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=False)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {"libraries": [], "mathcore": []}


# --------------------------------------------------------------------------------------------
# fit_power_law
# --------------------------------------------------------------------------------------------


def test_fit_power_law_recovers_a_cubic():
    sizes = [10, 100, 1000]
    c, k = fit_power_law(sizes, [2e-6 * n**3 for n in sizes])
    assert math.isclose(c, 2e-6, rel_tol=1e-12)
    assert math.isclose(k, 3.0, rel_tol=1e-12)


@given(
    log10_c=st.floats(min_value=-9.0, max_value=3.0),
    k=st.floats(min_value=0.05, max_value=4.0),
    # Sizes at least a factor 2 apart, so the slope in log-log space is well conditioned.
    sizes=st.lists(st.integers(1, 10**6), min_size=2, max_size=8, unique=True).filter(
        lambda sizes: max(sizes) >= 2 * min(sizes)
    ),
)
def test_fit_power_law_recovers_any_exact_power_law(log10_c, k, sizes):
    c = 10.0**log10_c
    c_fit, k_fit = fit_power_law(sizes, [c * n**k for n in sizes])
    # Data on an exact power law lie on a line in log-log space: least squares recovers it exactly.
    assert math.isclose(k_fit, k, rel_tol=1e-9, abs_tol=1e-9)
    assert math.isclose(c_fit, c, rel_tol=1e-9)


@pytest.mark.parametrize(
    "sizes, seconds",
    [
        pytest.param([], [], id="no-points"),
        pytest.param([100], [0.1], id="one-point"),
        pytest.param([100, 200, 300], [0.1, 0.2], id="fewer-times-than-sizes"),
        pytest.param([100, 200], [0.1, 0.2, 0.3], id="fewer-sizes-than-times"),
        pytest.param([50, 50, 50], [0.1, 0.2, 0.3], id="one-distinct-size"),
        pytest.param([0, 100, 200], [0.1, 0.2, 0.3], id="zero-size"),
        pytest.param([-100, 100, 200], [0.1, 0.2, 0.3], id="negative-size"),
        pytest.param([100, 200, 300], [0.1, 0.0, 0.3], id="zero-time"),
        pytest.param([100, 200, 300], [0.1, -0.2, 0.3], id="negative-time"),
    ],
)
def test_fit_power_law_rejects_data_that_determines_no_power_law(sizes, seconds):
    with pytest.raises(ValueError):
        fit_power_law(sizes, seconds)


# --------------------------------------------------------------------------------------------
# The fitted models
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_model_reproduces_its_own_measurements(key):
    model = COST_MODELS[key]
    assert ("depends on the instance" in model.note) is (key in INSTANCE_DEPENDENT)
    factor = 6.0 if key in INSTANCE_DEPENDENT else 2.0
    for n, measured in model.measured:
        predicted = model.seconds(n)
        assert measured / factor <= predicted <= measured * factor, (
            f"n = {n}: predicted {predicted:.4f} s, measured {measured:.4f} s"
        )


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_model_exponent_is_plausible(key):
    # Every algorithm here is at least linear in nothing and at most quartic in its size.
    assert 0 < COST_MODELS[key].exponent < 4


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_model_predicts_at_most_five_seconds_at_its_hard_limit(key):
    model = COST_MODELS[key]
    assert model.seconds(model.hard_limit) <= DESIGN_BUDGET_SECONDS


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_seconds_is_zero_for_an_empty_input_and_rejects_negative_sizes(key):
    model = COST_MODELS[key]
    assert model.seconds(0) == 0.0
    for negative in (-1, -0.5, -1e-12):
        with pytest.raises(ValueError):
            model.seconds(negative)


@pytest.mark.parametrize("key", MODEL_KEYS)
@given(n=st.integers(0, 10**7), step=st.integers(1, 10**7))
def test_seconds_increases_with_the_size(key, n, step):
    model = COST_MODELS[key]
    assert model.seconds(n) < model.seconds(n + step)


@pytest.mark.parametrize("key", MODEL_KEYS)
@pytest.mark.parametrize("budget", [0.0, -1e-12, -1.0], ids=["zero", "tiny-negative", "negative"])
def test_max_size_rejects_non_positive_budgets(key, budget):
    with pytest.raises(ValueError):
        COST_MODELS[key].max_size(budget)


@pytest.mark.parametrize("key", MODEL_KEYS)
@given(budget=BUDGETS)
def test_max_size_is_the_largest_size_that_fits_the_budget(key, budget):
    model = COST_MODELS[key]
    size = model.max_size(budget)
    assert isinstance(size, int)
    assert 0 <= size <= model.hard_limit
    # max_size solves c n^k = budget through logarithms, so allow a relative rounding error.
    slack = 1 + 1e-9
    if size < model.hard_limit:
        assert model.seconds(size) <= budget * slack
        assert budget < model.seconds(size + 1) * slack
    else:
        assert model.seconds(model.hard_limit) <= budget * slack


@pytest.mark.parametrize("key", MODEL_KEYS)
@given(first=BUDGETS, second=BUDGETS)
def test_max_size_never_decreases_as_the_budget_grows(key, first, second):
    model = COST_MODELS[key]
    low, high = sorted((first, second))
    assert model.max_size(low) <= model.max_size(high)


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_max_size_inverts_seconds_at_the_measured_sizes(key):
    model = COST_MODELS[key]
    for n, _seconds in model.measured:
        # A hair more than the time for n items buys exactly n; a hair less buys n - 1.
        assert model.max_size(model.seconds(n) * (1 + 1e-9)) == n
        assert model.max_size(model.seconds(n) * (1 - 1e-9)) == n - 1


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_max_size_is_capped_at_the_hard_limit(key):
    model = COST_MODELS[key]
    for generous in (1e9, 1e300, math.inf):
        assert model.max_size(generous) == model.hard_limit


# --------------------------------------------------------------------------------------------
# The lookup functions
# --------------------------------------------------------------------------------------------


def test_cost_model_names_the_known_models_for_an_unknown_key():
    with pytest.raises(KeyError) as excinfo:
        cost_model("graph.nonexistent")
    message = excinfo.value.args[0]
    assert "graph.nonexistent" in message
    assert all(key in message for key in COST_MODELS)


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_cost_model_returns_the_registered_model(key):
    assert cost_model(key) is COST_MODELS[key]


@pytest.mark.parametrize("key", MODEL_KEYS)
def test_estimate_seconds_and_max_input_for_delegate_to_the_model(key):
    model = COST_MODELS[key]
    for n in (0, 1, 7.5, model.hard_limit // 2, model.hard_limit, 10 * model.hard_limit):
        assert estimate_seconds(key, n) == model.seconds(n)
    for budget in (1e-9, 1e-3, 0.1, 1.0, 5.0, 1e6):
        assert max_input_for(key, budget) == model.max_size(budget)
    with pytest.raises(ValueError):
        estimate_seconds(key, -1)
    with pytest.raises(ValueError):
        max_input_for(key, 0.0)


def test_estimate_seconds_and_max_input_for_reject_unknown_models():
    with pytest.raises(KeyError, match="graph.spectral"):
        estimate_seconds("graph.nonexistent", 10)
    with pytest.raises(KeyError, match="graph.spectral"):
        max_input_for("graph.nonexistent", 1.0)


def test_cost_models_are_read_only():
    spectral = COST_MODELS["graph.spectral"]
    with pytest.raises(TypeError):
        COST_MODELS["graph.spectral"] = spectral  # type: ignore[index]
    with pytest.raises(TypeError):
        COST_MODELS["graph.copy"] = spectral  # type: ignore[index]
    with pytest.raises(TypeError):
        del COST_MODELS["graph.spectral"]  # type: ignore[attr-defined]
    # The models themselves are frozen too, so a hard limit cannot be raised at run time.
    with pytest.raises(dataclasses.FrozenInstanceError):
        spectral.hard_limit = 10**9  # type: ignore[misc]
    assert COST_MODELS["graph.spectral"] is spectral and spectral.hard_limit == parsing.MAX_NODES


# --------------------------------------------------------------------------------------------
# Budgets are enforced exactly at the hard limits
# --------------------------------------------------------------------------------------------


def _path_rows(count: int) -> list[dict[str, float]]:
    """``count`` oracle samples, with every key the oracle reads: the paths P_n for n = 5..30, in turn."""
    rows = []
    for i in range(count):
        n = 5 + i % 26
        # P_n has n - 1 edges, density 2/n, one component and algebraic connectivity 2 - 2 cos(pi/n).
        rows.append({
            "id": i,
            "vertices": n,
            "edges": n - 1,
            "density": 2 / n,
            "betti_0": 1,
            "algebraic_connectivity": 2 - 2 * math.cos(math.pi / n),
        })
    return rows


def _homology_above() -> tuple[Result, int]:
    # K_n has C(n, 3) triangles and C(n, 4) tetrahedra, C(n + 1, 4) in all (Pascal's rule), and the clique
    # complex of a disjoint union is the disjoint union of the complexes: 4845 + 126 + 15 + 15 = 5001.
    orders = (19, 8, 5, 5)
    assert sum(math.comb(n + 1, 4) for n in orders) == MAX_HOMOLOGY_SIMPLICES + 1
    graph = nx.disjoint_union_all([nx.complete_graph(n) for n in orders])
    return compute_simplicial_homology(graph), MAX_HOMOLOGY_SIMPLICES


def _isomorphism_above() -> tuple[Result, int]:
    # Equal sizes and a 1-WL tie: only the size budget stands between this pair and VF2++.
    n = MAX_EXACT_ISOMORPHISM_NODES + 1
    return exact_isomorphism(nx.path_graph(n), nx.path_graph(n), True), MAX_EXACT_ISOMORPHISM_NODES


def _polynomials_above() -> tuple[Result, int]:
    from mathcore.graph import polynomials

    return polynomials.graph_polynomials(nx.path_graph(polynomials.MAX_VERTICES + 1)), polynomials.MAX_VERTICES


def _ricci_above() -> tuple[Result, int]:
    # The path on m + 1 vertices has m edges.
    return compute_ollivier_ricci(nx.path_graph(MAX_RICCI_EDGES + 2)), MAX_RICCI_EDGES


def _surface_above(shape: str) -> tuple[Result, int]:
    expressions = {"expr_x": "u", "expr_y": "v", "expr_z": "u*v"} if shape == "custom" else {}
    result = surfaces.generate_manifold(shape, res=surfaces.MAX_RESOLUTION + 1, **expressions)
    return result, surfaces.MAX_RESOLUTION


def _variety_above() -> tuple[Result, int]:
    result = implicit.generate_algebraic_variety("x^2 + y^2 + z^2 - 4", res=implicit.MAX_RESOLUTION + 1)
    return result, implicit.MAX_RESOLUTION


def _sampled_cloud_above() -> tuple[Result, int]:
    return process_tda("noisy_circle", MAX_POINTS + 1, 0.1, seed=0), MAX_POINTS


def _given_cloud_above() -> tuple[Result, int]:
    points = np.random.default_rng(0).normal(size=(MAX_POINTS + 1, 3))
    return compute_persistent_homology(points), MAX_POINTS


def _gnn_above() -> tuple[Result, int]:
    playground = _load("mathcore.gnn.playground")
    graph = nx.path_graph(playground.MAX_NODES + 1)
    return playground.compute_gnn_comparison(graph, "GCN"), playground.MAX_NODES


def _oracle_above(name: str) -> tuple[Result, int]:
    return getattr(laws, name)(_path_rows(laws.MAX_ROWS + 1)), laws.MAX_ROWS


def _torus_knot_above() -> tuple[Result, int]:
    limit = COST_MODELS["knot.torus"].hard_limit
    return generate_torus_knot(3, 2, num_points=limit + 1), limit


ABOVE_THE_LIMIT = [
    pytest.param(_homology_above, id=f"homology-{MAX_HOMOLOGY_SIMPLICES + 1}-simplices"),
    pytest.param(_isomorphism_above, id=f"isomorphism-{MAX_EXACT_ISOMORPHISM_NODES + 1}-vertices"),
    pytest.param(_polynomials_above, id="polynomials-61-vertices"),
    pytest.param(_ricci_above, id=f"ricci-{MAX_RICCI_EDGES + 1}-edges"),
    *(
        pytest.param(partial(_surface_above, shape), id=f"surface-{shape}-resolution-{surfaces.MAX_RESOLUTION + 1}")
        for shape in ("sphere", "torus", "custom")
    ),
    pytest.param(_variety_above, id=f"variety-resolution-{implicit.MAX_RESOLUTION + 1}"),
    pytest.param(_sampled_cloud_above, id=f"process_tda-{MAX_POINTS + 1}-points"),
    pytest.param(_given_cloud_above, id=f"compute_persistent_homology-{MAX_POINTS + 1}-points"),
    pytest.param(_gnn_above, id=f"gnn-{COST_MODELS['gnn.playground'].hard_limit + 1}-vertices"),
    *(pytest.param(partial(_oracle_above, name), id=f"{name}-{laws.MAX_ROWS + 1}-rows") for name in ORACLE_FUNCTIONS),
    pytest.param(_torus_knot_above, id=f"torus-knot-{COST_MODELS['knot.torus'].hard_limit + 1}-points"),
]


@pytest.mark.parametrize("case", ABOVE_THE_LIMIT)
def test_input_just_above_the_hard_limit_is_skipped(case):
    result, limit = case()
    assert result.status is Status.SKIPPED
    assert result.value is None
    assert _mentions(result.note, limit), result.note


def _isomorphism_at() -> Result:
    n = MAX_EXACT_ISOMORPHISM_NODES
    return exact_isomorphism(nx.path_graph(n), nx.path_graph(n), True)


def _polynomials_at() -> Result:
    from mathcore.graph import polynomials

    # A path: its only blocks are bridges, so the chromatic part is closed-form and the case stays fast.
    return polynomials.graph_polynomials(nx.path_graph(polynomials.MAX_VERTICES))


def _ihara_at() -> Result:
    # Edgeless, so the zeta function is trivially 1: this checks only that the size is accepted.
    return compute_ihara_zeta(nx.empty_graph(MAX_IHARA_NODES))


def _variety_at() -> Result:
    # A plane keeps the symbolic part trivial; the grid still has the full MAX_RESOLUTION^3 points.
    return implicit.generate_algebraic_variety("z", res=implicit.MAX_RESOLUTION)


def _gnn_at() -> Result:
    playground = _load("mathcore.gnn.playground")
    return playground.compute_gnn_comparison(nx.path_graph(playground.MAX_NODES), "GCN")


def _oracle_at(name: str) -> Result:
    return getattr(laws, name)(_path_rows(laws.MAX_ROWS))


AT_THE_LIMIT = [
    pytest.param(_isomorphism_at, id=f"isomorphism-{MAX_EXACT_ISOMORPHISM_NODES}-vertices"),
    pytest.param(_ihara_at, id=f"ihara-{MAX_IHARA_NODES}-vertices"),
    pytest.param(_polynomials_at, id="polynomials-60-vertices"),
    pytest.param(_variety_at, id=f"variety-resolution-{implicit.MAX_RESOLUTION}"),
    pytest.param(_gnn_at, id=f"gnn-{COST_MODELS['gnn.playground'].hard_limit}-vertices"),
    *(pytest.param(partial(_oracle_at, name), id=f"{name}-{laws.MAX_ROWS}-rows") for name in ORACLE_FUNCTIONS),
]


@pytest.mark.parametrize("case", AT_THE_LIMIT)
def test_input_exactly_at_the_hard_limit_is_computed(case):
    result = case()
    assert result.status is not Status.SKIPPED, result.note
    assert result.value is not None


def _cycle_edge_list(n: int) -> str:
    return "\n".join(f"{i} {(i + 1) % n}" for i in range(n))


def _cycle_json(n: int) -> str:
    return json.dumps(nx.node_link_data(nx.cycle_graph(n), edges="links"))


# Each parser, given n, parses the cycle C_n written in its own format.
PARSERS = [
    pytest.param(lambda n: parsing.parse_formula(f"C_{n}"), id="formula"),
    pytest.param(lambda n: parsing.parse_edge_list(_cycle_edge_list(n)), id="edge-list"),
    pytest.param(lambda n: parsing.parse_json(_cycle_json(n)), id="node-link-json"),
]


@pytest.mark.parametrize("parse", PARSERS)
def test_parsers_refuse_a_graph_one_vertex_over_max_nodes(parse):
    with pytest.raises(ValueError) as excinfo:
        parse(parsing.MAX_NODES + 1)
    assert _mentions(str(excinfo.value), parsing.MAX_NODES), str(excinfo.value)


@pytest.mark.parametrize("parse", PARSERS)
def test_parsers_accept_a_graph_with_exactly_max_nodes(parse):
    assert parse(parsing.MAX_NODES).number_of_nodes() == parsing.MAX_NODES


def _product_polynomial(x_terms: int, y_terms: int) -> str:
    """(1 + x + ... + x^(a-1)) (1 + y + ... + y^(b-1)): a b distinct monomials x^i y^j, each with coefficient 1."""
    xs = " + ".join(f"x**{i}" for i in range(x_terms))
    ys = " + ".join(f"y**{j}" for j in range(y_terms))
    return f"({xs}) * ({ys})"


def test_tropical_refuses_a_polynomial_one_monomial_over_the_limit():
    # 7 * 6 = 42 monomials x^i y^j, less the cancelled x^6 y^5: 41. Written as a product to stay short.
    assert 7 * 6 - 1 == MAX_TROPICAL_MONOMIALS + 1
    with pytest.raises(ValueError) as excinfo:
        analyze_tropical_curve(_product_polynomial(7, 6) + " - x**6*y**5")
    assert _mentions(str(excinfo.value), MAX_TROPICAL_MONOMIALS), str(excinfo.value)


def test_tropical_accepts_a_polynomial_with_exactly_the_monomial_limit():
    assert 8 * 5 == MAX_TROPICAL_MONOMIALS
    result = analyze_tropical_curve(_product_polynomial(8, 5))
    # The Newton polygon is the rectangle [0, 7] x [0, 4]: (7 - 1)(4 - 1) = 18 interior lattice points.
    assert result.unwrap()["tropical_genus"] == 18


def test_largest_torus_knot_is_sampled_at_the_hard_limit():
    # Consecutive integers are coprime, so T(MAX_PQ, MAX_PQ - 1) is the largest knot generate_torus_knot
    # accepts, and its default sampling of 24 max(p, q) points is the model's hard limit.
    knot = generate_torus_knot(MAX_PQ, MAX_PQ - 1).unwrap()
    assert len(knot["nodes"]) == COST_MODELS["knot.torus"].hard_limit


@pytest.mark.parametrize("p, q", [(MAX_PQ + 1, 2), (2, MAX_PQ + 1)], ids=["p-over", "q-over"])
def test_torus_knots_beyond_max_pq_are_refused(p, q):
    with pytest.raises(ValueError) as excinfo:
        generate_torus_knot(p, q)
    assert _mentions(str(excinfo.value), MAX_PQ), str(excinfo.value)
