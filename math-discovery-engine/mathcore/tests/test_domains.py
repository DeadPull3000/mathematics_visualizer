"""
Unit tests for behaviour the other suites leave out: validation and error
messages, optional branches, and the calibration harness. Known answers live in
test_corpus.py, invariant relationships in test_properties.py, and budgets in
test_limits.py.
"""

import json
import math
import time

import networkx as nx
import numpy as np
import pytest

from mathcore import calibrate
from mathcore.circuit.boolean import parse_boolean_circuit
from mathcore.expressions import ExpressionError, evaluate, parse_expression, polynomial_degree, to_sympy
from mathcore.graph.parsing import MAX_NODES, parse_edge_list, parse_formula, parse_json
from mathcore.graph.sampling import generate_batch_data, generate_single_sample, stream_seed
from mathcore.graph.summary import graph_summary
from mathcore.knot.torus import generate_torus_knot
from mathcore.manifold.surfaces import generate_manifold
from mathcore.oracle.laws import detect_anomalies, discover_linear_laws
from mathcore.provenance import Status
from mathcore.tda.persistence import generate_point_cloud, process_tda
from mathcore.timeouts import ComputationTimeout, run_with_timeout
from mathcore.variety.implicit import generate_algebraic_variety

# --- Surfaces -------------------------------------------------------------------------------------

CUSTOM = {"expr_x": "u", "expr_y": "v", "expr_z": "0", "u_min": 0.0, "u_max": 1.0, "v_min": 0.0, "v_max": 1.0}


@pytest.mark.parametrize(("shape", "kwargs"), [("sphere", {}), ("torus", {}), ("custom", CUSTOM)])
def test_every_shape_has_harmonics_and_curvatures_for_each_vertex(shape, kwargs):
    surface = generate_manifold(shape, res=6, **kwargs).unwrap()
    ids = {node["id"] for node in surface["nodes"]}
    assert surface["invariants"]["vertices"] == len(ids)
    assert set(surface["harmonics"]) == ids
    assert set(surface["gaussian_curvature"]) == ids == set(surface["mean_curvature"])
    assert all(len(face) == 3 and set(face) <= ids for face in surface["faces"])


def test_a_flat_patch_has_zero_curvature_inside():
    surface = generate_manifold("custom", res=5, **CUSTOM).unwrap()
    interior = [i * 5 + j for i in range(1, 4) for j in range(1, 4)]
    assert all(abs(surface["gaussian_curvature"][v]) < 1e-6 for v in interior)
    assert all(abs(surface["mean_curvature"][v]) < 1e-6 for v in interior)


@pytest.mark.parametrize("deformation", ["stretch", "ripple"])
@pytest.mark.parametrize("shape", ["sphere", "torus"])
def test_deformations_move_vertices_but_keep_the_topology(shape, deformation):
    plain = generate_manifold(shape, res=8).unwrap()
    deformed = generate_manifold(shape, res=8, deformation=deformation).unwrap()
    assert deformed["invariants"] == plain["invariants"]
    assert [n["fz"] for n in deformed["nodes"]] != [n["fz"] for n in plain["nodes"]]


def test_custom_surfaces_can_use_the_morphing_parameter():
    kwargs = {**CUSTOM, "expr_z": "t * u"}
    still = generate_manifold("custom", res=4, parameter_t=0.0, **kwargs).unwrap()
    moved = generate_manifold("custom", res=4, parameter_t=1.0, **kwargs).unwrap()
    assert {n["fz"] for n in still["nodes"]} == {0.0}
    assert max(n["fz"] for n in moved["nodes"]) > 0


def test_deleting_vertices_removes_them_and_their_triangles():
    # Vertex i * 6 + j sits at grid position (i, j). (0, 0) and (3, 3) have disjoint closed stars, so removing
    # their open stars cuts two separate discs out of the torus: chi = 0 - 2.
    surface = generate_manifold("torus", res=6, deleted_nodes=[0, 21]).unwrap()
    assert {0, 21}.isdisjoint(node["id"] for node in surface["nodes"])
    assert all({0, 21}.isdisjoint(face) for face in surface["faces"])
    assert surface["invariants"]["euler_characteristic"] == -2
    # (0, 0) and (1, 1) are not adjacent, but their stars share the link edge (0, 1)-(1, 0): together they form
    # one disc, so the torus loses one disc and that edge disappears with its two triangles: chi = 0 - 1.
    touching = generate_manifold("torus", res=6, deleted_nodes=[0, 7]).unwrap()
    assert touching["invariants"]["euler_characteristic"] == -1


@pytest.mark.parametrize(
    ("shape", "kwargs", "message"),
    [
        ("klein", {}, "Unknown shape"),
        ("sphere", {"res": 2}, "at least 3"),
        ("custom", {**CUSTOM, "res": 1}, "at least 2"),
        ("custom", {"expr_x": "u", "expr_y": "v"}, "must be provided"),
        ("custom", {**CUSTOM, "expr_z": "w"}, r"Z\(u, v\)"),
        ("custom", {**CUSTOM, "expr_z": "1/u"}, "undefined or infinite"),
    ],
)
def test_invalid_surfaces_are_refused(shape, kwargs, message):
    with pytest.raises(ValueError, match=message):
        generate_manifold(shape, **kwargs)


# --- Algebraic varieties --------------------------------------------------------------------------


def test_a_smooth_sphere_has_a_complete_symbolic_analysis_and_no_singular_points():
    result = generate_algebraic_variety("x^2 + y^2 + z^2 - 4", res=12)
    assert result.status is Status.OK
    value = result.value
    assert value["symbolic_status"] == "complete"
    assert value["exact_singularities"] == []
    assert len(value["nodes"]) > 0 and len(value["faces"]) > 0


def test_the_cone_has_exactly_one_singular_point_at_the_origin():
    # grad(x^2 + y^2 - z^2) = (2x, 2y, -2z) vanishes only at the origin, which lies on the cone.
    value = generate_algebraic_variety("x^2 + y^2 - z^2", res=12).unwrap()
    assert value["symbolic_status"] == "complete"
    assert len(value["exact_singularities"]) == 1
    point = value["exact_singularities"][0]
    assert all(float(point[axis]) == 0 for axis in ("x", "y", "z"))


@pytest.mark.parametrize(
    ("formula", "status", "words"),
    [
        ("sin(x) + y + z", "partial", "not a polynomial"),
        ("x^9 + y + z", "partial", "limited to degree"),
    ],
)
def test_symbolic_steps_that_are_not_attempted_make_the_result_partial(formula, status, words):
    result = generate_algebraic_variety(formula, res=10)
    assert result.status is Status.PARTIAL
    assert result.value["symbolic_status"] == status
    assert words in result.note
    assert words in result.value["exact_singularities"][0]["error"]


def test_a_symbolic_step_over_its_time_budget_is_reported_not_waited_for(monkeypatch):
    from mathcore.variety import implicit

    # Both symbolic steps are made slow on purpose: a real one can finish inside any tiny budget once
    # sympy's cache is warm, which made this test depend on what ran before it.
    def slow(*_args):
        time.sleep(1.0)
        raise AssertionError("the budget should have expired first")

    monkeypatch.setattr(implicit, "_jacobian_and_hessian", slow)
    monkeypatch.setattr(implicit, "_grobner_and_singularities", slow)
    start = time.perf_counter()
    result = generate_algebraic_variety("x^2 + y^2 + z^2 - 4", res=8, solve_timeout=0.05)
    assert time.perf_counter() - start < 0.9  # neither slow step was waited for
    assert result.status is Status.PARTIAL
    assert result.value["symbolic_status"] == "timeout"
    assert len(result.value["nodes"]) > 0  # the numeric surface is still there


@pytest.mark.parametrize(
    ("formula", "kwargs", "message"),
    [
        ("x^2 + y^2 + z^2 + 1", {}, "No zero-level surface"),
        ("x^2 + __import__('os')", {}, "Calling '__import__' is not allowed"),
        ("x^2 + y^2 + z^2 - 4", {"res": 1}, "at least 2"),
    ],
)
def test_invalid_varieties_are_refused(formula, kwargs, message):
    with pytest.raises(ValueError, match=message):
        generate_algebraic_variety(formula, **kwargs)


# --- Persistent homology --------------------------------------------------------------------------


@pytest.mark.parametrize("shape", ["noisy_circle", "circle", "noisy_sphere", "sphere", "random_noise", "box"])
def test_point_clouds_have_the_requested_size_and_scale(shape):
    points = generate_point_cloud(shape, 50, 0.05, rng=np.random.default_rng(0))
    assert points.shape == (50, 3)
    assert np.abs(points).max() < 50 * 1.5  # unit shapes scaled by 50, plus a little noise


def test_an_unknown_shape_is_refused():
    with pytest.raises(ValueError, match="Unsupported shape"):
        generate_point_cloud("torus", 10, 0.0)


def test_the_seed_reproduces_the_diagrams_and_is_recorded():
    first, second = process_tda("noisy_circle", 40, 0.1, seed=11), process_tda("noisy_circle", 40, 0.1, seed=11)
    assert first.value == second.value
    assert first.provenance.seed == 11
    fresh = process_tda("noisy_circle", 40, 0.1)
    assert isinstance(fresh.provenance.seed, int)
    assert process_tda("noisy_circle", 40, 0.1, seed=fresh.provenance.seed).value == fresh.value


def test_a_noiseless_circle_has_exactly_one_long_lived_loop():
    # 60 points on a circle of radius 50: the loop is born when neighbours connect (gap about 2 pi 50 / 60 = 5.2)
    # and dies when the inscribed triangles fill it (at side 50 sqrt 3 = 86.6). Spurious bars are short.
    value = process_tda("noisy_circle", 60, 0.0, seed=3).unwrap()
    bars = [death - birth for birth, death in value["barcodes"]["H1"]]
    assert sum(bar > 40 for bar in bars) == 1


def test_a_point_cloud_needs_at_least_one_point():
    with pytest.raises(ValueError):
        process_tda("noisy_circle", 0, 0.0, seed=0)


# --- Graph parsing ---------------------------------------------------------------------------------


def test_edge_lists_accept_labels_and_drop_self_loops():
    graph = parse_edge_list("a b\nb c\nc c\n\n1 a")
    assert sorted(map(str, graph.nodes())) == ["1", "a", "b", "c"]
    assert graph.number_of_edges() == 3
    assert 1 in graph  # integer tokens become integers


@pytest.mark.parametrize(("text", "message"), [("", "empty|no edges|No edges"), ("0 1\n0 1 2", "Line 2 is malformed")])
def test_malformed_edge_lists_name_the_problem(text, message):
    with pytest.raises(ValueError, match=message):
        parse_edge_list(text)


def test_node_link_json_is_simplified():
    data = {
        "directed": True,
        "multigraph": True,
        "graph": {},
        "nodes": [{"id": 0}, {"id": 1}, {"id": 2}],
        "links": [
            {"source": 0, "target": 1, "key": 0},
            {"source": 1, "target": 0, "key": 0},
            {"source": 0, "target": 1, "key": 1},
            {"source": 2, "target": 2, "key": 0},
        ],
    }
    graph = parse_json(json.dumps(data))
    assert not graph.is_directed() and not graph.is_multigraph()
    assert sorted(graph.edges()) == [(0, 1)]
    assert graph.number_of_nodes() == 3


@pytest.mark.parametrize(
    ("text", "message"),
    [("{not json", "not valid JSON"), ("[1, 2]", "JSON object"), ('{"nodes": 3}', "reconstruct")],
)
def test_malformed_json_is_refused(text, message):
    with pytest.raises(ValueError, match=message):
        parse_json(text)


@pytest.mark.parametrize(
    ("formula", "vertices", "edges"),
    [("B_4_2", 10, 15), ("G_3_4", 12, 17), ("S_5", 6, 5), ("ER_12_1.0", 12, 66), ("ER_12_0_3", 12, 0), ("k_4", 4, 6)],
)
def test_formula_families_have_the_right_size(formula, vertices, edges):
    # Barbell B_n_m: two K_n joined by a path with m inner vertices: 2 C(n,2) + m + 1 edges.
    # Grid G_n_m: n(m-1) + m(n-1) edges.
    graph = parse_formula(formula)
    assert (graph.number_of_nodes(), graph.number_of_edges()) == (vertices, edges)


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("Q_3", "Unknown formula"),
        ("Q3", "Could not parse"),
        ("K_0", "positive"),
        ("K_2_3", "wrong number of arguments"),
        ("B_1_2", "n >= 2"),
        ("G_0_3", "positive"),
        ("ER_10_1.5", "between 0.0 and 1.0"),
        (f"K_{MAX_NODES + 1}", "limits"),
        (f"P_{MAX_NODES + 1}", "limits"),
    ],
)
def test_invalid_formulas_are_refused(formula, message):
    with pytest.raises(ValueError, match=message):
        parse_formula(formula)


def test_graphs_over_the_size_limit_are_refused_by_every_parser():
    edges = "\n".join(f"{i} {i + 1}" for i in range(MAX_NODES + 1))
    with pytest.raises(ValueError, match="safety limit"):
        parse_edge_list(edges)
    big = nx.node_link_data(nx.path_graph(MAX_NODES + 1), edges="links")
    with pytest.raises(ValueError, match="safety limit"):
        parse_json(json.dumps(big))


def test_planarity_is_skipped_above_its_edge_limit():
    result = graph_summary(nx.complete_graph(6), planarity_edge_limit=10)
    assert result.status is Status.PARTIAL
    assert result.value["is_planar"] is None
    assert "Planarity check skipped" in result.note
    assert graph_summary(nx.complete_graph(5)).value["is_planar"] is False  # K5 is Kuratowski's graph


# --- Expressions ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("   ", "empty"),
        ("x" * 600, "too long"),
        ("x +", "Could not parse"),
        ("-" * 400 + "x", "too complex"),
        ("'x'", "numeric constants"),
        ("True", "numeric constants"),
        ("1e300", "out of range"),
        ("sin", "must be called"),
        ("y", "Unknown symbol 'y'"),
        ("x % 2", "not allowed"),
        ("not x", "not allowed"),
        ("x.real", "Attribute access"),
        ("x if x else 1", r"Unsupported syntax in formula \(IfExp\)"),
    ],
)
def test_the_expression_parser_refuses_unsafe_or_malformed_input(source, message):
    with pytest.raises(ExpressionError, match=message):
        parse_expression(source, ("x",))


def test_a_trailing_equals_zero_is_accepted():
    assert parse_expression("x^2 - 1 = 0", ("x",)).source == "x**2 - 1"


def test_evaluation_needs_every_used_variable_and_tolerates_singularities():
    expr = parse_expression("1 / x + pi", ("x", "y"))
    with pytest.raises(ExpressionError, match="No value supplied for variable"):
        evaluate(expr, {"y": 1.0})
    values = evaluate(expr, {"x": np.array([0.0, 1.0])})
    assert math.isinf(values[0]) and values[1] == pytest.approx(1 + math.pi)
    assert str(to_sympy(parse_expression("x / 2 - +x", ("x",)))) == "-x/2"


@pytest.mark.parametrize(
    ("source", "degree"),
    [("x^2 * y + 3", 3), ("(x + y)^3 / 2", 3), ("x / y", None), ("x^-1", None), ("x^0.5", None), ("x^y", None),
     ("sin(x)", None), ("-x", 1), ("7", 0)],
)
def test_polynomial_degree_is_read_from_the_syntax_tree(source, degree):
    assert polynomial_degree(parse_expression(source, ("x", "y"))) == degree


# --- Timeouts, circuits, knots, sampling, oracle ----------------------------------------------------


def test_run_with_timeout_returns_the_value_or_stops_waiting():
    assert run_with_timeout(lambda a, b: a + b, 2, 3, timeout=5) == 5
    start = time.perf_counter()
    with pytest.raises(ComputationTimeout, match="0.05s"):
        run_with_timeout(time.sleep, 0.5, timeout=0.05)
    assert time.perf_counter() - start < 0.4


def test_circuit_precedence_is_not_and_xor_or():
    circuit = parse_boolean_circuit("a | b & c").unwrap()
    gates = {node["id"]: node["gate_type"] for node in circuit["nodes"]}
    edges = {tuple(edge) for edge in circuit["edges"]}
    # a | (b & c): the AND gate feeds the OR gate, and a goes straight to OR.
    assert gates == {"OR_1": "OR", "AND_1": "AND", "a": "VAR", "b": "VAR", "c": "VAR"}
    assert edges == {("a", "OR_1"), ("AND_1", "OR_1"), ("b", "AND_1"), ("c", "AND_1")}
    assert circuit["invariants"]["depth"] == 2
    negated = parse_boolean_circuit("~a & b").unwrap()
    assert {tuple(edge) for edge in negated["edges"]} == {("a", "NOT_1"), ("NOT_1", "AND_1"), ("b", "AND_1")}


@pytest.mark.parametrize("formula", ["", "a &", "(a | b", "a b", "a & & b", "1a"])
def test_malformed_circuits_are_refused(formula):
    with pytest.raises(ValueError):
        parse_boolean_circuit(formula)


def test_torus_knot_sampling_is_validated():
    assert len(generate_torus_knot(3, 2, num_points=50).unwrap()["nodes"]) == 50
    with pytest.raises(ValueError, match="at least 3"):
        generate_torus_knot(3, 2, num_points=2)
    with pytest.raises(ValueError, match="link"):
        generate_torus_knot(4, 2)
    with pytest.raises(ValueError, match="between 1 and"):
        generate_torus_knot(0, 3)


def test_stream_seeds_depend_only_on_the_ensemble_seed_and_the_index():
    seeds = [stream_seed(7, index) for index in range(200)]
    assert seeds == [stream_seed(7, index) for index in range(200)]
    assert len(set(seeds)) == 200 and all(0 <= seed < 2**63 for seed in seeds)
    assert stream_seed(8, 0) != stream_seed(7, 0)
    assert stream_seed(7, 3) == 3734971185201626136  # sha256, so the same in every process and on every platform


def test_samples_are_reproducible_from_their_seed():
    assert generate_single_sample(4, seed=9).value == generate_single_sample(4, seed=9).value
    batch = generate_batch_data(5, seed=9)
    assert batch.provenance.seed == 9 and [row["id"] for row in batch.value] == list(range(5))
    assert batch.value == generate_batch_data(5, seed=9).value


def test_an_exact_linear_law_is_discovered():
    # Forests: E = V - beta_0 exactly, while lambda varies independently.
    rows = [
        {"id": i, "vertices": 6 + i, "edges": 5 + i - i % 3, "density": 0.3,
         "algebraic_connectivity": round(0.05 * ((i * 7) % 11), 4), "betti_0": 1 + i % 3}
        for i in range(20)
    ]
    assert [law.equation for law in discover_linear_laws(rows).unwrap()] == ["V - E - β₀ = 0"]


def test_an_outlier_is_flagged_first():
    rows = [
        {"id": i, "vertices": 10, "edges": 15 + i % 3, "density": 0.33, "algebraic_connectivity": 1.0 + 0.01 * i,
         "betti_0": 1}
        for i in range(20)
    ]
    rows.append({"id": 99, "vertices": 30, "edges": 400, "density": 0.92, "algebraic_connectivity": 25.0, "betti_0": 4})
    anomalies = detect_anomalies(rows).unwrap()
    assert anomalies[0]["id"] == 99
    assert "4 components" in anomalies[0]["reason"]


def test_too_few_rows_give_no_laws():
    assert discover_linear_laws([]).unwrap() == []
    few = discover_linear_laws([{"vertices": 3, "edges": 2}] * 4)
    assert few.unwrap() == [] and "Too few samples" in few.note
    assert detect_anomalies([{"id": 0}]).unwrap() == []


# --- Calibration harness ----------------------------------------------------------------------------


def test_measure_returns_the_best_of_several_runs():
    assert 0 < calibrate.measure(lambda: sum(range(1000))) < 1


def test_calibrate_fits_each_benchmark_and_reports_progress():
    calls = []
    fake = calibrate.Benchmark("fake.quadratic", (10, 20), (4, 8), lambda n: lambda: sum(range(n * n * 200)))
    fitted = calibrate.calibrate([fake], quick=True, progress=lambda key, fit: calls.append(key))
    assert calls == ["fake.quadratic"]
    assert fitted["fake.quadratic"]["sizes"] == [4, 8]
    assert fitted["fake.quadratic"]["coefficient"] > 0 and fitted["fake.quadratic"]["exponent"] > 0


def test_every_benchmark_runs_at_its_quick_sizes():
    fitted = calibrate.calibrate(quick=True)
    assert set(fitted) == {b.key for b in calibrate.BENCHMARKS}
    assert all(all(t > 0 for t in fit["seconds"]) for fit in fitted.values())


def test_main_prints_the_machine_the_fit_and_the_measurements(capsys):
    calibrate.main(["--quick", "--only", "knot.torus"])
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("# ") and "1 BLAS thread" in out[0]
    assert any(line.startswith("knot.torus") and "k =" in line for line in out)
    assert out[-1].startswith('knot.torus: "50: ') and out[-1].endswith(' ms"')


def test_main_refuses_unknown_models():
    with pytest.raises(SystemExit):
        calibrate.main(["--quick", "--only", "graph.nonsense"])


def test_reference_machine_never_names_the_host():
    import platform

    assert platform.node() not in calibrate.reference_machine()
