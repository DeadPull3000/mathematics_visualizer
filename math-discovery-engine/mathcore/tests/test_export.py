"""
Exports to other systems. The Python scripts are run here. SageMath, Macaulay2 and LaTeX are not test
dependencies, so for those the data in the program is read back and compared with the object.
"""

from __future__ import annotations

import re
from contextlib import redirect_stdout
from io import StringIO

import networkx as nx
import pytest
import sympy as sp

from mathcore import export
from mathcore.expressions import parse_expression, to_sympy

HOSTILE = nx.Graph([('a"\n); import os', "}\\input{x}%"), ("b", "it's")])
HOSTILE.add_node(3)

GRAPHS = [
    pytest.param(nx.petersen_graph(), id="petersen"),
    pytest.param(nx.empty_graph(1), id="one-vertex"),
    pytest.param(nx.disjoint_union(nx.path_graph(3), nx.empty_graph(2)), id="isolated"),
    pytest.param(HOSTILE, id="hostile-labels"),
]


def run(script: str) -> tuple[dict, str]:
    scope: dict = {}
    out = StringIO()
    with redirect_stdout(out):
        exec(compile(script, "export.py", "exec"), scope)
    return scope, out.getvalue()


@pytest.mark.parametrize("graph", GRAPHS)
def test_the_python_script_rebuilds_the_graph(graph):
    scope, printed = run(export.graph_to_python(graph))
    assert dict(scope["G"].adjacency()) == dict(graph.adjacency())
    assert f"Components: {nx.number_connected_components(graph)}" in printed


@pytest.mark.parametrize("graph", GRAPHS)
def test_the_sage_script_holds_the_graph(graph):
    script = export.graph_to_sage(graph)
    data = script[: script.index("G = Graph(")]  # plain Python up to here
    scope, _ = run(data)
    assert scope["vertices"] == list(graph)
    assert {frozenset(e) for e in scope["edges"]} == {frozenset(e) for e in graph.edges()}


@pytest.mark.parametrize("graph", GRAPHS)
def test_the_macaulay2_script_holds_the_edge_ideal(graph):
    script = export.graph_to_macaulay2(graph)
    code = "\n".join(line for line in script.splitlines() if not line.startswith("--"))
    order = list(graph)
    edges = {frozenset((order[int(i)], order[int(j)])) for i, j in re.findall(r"x_(\d+)\*x_(\d+)", code)}
    assert edges == {frozenset(e) for e in graph.edges()}
    assert f"QQ[x_0..x_{len(graph) - 1}]" in code
    assert "import os" not in code  # labels stay in comments, on one line each


@pytest.mark.parametrize("graph", GRAPHS)
def test_the_tikz_picture_draws_every_vertex_and_edge_once(graph):
    picture = export.graph_to_tikz(graph)
    order = list(graph)
    edges = [frozenset((order[int(i)], order[int(j)])) for i, j in re.findall(r"\\draw \(v(\d+)\) -- \(v(\d+)\);", picture)]
    assert len(edges) == graph.number_of_edges() and set(edges) == {frozenset(e) for e in graph.edges()}
    positions = re.findall(r"\\node\[vertex\] \(v\d+\) at \((.*?)\)", picture)
    assert len(positions) == len(set(positions)) == len(graph)
    assert "\\input" not in picture and "%" not in picture.split("\n", 1)[1].replace("\\%", "")
    assert picture == export.graph_to_tikz(graph)


def test_tikz_writes_any_label_in_ascii():
    """pdflatex stops at a character its fonts lack, and then makes no picture at all."""
    labels = {
        "α₁": r"$\alpha$\textsubscript{1}", "Ω": r"$\Omega$", "x²": r"x\textsuperscript{2}", "é": r"\'{e}", "e\u0301t": r"\'{e}t",
        "ế": r"\'{\^{e}}", "Łódź": r"\L{}\'{o}d\'{z}", "中": "U+4E2D", "ά": "U+03AC", "ℝ": "U+211D", "a\tb": "a b",
    }
    picture = export.graph_to_tikz(nx.complete_graph(list(labels)))
    assert picture.isascii()
    assert re.findall(r"\) \{(.*)\};", picture) == list(labels.values())


def test_limits():
    with pytest.raises(ValueError, match="100 vertices"):
        export.graph_to_tikz(nx.path_graph(101))
    with pytest.raises(ValueError, match="no vertices"):
        export.graph_to_macaulay2(nx.Graph())
    assert "\n-- betti res I" in export.graph_to_macaulay2(nx.path_graph(13))


POLYNOMIALS = ["x**2 + y**2 - z**2", "x", "0.1*x*y*z - x**3/3 + t", "(x + y)**3 - z"]


@pytest.mark.parametrize("formula", POLYNOMIALS)
def test_sage_and_macaulay2_get_the_same_polynomial(formula):
    F = to_sympy(parse_expression(formula, ("x", "y", "z", "t"))).subs("t", sp.Rational(1, 2))
    for script, pattern in (
        (export.variety_to_sage(formula, 0.5), r"^F = R\((.*)\)$"),
        (export.variety_to_macaulay2(formula, 0.5), r"^F = promote\((.*), R\)$"),
    ):
        text = re.search(pattern, script, re.MULTILINE)[1]
        assert sp.expand(to_sympy(parse_expression(text.replace("^", "**"), ("x", "y", "z"))) - F) == 0


@pytest.mark.parametrize("formula", ["7", "x - x", "(x + y)**2 - x**2 - 2*x*y - y**2", "t + sin(1)"])
@pytest.mark.parametrize("write", [export.variety_to_python, export.variety_to_sage, export.variety_to_macaulay2])
def test_a_constant_formula_is_not_a_surface(write, formula):
    with pytest.raises(ValueError, match="does not define a surface"):
        write(formula)


def test_the_python_script_decides_smoothness():
    _, sphere = run(export.variety_to_python("x**2 + y**2 + z**2 - 0.05"))
    assert "singular locus: [1]" in sphere
    _, cone = run(export.variety_to_python("x**2 + y**2 - z**2"))
    assert "singular locus: [x, y, z]" in cone


def test_formulas_that_are_not_polynomials():
    formula = "sin(x) + abs(y)*e - z*pi"
    _, printed = run(export.variety_to_python(formula))
    assert "cos(x)" in printed and "Groebner" not in printed
    sage = export.variety_to_sage(formula)
    assert "F = -pi*Z + sin(X) + e*abs(Y)" in sage and "PolynomialRing" not in sage
    for text in (formula, "1/x", "x*pi"):
        with pytest.raises(ValueError, match="polynomials"):
            export.variety_to_macaulay2(text)
    with pytest.raises(ValueError):
        export.variety_to_python("__import__('os')")
