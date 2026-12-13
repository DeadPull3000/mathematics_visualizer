"""
Known-answer corpus (plan task 2.4)
===================================
``mathcore/corpus/*.toml`` lists graphs, graph pairs, torus knots, triangulated surfaces and plane curves whose
invariants are known from the literature or follow from a short derivation stated next to the value. This module
rebuilds every object, computes every invariant listed for it with mathcore, and compares. There is one
parametrized test per family of checks, with ids "<object>-<invariant>", so a failure names both. No expected
value is taken from mathcore's output.

The corpus is validated first: each kind of entry has a fixed set of allowed keys, each with a type, so a
misspelt key fails the run instead of silently disabling a check.
"""

from __future__ import annotations

import functools
import itertools
import math
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import networkx as nx
import numpy as np
import pytest
import sympy
from numpy.polynomial import polynomial as npoly

from mathcore.frontiers.ihara import compute_ihara_zeta
from mathcore.frontiers.ricci import compute_ollivier_ricci
from mathcore.frontiers.tropical import analyze_tropical_curve
from mathcore.graph.families import classify_graph
from mathcore.graph.homology import compute_simplicial_homology
from mathcore.graph.isomorphism import compute_wl_test, exact_isomorphism
from mathcore.graph.parsing import parse_formula
from mathcore.graph.spectral import compute_spectral_topology
from mathcore.graph.summary import graph_summary
from mathcore.knot.torus import compute_alexander_polynomial, generate_torus_knot
from mathcore.manifold.surfaces import generate_manifold
from mathcore.provenance import Result, Status

# --- Graph constructions -------------------------------------------------------------------------------------------
#
# A corpus graph is "formula:<text>" (mathcore's parser), "networkx:<name>" (a generator called without arguments)
# or "special:<name>", one of the constructions below.


def _shrikhande() -> nx.Graph:
    """Vertices Z4 x Z4; (a, b) ~ (c, d) iff the difference is +-(0, 1), +-(1, 0) or +-(1, 1)."""
    graph = nx.Graph()
    for a, b in itertools.product(range(4), repeat=2):
        for da, db in [(0, 1), (0, 3), (1, 0), (3, 0), (1, 1), (3, 3)]:
            graph.add_edge((a, b), ((a + da) % 4, (b + db) % 4))
    return graph


def _rook4() -> nx.Graph:
    """The 4 x 4 rook's graph, the Cartesian product K4 x K4, relabelled to the integers 0..15."""
    return nx.convert_node_labels_to_integers(nx.cartesian_product(nx.complete_graph(4), nx.complete_graph(4)))


def _two_triangles() -> nx.Graph:
    return nx.disjoint_union(nx.complete_graph(3), nx.complete_graph(3))


# Vertex i of the Petersen graph becomes PETERSEN_RELABELLING[i]. It is not an automorphism (tested below), so the
# edge sets differ and an isomorphism has to be found rather than read off.
PETERSEN_RELABELLING = (3, 7, 0, 9, 4, 1, 8, 2, 6, 5)


def _petersen_relabelled() -> nx.Graph:
    return nx.relabel_nodes(nx.petersen_graph(), dict(enumerate(PETERSEN_RELABELLING)))


# The facets of the 6-vertex real projective plane (the hemi-icosahedron).
RP2_FACETS = ("123", "134", "145", "156", "162", "235", "346", "452", "563", "624")


def _rp2() -> nx.Graph:
    """
    The 1-skeleton of the barycentric subdivision of RP2_FACETS: one vertex per nonempty face, labelled by its
    sorted vertices, and an edge from each face to each of its proper nonempty subfaces. A barycentric subdivision
    is a flag complex, so the clique complex of this graph is the subdivided RP2 itself.
    """
    faces = {"".join(sorted(sub)) for facet in RP2_FACETS for k in (1, 2, 3) for sub in itertools.combinations(facet, k)}
    graph = nx.Graph()
    graph.add_nodes_from(faces)
    graph.add_edges_from((small, big) for big in faces for small in faces if set(small) < set(big))
    return graph


def _prism16() -> nx.Graph:
    """The 16-gonal prism, the Cartesian product C16 x K2, which networkx calls the circular ladder."""
    return nx.circular_ladder_graph(16)


SPECIAL_GRAPHS: dict[str, Callable[[], nx.Graph]] = {
    "shrikhande": _shrikhande,
    "rook4": _rook4,
    "two_triangles": _two_triangles,
    "petersen_relabelled": _petersen_relabelled,
    "rp2": _rp2,
    "prism16": _prism16,
}


def _special(name: str) -> nx.Graph:
    if name not in SPECIAL_GRAPHS:
        raise ValueError(f"Unknown special graph {name!r}; the constructions are {sorted(SPECIAL_GRAPHS)}.")
    return SPECIAL_GRAPHS[name]()


def _networkx(name: str) -> nx.Graph:
    generator = getattr(nx, name, None)
    if not callable(generator):
        raise ValueError(f"networkx has no generator {name!r}.")
    return generator()


BUILDERS: dict[str, Callable[[str], nx.Graph]] = {"formula": parse_formula, "networkx": _networkx, "special": _special}


def build_graph(spec: str) -> nx.Graph:
    """The graph a corpus build string names, such as "formula:K_5", "networkx:petersen_graph" or "special:rp2"."""
    prefix, colon, argument = spec.partition(":")
    if not colon or prefix not in BUILDERS:
        raise ValueError(f"Unknown build {spec!r}: expected <prefix>:<argument>, with a prefix in {sorted(BUILDERS)}.")
    graph = BUILDERS[prefix](argument)
    if not isinstance(graph, nx.Graph) or graph.is_directed() or graph.is_multigraph():
        raise ValueError(f"{spec!r} does not build a simple undirected graph.")
    return graph


def test_unknown_builds_fail_loudly():
    with pytest.raises(ValueError, match="Unknown special graph"):
        build_graph("special:no_such_graph")
    with pytest.raises(ValueError, match="no generator"):
        build_graph("networkx:no_such_graph")
    with pytest.raises(ValueError, match="Unknown build"):
        build_graph("petersen_graph")


def test_petersen_relabelling_is_a_permutation_but_not_an_automorphism():
    assert sorted(PETERSEN_RELABELLING) == list(range(10))
    original = {frozenset(edge) for edge in nx.petersen_graph().edges()}
    assert {frozenset(edge) for edge in build_graph("special:petersen_relabelled").edges()} != original


@pytest.mark.parametrize("name", ["shrikhande", "rook4"])
def test_shrikhande_and_rook_constructions_are_strongly_regular_16_6_2_2(name):
    # lambda = mu = 2: any two distinct vertices, adjacent or not, have exactly two common neighbours.
    graph = build_graph(f"special:{name}")
    assert len(graph) == 16
    assert {degree for _, degree in graph.degree()} == {6}
    assert {len(set(graph[u]) & set(graph[v])) for u, v in itertools.combinations(graph, 2)} == {2}


def test_rp2_facets_triangulate_a_closed_surface_with_euler_characteristic_one():
    edges = Counter(frozenset(edge) for facet in RP2_FACETS for edge in itertools.combinations(facet, 2))
    assert set(edges.values()) == {2}  # every edge lies in exactly two triangles: no boundary
    for vertex in "123456":  # every vertex link is a single cycle: a surface, not a pseudo-surface
        link = nx.Graph([tuple(facet.replace(vertex, "")) for facet in RP2_FACETS if vertex in facet])
        assert nx.is_connected(link)
        assert {degree for _, degree in link.degree()} == {2}
    # The only closed surface with Euler characteristic 1 is RP2.
    assert 6 - len(edges) + len(RP2_FACETS) == 1


# --- The corpus and its schema -------------------------------------------------------------------------------------

CORPUS_DIR = Path(__file__).resolve().parents[1] / "corpus"
CORPUS: dict[str, dict[str, Any]] = {
    path.name: tomllib.loads(path.read_text(encoding="utf-8")) for path in sorted(CORPUS_DIR.glob("*.toml"))
}


class Kind(NamedTuple):
    """What a corpus value must be."""

    description: str
    accepts: Callable[[Any], bool]


def _list_of(description: str, item: Callable[[Any], bool], *, allow_empty: bool = False) -> Kind:
    return Kind(description, lambda value: type(value) is list and (allow_empty or bool(value)) and all(map(item, value)))


# type() rather than isinstance(): bool is a subclass of int, and true == 1 would pass an integer comparison.
TEXT = Kind("a non-empty string", lambda value: type(value) is str and bool(value.strip()))
INTEGER = Kind("an integer", lambda value: type(value) is int)
BOOLEAN = Kind("a boolean", lambda value: type(value) is bool)
NUMBER = Kind("a number", lambda value: type(value) in (int, float))
INTEGERS = _list_of("a non-empty list of integers", lambda item: type(item) is int)
NUMBERS = _list_of("a non-empty list of numbers", lambda item: type(item) in (int, float))
TORSION = _list_of("a list of integers greater than 1", lambda item: type(item) is int and item > 1, allow_empty=True)
FORMULAS = Kind(
    "three formulas [x, y, z]", lambda value: type(value) is list and len(value) == 3 and all(map(TEXT.accepts, value))
)


class Table(NamedTuple):
    """The keys one kind of corpus entry may have. Every entry states at least one of the known ``values``."""

    required: dict[str, Kind]
    optional: dict[str, Kind]
    values: frozenset[str]


COMMON = {"name": TEXT, "source": TEXT}
GRAPH_VALUES = {
    "vertices": INTEGER,
    "edges": INTEGER,
    "regular_degree": INTEGER,
    "girth": INTEGER,
    "diameter": INTEGER,
    "radius": INTEGER,
    "bipartite": BOOLEAN,
    "planar": BOOLEAN,
    "laplacian_spectrum": NUMBERS,
    "betti": INTEGERS,
    "triangles": INTEGER,
    "ramanujan": BOOLEAN,
    "ricci_curvature": NUMBER,
    "integral_torsion_h1": TORSION,
}
PAIR_VALUES = {"wl_indistinguishable": BOOLEAN, "isomorphic": BOOLEAN}
KNOT_VALUES = {"alexander": TEXT, "genus": INTEGER, "crossing_number": INTEGER, "bridge_index": INTEGER}
CURVE_VALUES = {"area": NUMBER, "boundary_points": INTEGER, "genus": INTEGER}

SCHEMA: dict[str, Table] = {
    "graph": Table(COMMON | {"build": TEXT}, GRAPH_VALUES, frozenset(GRAPH_VALUES)),
    # A pair exists to compare the two verdicts, so both are required.
    "pair": Table(COMMON | {"first": TEXT, "second": TEXT} | PAIR_VALUES, {}, frozenset(PAIR_VALUES)),
    "knot": Table(COMMON | {"p": INTEGER, "q": INTEGER}, KNOT_VALUES, frozenset(KNOT_VALUES)),
    # `closed` decides whether Gauss-Bonnet is checked, so it cannot be left out. `expr` is for custom patches.
    "surface": Table(
        COMMON | {"shape": TEXT, "resolutions": INTEGERS, "closed": BOOLEAN, "euler_characteristic": INTEGER},
        {"expr": FORMULAS},
        frozenset({"euler_characteristic"}),
    ),
    "curve": Table(COMMON | {"formula": TEXT}, CURVE_VALUES, frozenset(CURVE_VALUES)),
}


def _entries(kind: str) -> list[dict[str, Any]]:
    """Every [[kind]] entry of the corpus. Malformed tables are left out here and reported by the shape test."""
    found: list[dict[str, Any]] = []
    for document in CORPUS.values():
        entries = document.get(kind, [])
        if isinstance(entries, list):
            found += [entry for entry in entries if isinstance(entry, dict)]
    return found


GRAPHS, PAIRS, KNOTS, SURFACES, CURVES = (_entries(kind) for kind in ("graph", "pair", "knot", "surface", "curve"))


def _problems(kind: str, entry: dict[str, Any]) -> list[str]:
    """What is wrong with one entry: unknown or missing keys, values of the wrong type, no known value."""
    table = SCHEMA[kind]
    allowed = table.required | table.optional
    problems = [f"unknown key {key!r}" for key in entry if key not in allowed]
    problems += [f"missing key {key!r}" for key in table.required if key not in entry]
    problems += [
        f"{key} = {value!r} is not {allowed[key].description}"
        for key, value in entry.items()
        if key in allowed and not allowed[key].accepts(value)
    ]
    if not table.values & set(entry):
        problems.append(f"no known value: state at least one of {sorted(table.values)}")
    return problems


@pytest.mark.parametrize("filename", sorted(CORPUS))
def test_corpus_file_is_well_formed(filename):
    problems = []
    for kind, entries in CORPUS[filename].items():
        if kind not in SCHEMA:
            problems.append(f"unknown table {kind!r}; the tables are {sorted(SCHEMA)}")
        elif not (isinstance(entries, list) and all(isinstance(entry, dict) for entry in entries)):
            problems.append(f"{kind!r} must be an array of tables, written [[{kind}]]")
        else:
            problems += [
                f"[[{kind}]] {entry.get('name', '<unnamed>')!r}: {problem}"
                for entry in entries
                for problem in _problems(kind, entry)
            ]
    assert not problems, f"{filename}:\n" + "\n".join(problems)


def test_corpus_has_every_kind_of_entry_with_unique_names():
    for kind in SCHEMA:
        names = [entry.get("name") for entry in _entries(kind)]
        # An empty table would turn its checks into empty parameter sets, which pytest skips instead of failing.
        assert names, f"{CORPUS_DIR} has no [[{kind}]] entries"
        duplicates = [name for name, count in Counter(names).items() if count > 1]
        assert not duplicates, f"duplicate [[{kind}]] names: {duplicates}"


def test_every_graph_build_names_a_construction():
    builds = {entry.get("build") for entry in GRAPHS} | {entry.get(key) for entry in PAIRS for key in ("first", "second")}
    for spec in builds:
        assert isinstance(spec, str), f"{spec!r} is not a build string"
        build_graph(spec)


def _id(name: Any) -> str:
    """An ASCII test id for an entry name: pytest escapes other characters, which makes ids hard to read."""
    text = str(name).translate({0x2013: "-", 0x25A1: "x"})  # en dash, and the box of a Cartesian product
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def _cases(entries: list[dict[str, Any]], *keys: str) -> list[Any]:
    """One case per entry and listed key that the entry states, with id "<entry name>-<key>"."""
    return [
        pytest.param(entry, key, id=f"{_id(entry.get('name'))}-{key}")
        for entry in entries
        for key in keys
        if key in entry
    ]


# --- Graphs --------------------------------------------------------------------------------------------------------

SIZE_FIELDS = {"vertices": "num_nodes", "edges": "num_edges"}
CLASSIFICATION_FIELDS = {
    "regular_degree": "regular_degree",
    "girth": "girth",
    "diameter": "diameter",
    "radius": "radius",
    "bipartite": "is_bipartite",
}


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, *SIZE_FIELDS))
def test_graph_size(entry, key):
    graph = build_graph(entry["build"])
    assert (len(graph) if key == "vertices" else graph.number_of_edges()) == entry[key]
    result = graph_summary(graph)
    assert result.status is Status.OK
    assert result.value[SIZE_FIELDS[key]] == entry[key]


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, *CLASSIFICATION_FIELDS))
def test_graph_classification(entry, key):
    result = classify_graph(build_graph(entry["build"]))
    assert result.status is Status.OK
    assert result.value[CLASSIFICATION_FIELDS[key]] == entry[key]


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, "planar"))
def test_graph_planarity(entry, key):
    result = graph_summary(build_graph(entry["build"]))
    assert result.status is Status.OK
    assert result.value["is_planar"] == entry[key]


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, "laplacian_spectrum"))
def test_laplacian_spectrum(entry, key):
    result = compute_spectral_topology(build_graph(entry["build"]))
    assert result.status is Status.OK
    assert result.value["laplacian_eigenvalues"] == pytest.approx(entry[key], abs=1e-4)


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, "betti", "triangles"))
def test_clique_complex_homology(entry, key):
    graph = build_graph(entry["build"])
    result = compute_simplicial_homology(graph)
    assert result.status is Status.OK
    if key == "betti":
        assert result.value["betti_numbers"] == entry[key]
    else:
        # The triangle list is complete: above MAX_HOMOLOGY_SIMPLICES the whole result is SKIPPED, never truncated.
        triangles = [frozenset(triangle) for triangle in result.value["triangles"]]
        assert all(len(t) == 3 and all(graph.has_edge(u, v) for u, v in itertools.combinations(t, 2)) for t in triangles)
        assert len(set(triangles)) == len(triangles) == entry[key]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="integral homology is not implemented (plan 7.5)")
@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, "integral_torsion_h1"))
def test_integral_homology_torsion(entry, key):
    # Expected field once plan 7.5 lands: value["torsion"][k], the invariant factors greater than 1 of the torsion
    # subgroup of H_k(K; Z), alongside the rational betti_numbers. Until then the field is missing and this fails.
    result = compute_simplicial_homology(build_graph(entry["build"]))
    assert result.status is Status.OK
    assert "torsion" in result.value, "compute_simplicial_homology reports no integral torsion"
    assert result.value["torsion"][1] == entry[key]


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, "ramanujan"))
def test_ramanujan_property_and_graph_riemann_hypothesis(entry, key):
    """
    For a connected (q + 1)-regular graph, Z(G, u)^-1 = (1 - u^2)^(|E| - |V|) prod (1 - lambda u + q u^2) over the
    adjacency eigenvalues (Ihara; Bass 1992), so Z has 2|E| poles. lambda = +-(q + 1) and the first factor give
    poles of modulus 1 and 1/q; |lambda| <= 2 sqrt(q) gives two poles of modulus 1/sqrt(q); and
    2 sqrt(q) < |lambda| < q + 1 gives two real poles of moduli neither 1, 1/q nor 1/sqrt(q). So every pole
    modulus is 1, 1/q or 1/sqrt(q) exactly when the graph is Ramanujan: the graph Riemann hypothesis.
    """
    graph = build_graph(entry["build"])
    degrees = {degree for _, degree in graph.degree()}
    assert len(degrees) == 1 and min(degrees) >= 3 and nx.is_connected(graph), "Ramanujan needs connected, d-regular, d >= 3"
    q = min(degrees) - 1
    result = compute_ihara_zeta(graph)
    assert result.status is Status.OK
    assert result.value["is_ramanujan"] == entry[key]
    moduli = [pole["abs"] for pole in result.value["poles"]]
    assert len(moduli) == 2 * graph.number_of_edges()
    off_circles = [modulus for modulus in moduli if min(abs(modulus - r) for r in (1, 1 / q, 1 / math.sqrt(q))) > 1e-3]
    if entry[key]:
        assert not off_circles, f"pole moduli other than 1, 1/q and 1/sqrt(q): {off_circles}"
    else:
        assert off_circles, "a non-Ramanujan graph must have a pole off |u| = 1, 1/q and 1/sqrt(q)"


def test_ihara_bass_polynomial_of_k4():
    """
    K4 has adjacency eigenvalues 3, -1, -1, -1 and Q = D - I = 2I, which commutes with A, so
    det(I - uA + u^2 Q) = prod (1 - lambda u + 2u^2) = (1 - 3u + 2u^2)(1 + u + 2u^2)^3.
    """
    expected = npoly.polymul([1, -3, 2], npoly.polypow([1, 1, 2], 3))  # ascending powers of u
    result = compute_ihara_zeta(build_graph("formula:K_4"))
    assert result.status is Status.OK
    # The coefficients are integers and mathcore rounds them to 4 decimals.
    assert result.value["bass_polynomial_coeffs"] == pytest.approx(expected.tolist(), abs=1e-4)


@pytest.mark.parametrize(("entry", "key"), _cases(GRAPHS, "ricci_curvature"))
def test_ollivier_ricci_curvature(entry, key):
    graph = build_graph(entry["build"])
    result = compute_ollivier_ricci(graph, alpha=0.0)
    assert result.status is Status.OK
    edges = result.value["edges"]
    assert len(edges) == graph.number_of_edges()
    assert {frozenset((edge["u"], edge["v"])) for edge in edges} == {frozenset(edge) for edge in graph.edges()}
    for edge in edges:
        assert edge["curvature"] == pytest.approx(entry[key], abs=1e-3), f"edge ({edge['u']}, {edge['v']})"


# --- Pairs ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("entry", "key"), _cases(PAIRS, "wl_indistinguishable"))
def test_pair_wl_verdict(entry, key):
    result = compute_wl_test(build_graph(entry["first"]), build_graph(entry["second"]))
    assert result.status is Status.OK
    assert result.value.indistinguishable == entry[key]


@pytest.mark.parametrize(("entry", "key"), _cases(PAIRS, "isomorphic"))
def test_pair_isomorphism(entry, key):
    first, second = build_graph(entry["first"]), build_graph(entry["second"])
    # The 1-WL verdict comes from the corpus, so this case depends only on the exact decision.
    result = exact_isomorphism(first, second, entry["wl_indistinguishable"])
    assert result.status is Status.OK
    verdict = result.value
    assert verdict.isomorphic == entry[key]
    if verdict.isomorphic:
        # The mapping is the certificate: a bijection V(first) -> V(second) that maps the edges onto the edges.
        mapping = verdict.mapping
        assert mapping is not None
        assert set(mapping) == set(first)
        assert set(mapping.values()) == set(second) and len(second) == len(mapping)
        assert {frozenset((mapping[u], mapping[v])) for u, v in first.edges()} == {
            frozenset(edge) for edge in second.edges()
        }


# --- Knots ---------------------------------------------------------------------------------------------------------


def _same_polynomial(a: str, b: str) -> bool:
    return sympy.expand(sympy.sympify(a) - sympy.sympify(b)) == 0


@pytest.mark.parametrize(("entry", "key"), _cases(KNOTS, *KNOT_VALUES))
def test_torus_knot_invariants(entry, key):
    result = generate_torus_knot(entry["p"], entry["q"])
    assert result.status is Status.OK
    value = result.value
    if key == "alexander":
        observed = value["alexander_polynomial"]
        assert _same_polynomial(observed, entry[key]), f"{observed} != {entry[key]}"
    elif key == "crossing_number":
        assert value["invariants"]["crossing_number"] == entry[key]
    else:
        assert value[key] == entry[key]


@pytest.mark.parametrize(("entry", "key"), _cases(KNOTS, "alexander"))
def test_alexander_polynomial(entry, key):
    result = compute_alexander_polynomial(entry["p"], entry["q"])
    assert result.status is Status.OK
    assert _same_polynomial(result.value, entry[key]), f"{result.value} != {entry[key]}"


# --- Surfaces ------------------------------------------------------------------------------------------------------


@functools.cache
def _mesh(shape: str, res: int, expr: tuple[str, ...]) -> Result[dict[str, Any]]:
    """generate_manifold, once per surface and resolution: both surface checks read the same mesh."""
    x, y, z = expr or ("", "", "")
    return generate_manifold(shape, res, expr_x=x, expr_y=y, expr_z=z)


def _surface_cases(*, closed_only: bool) -> list[Any]:
    return [
        pytest.param(entry, res, id=f"{_id(entry.get('name'))}-res{res}")
        for entry in SURFACES
        if entry.get("closed") is True or not closed_only
        for res in entry.get("resolutions", [])
    ]


@pytest.mark.parametrize(("entry", "res"), _surface_cases(closed_only=False))
def test_surface_euler_characteristic(entry, res):
    result = _mesh(entry["shape"], res, tuple(entry.get("expr", ())))
    assert result.status is Status.OK
    assert result.value["invariants"]["euler_characteristic"] == entry["euler_characteristic"]


@pytest.mark.parametrize(("entry", "res"), _surface_cases(closed_only=True))
def test_discrete_gauss_bonnet(entry, res):
    """
    On a closed triangulated surface the angle deficits sum to 2 pi V - pi F = 2 pi (V - E + F), because
    3F = 2E. mathcore reports K_i = deficit_i / A_i with A_i the barycentric area, so sum K_i A_i = 2 pi chi.
    """
    result = _mesh(entry["shape"], res, tuple(entry.get("expr", ())))
    assert result.status is Status.OK
    nodes, faces, curvature = result.value["nodes"], result.value["faces"], result.value["gaussian_curvature"]
    edge_uses = Counter(frozenset(edge) for face in faces for edge in itertools.combinations(face, 2))
    assert set(edge_uses.values()) == {2}, "the theorem needs a closed mesh: every edge in exactly two triangles"

    position = {node["id"]: np.array([node["fx"], node["fy"], node["fz"]]) for node in nodes}
    area = dict.fromkeys(position, 0.0)  # barycentric: a third of each incident triangle
    for a, b, c in faces:
        third = float(np.linalg.norm(np.cross(position[b] - position[a], position[c] - position[a]))) / 6
        for vertex in (a, b, c):
            area[vertex] += third
    assert set(curvature) == set(position)
    total = sum(curvature[vertex] * area[vertex] for vertex in position)
    # mathcore rounds K_i to 5 decimals, so each term is off by at most 0.5e-5 A_i; the theorem itself is exact.
    # A margin of 1e-4 sum(A_i) would exceed 4 pi on the torus (its mesh is scaled by 50) and could not tell
    # chi = 0 from chi = 2.
    tolerance = 0.5e-5 * sum(area.values()) + 1e-6
    assert abs(total - 2 * math.pi * entry["euler_characteristic"]) <= tolerance


# --- Curves --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("entry", "key"), _cases(CURVES, *CURVE_VALUES))
def test_newton_polygon(entry, key):
    result = analyze_tropical_curve(entry["formula"])
    assert result.status is Status.OK
    value = result.value
    if key == "area":
        assert value["area"] == entry[key]  # exact: half an integer
    elif key == "boundary_points":
        assert value["boundary_points_count"] == entry[key]
    else:
        assert value["tropical_genus"] == entry[key]
        assert len(value["interior_lattice_points"]) == entry[key]
