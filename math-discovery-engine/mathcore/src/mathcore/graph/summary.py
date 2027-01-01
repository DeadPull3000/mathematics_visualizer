"""
Graph summary
=============
Size, density, connectivity and planarity of a graph.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, timed

# Planarity testing (Boyer-Myrvold) is linear, but it runs on every graph the engine sees.
DEFAULT_PLANARITY_EDGE_LIMIT = 1_000


@timed
def graph_summary(G: nx.Graph, planarity_edge_limit: int = DEFAULT_PLANARITY_EDGE_LIMIT) -> Result[dict[str, Any]]:
    """
    Vertex and edge counts, density, connectivity, number of components and
    planarity. Planarity is ``None`` (and the status PARTIAL) for graphs with
    more than ``planarity_edge_limit`` edges.
    """
    n = G.number_of_nodes()
    m = G.number_of_edges()
    planar: bool | None = None
    status, note = Status.OK, ""
    if m <= planarity_edge_limit:
        planar, _certificate = nx.check_planarity(G)
    else:
        status = Status.PARTIAL
        note = f"Planarity check skipped: |E| = {m} > {planarity_edge_limit} limit."

    value = {
        "num_nodes": n,
        "num_edges": m,
        "density": round(nx.density(G), 6),
        "is_connected": nx.is_connected(G) if n > 0 else False,
        "num_connected_components": nx.number_connected_components(G) if n > 0 else 0,
        "is_planar": planar,
    }
    provenance = Provenance(
        algorithm="Counts; density 2|E| / (|V|(|V| - 1)); connected components by BFS; planarity by Boyer-Myrvold "
        "(networkx.check_planarity)",
        exactness=Exactness.EXACT,
        complexity="O(|V| + |E|)",
        error_bound=5e-7,  # density is rounded to 6 decimals
        libraries=libraries("networkx"),
    )
    return Result(value, provenance, status, note)
