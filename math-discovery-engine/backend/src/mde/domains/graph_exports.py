"""Exports shared by the domains whose input is one graph."""

from __future__ import annotations

from collections.abc import Callable, Mapping

import networkx as nx

from mathcore.export import graph_to_macaulay2, graph_to_python, graph_to_sage, graph_to_tikz
from mde.domains.contract import ExportFormat
from mde.domains.graph_input import parse_graph
from mde.models.topology import MathRequest


def _exporter(write: Callable[[nx.Graph], str]) -> Callable[[MathRequest], str]:
    return lambda payload: write(parse_graph(payload.input_type, payload.raw_data))


GRAPH_EXPORTS: Mapping[ExportFormat, Callable[[MathRequest], str]] = {
    "python": _exporter(graph_to_python),
    "sage": _exporter(graph_to_sage),
    "macaulay2": _exporter(graph_to_macaulay2),
    "tikz": _exporter(graph_to_tikz),
}
