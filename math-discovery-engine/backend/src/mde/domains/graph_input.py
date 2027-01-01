"""Reading a graph from the engine's input notations, shared by the graph-based domains."""

from __future__ import annotations

from collections.abc import Callable

import networkx as nx

from mathcore.graph.parsing import parse_edge_list, parse_formula, parse_json

PARSERS: dict[str, Callable[[str], nx.Graph]] = {
    "edge_list": parse_edge_list,
    "formula": parse_formula,
    "json": parse_json,
}


def parse_graph(input_type: str, raw_data: str) -> nx.Graph:
    """Parse with the named notation. Raises ValueError for unreadable input."""
    parser = PARSERS.get(input_type)
    if parser is None:
        raise ValueError(f"Unknown input_type: {input_type}")
    return parser(raw_data)


def parse_formula_or_edges(text: str) -> nx.Graph:
    """Formula notation first (K_5, C_6, ...), then edge list. Raises ValueError with both reasons."""
    try:
        return parse_formula(text)
    except ValueError as formula_error:
        try:
            return parse_edge_list(text)
        except ValueError as edge_error:
            raise ValueError(
                f"Could not read {text.strip()[:60]!r} as a graph formula ({formula_error}) "
                f"or as an edge list ({edge_error})."
            ) from None


def sorted_nodes(graph: nx.Graph) -> list[int | str]:
    """Integers first in numeric order, then everything else by its text."""
    return sorted(graph.nodes(), key=lambda node: (0, node) if isinstance(node, int) else (1, str(node)))
