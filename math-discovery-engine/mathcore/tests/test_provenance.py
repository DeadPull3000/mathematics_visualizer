"""
The Result and Provenance types (mathcore.provenance), and the contract every
public computation keeps: it returns a Result whose provenance says what was
computed, how far to trust it, with which libraries, and how long it took.
"""

import importlib
import inspect
import pkgutil
from dataclasses import FrozenInstanceError, replace

import networkx as nx
import numpy as np
import pytest

import mathcore
from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, skipped, timed

E, N, H = Exactness.EXACT, Exactness.NUMERIC, Exactness.HEURISTIC


# --- Exactness ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("levels", "weakest"),
    [
        ((), E),  # nothing to weaken it
        ((E,), E),
        ((E, N), N),
        ((N, E), N),
        ((E, H, N), H),
        ((N, N, N), N),
    ],
)
def test_weakest_returns_the_least_trustworthy_level(levels, weakest):
    assert Exactness.weakest(*levels) is weakest


def test_exactness_values_are_stable_strings():
    # The API serialises these; renaming one is a breaking change.
    assert [level.value for level in Exactness] == ["exact", "numeric", "heuristic"]
    assert [status.value for status in Status] == ["ok", "partial", "skipped"]


# --- Result ---------------------------------------------------------------------------------------

PROV = Provenance("test algorithm", E)


def test_ok_result_unwraps_to_its_value():
    result = Result(42, PROV)
    assert result.ok
    assert result.status is Status.OK
    assert result.unwrap() == 42


def test_partial_result_with_a_value_unwraps_but_is_not_ok():
    result = Result({"a": 1}, PROV, Status.PARTIAL, "b was not computed")
    assert not result.ok
    assert result.unwrap() == {"a": 1}


def test_falsy_values_are_still_values():
    # unwrap checks for None, not truthiness: 0, [] and "" are real answers.
    for value in (0, [], "", 0.0, False):
        assert Result(value, PROV).unwrap() == value


def test_skipped_result_carries_its_note_and_refuses_to_unwrap():
    result = skipped(PROV, "Limited to 10 vertices (this graph has 11).")
    assert result.status is Status.SKIPPED
    assert result.value is None
    assert not result.ok
    with pytest.raises(ValueError, match=r"Limited to 10 vertices \(this graph has 11\)\."):
        result.unwrap()


def test_unwrap_without_a_note_names_the_status():
    with pytest.raises(ValueError, match="status: partial"):
        Result(None, PROV, Status.PARTIAL).unwrap()


def test_results_and_provenance_are_immutable():
    result = Result(1, PROV)
    with pytest.raises(FrozenInstanceError):
        result.value = 2  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        PROV.exactness = H  # type: ignore[misc]


def test_provenance_defaults():
    assert (PROV.complexity, PROV.error_bound, PROV.seed, PROV.seconds) == ("", None, None, 0.0)
    assert dict(PROV.libraries) == {} and dict(PROV.parts) == {}


def test_parts_may_address_nested_fields():
    writhe = Provenance("Gauss integral", N, error_bound=1e-3)
    prov = Provenance("torus knot", N, parts={"invariants.writhe": writhe})
    assert prov.parts["invariants.writhe"] is writhe


# --- libraries ------------------------------------------------------------------------------------


def test_libraries_always_include_mathcore_and_report_versions():
    found = libraries("numpy", "networkx")
    assert set(found) == {"mathcore", "numpy", "networkx"}
    assert found["numpy"] == np.__version__
    assert found["networkx"] == nx.__version__
    assert found["mathcore"] == mathcore.__version__


def test_libraries_are_cached_read_only_and_order_independent():
    assert libraries("scipy", "numpy") is libraries("numpy", "scipy", "numpy")
    with pytest.raises(TypeError):
        libraries("numpy")["numpy"] = "0"  # type: ignore[index]


def test_unknown_distributions_are_reported_as_unknown():
    assert libraries("no-such-distribution-xyz")["no-such-distribution-xyz"] == "unknown"


# --- timed ----------------------------------------------------------------------------------------


def test_timed_records_seconds_and_changes_nothing_else():
    original = Result([1, 2], Provenance("x", N, "O(1)", 1e-9, {"numpy": "1"}, seed=7), Status.PARTIAL, "note")

    @timed
    def compute(scale: int) -> Result[list[int]]:
        """Docstring kept."""
        return replace(original, value=[v * scale for v in original.value])

    result = compute(3)
    assert compute.__name__ == "compute" and compute.__doc__ == "Docstring kept."
    assert result.value == [3, 6]
    assert result.provenance.seconds >= 0.0
    assert replace(result.provenance, seconds=0.0) == original.provenance
    assert (result.status, result.note) == (Status.PARTIAL, "note")


def test_timed_also_times_skipped_results():
    @timed
    def compute() -> Result[int]:
        return skipped(PROV, "over budget")

    result = compute()
    assert result.status is Status.SKIPPED and result.provenance.seconds >= 0.0


# --- The contract over every public entry point ---------------------------------------------------

PATH = nx.path_graph(4)
TRIANGLE = nx.cycle_graph(3)
ROWS = [
    {"id": i, "vertices": n, "edges": n - 1, "density": round(2 / n, 4), "algebraic_connectivity": 0.1, "betti_0": 1}
    for i, n in enumerate(range(5, 17))
]
SQUARE_NODES = [{"id": i, "fx": x, "fy": y, "fz": 0.0} for i, (x, y) in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)])]
SQUARE_FACES = [[0, 1, 2], [0, 2, 3]]


def _knot_nodes() -> list[dict]:
    return mathcore.knot.torus.generate_torus_knot(3, 2).unwrap()["nodes"]


# Every public function that returns a Result, each on a tiny valid input.
ENTRY_POINTS = {
    "mathcore.circuit.boolean.parse_boolean_circuit": lambda f: f("a & b | c"),
    "mathcore.frontiers.ihara.compute_ihara_zeta": lambda f: f(TRIANGLE),
    "mathcore.frontiers.ricci.compute_ollivier_ricci": lambda f: f(PATH),
    "mathcore.frontiers.tropical.analyze_tropical_curve": lambda f: f("x**2 + y**2 + 1"),
    "mathcore.gnn.playground.compute_gnn_comparison": lambda f: f(PATH, "GCN"),
    "mathcore.graph.families.classify_graph": lambda f: f(PATH),
    "mathcore.graph.certificates.graph_certificates": lambda f: f(TRIANGLE),
    "mathcore.graph.homology.compute_simplicial_homology": lambda f: f(TRIANGLE),
    "mathcore.graph.homology.compute_betti_numbers": lambda f: f(TRIANGLE),
    "mathcore.graph.isomorphism.exact_isomorphism": lambda f: f(PATH, nx.path_graph(4), True),
    "mathcore.graph.isomorphism.compute_wl_test": lambda f: f(PATH, TRIANGLE),
    "mathcore.graph.polynomials.graph_polynomials": lambda f: f(TRIANGLE),
    "mathcore.graph.saliency.compute_structural_saliency": lambda f: f(PATH),
    "mathcore.graph.sampling.generate_single_sample": lambda f: f(0, seed=1),
    "mathcore.graph.sampling.generate_batch_data": lambda f: f(3, seed=1),
    "mathcore.graph.spectral.compute_spectral_topology": lambda f: f(PATH),
    "mathcore.graph.summary.graph_summary": lambda f: f(PATH),
    "mathcore.knot.torus.compute_alexander_polynomial": lambda f: f(3, 2),
    "mathcore.knot.torus.compute_gauss_linking_integral": lambda f: f(_knot_nodes()),
    "mathcore.knot.torus.generate_torus_knot": lambda f: f(3, 2),
    "mathcore.manifold.surfaces.compute_discrete_curvatures": lambda f: f(SQUARE_NODES, SQUARE_FACES),
    "mathcore.manifold.surfaces.generate_manifold": lambda f: f("torus", res=4),
    "mathcore.oracle.laws.discover_linear_laws": lambda f: f(ROWS),
    "mathcore.oracle.laws.discover_polynomial_laws": lambda f: f(ROWS),
    "mathcore.oracle.laws.detect_anomalies": lambda f: f(ROWS),
    "mathcore.oracle.laws.discover_all_laws": lambda f: f(ROWS),
    "mathcore.tda.persistence.compute_persistent_homology": lambda f: f(np.random.default_rng(0).normal(size=(6, 3))),
    "mathcore.tda.persistence.process_tda": lambda f: f("noisy_circle", 20, 0.0, seed=1),
    "mathcore.variety.implicit.generate_algebraic_variety": lambda f: f("x^2 + y^2 + z^2 - 1", res=8),
}
# Helpers that build Results rather than compute them.
NOT_COMPUTATIONS = {"mathcore.provenance.skipped", "mathcore.provenance.timed"}


def _public_result_functions() -> set[str]:
    found = set()
    for module_info in pkgutil.walk_packages(mathcore.__path__, "mathcore."):
        if module_info.name == "mathcore.calibrate":
            continue
        module = importlib.import_module(module_info.name)
        for name, fn in vars(module).items():
            if name.startswith("_") or not inspect.isfunction(fn) or fn.__module__ != module.__name__:
                continue
            if "Result" in str(inspect.signature(fn).return_annotation):
                found.add(f"{module.__name__}.{name}")
    return found - NOT_COMPUTATIONS


def test_the_contract_covers_every_public_computation():
    assert _public_result_functions() == set(ENTRY_POINTS)


def _resolve(path: str):
    module, name = path.rsplit(".", 1)
    return getattr(importlib.import_module(module), name)


def _check(prov: Provenance, where: str) -> None:
    assert isinstance(prov, Provenance), where
    assert prov.algorithm.strip(), f"{where}: empty algorithm"
    assert isinstance(prov.exactness, Exactness), where
    assert prov.error_bound is None or prov.error_bound >= 0, where
    assert prov.seconds >= 0, where


@pytest.mark.parametrize("path", sorted(ENTRY_POINTS))
def test_entry_point_returns_a_result_with_full_provenance(path):
    result = ENTRY_POINTS[path](_resolve(path))
    assert isinstance(result, Result)
    assert result.status is Status.OK, result.note
    assert result.value is not None
    prov = result.provenance
    _check(prov, path)
    assert "mathcore" in prov.libraries
    for key, part in prov.parts.items():
        _check(part, f"{path} part {key}")
        # The whole is only as trustworthy as its weakest part.
        assert Exactness.weakest(prov.exactness, part.exactness) is prov.exactness, key
