"""
Graph families and structural predicates
========================================
Evaluates graph-theoretic properties and classifies graphs into standard
mathematical families (trees, bipartite, Eulerian, regular, chordal, etc.).
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, timed

# Chordality (maximum cardinality search) is skipped above this many edges.
MAX_CHORDAL_EDGES = 1_500
# Diameter, radius and girth run a BFS from every vertex: O(|V| |E|).
MAX_METRIC_NODES = 1_000


@timed
def classify_graph(G: nx.Graph) -> Result[dict[str, Any]]:
    """
    Structural predicates (tree, forest, bipartite, Eulerian, regular, chordal),
    girth, diameter, radius, clustering, and a family label.

    Every predicate is decided exactly. Clustering and transitivity are rounded
    to 4 decimals. A predicate that is too expensive for the graph is None, and
    the status is PARTIAL.
    """
    n = G.number_of_nodes()
    m = G.number_of_edges()
    provenance = Provenance(
        "networkx predicates (is_tree, is_forest, is_bipartite, is_eulerian, is_chordal by maximum cardinality "
        "search); girth by BFS from every vertex; diameter and radius from all eccentricities; average clustering "
        "and transitivity by triangle counting",
        Exactness.EXACT,
        complexity="O(|V| |E|)",
        error_bound=5e-5,  # clustering and transitivity are rounded to 4 decimals
        libraries=libraries("networkx"),
    )

    if n == 0:
        return Result({
            "family_name": "Null Graph",
            "is_tree": False,
            "is_forest": False,
            "is_bipartite": False,
            "is_eulerian": False,
            "is_regular": False,
            "regular_degree": None,
            "is_chordal": False,
            "girth": None,
            "diameter": None,
            "radius": None,
            "clustering_coefficient": 0.0,
            "transitivity": 0.0,
        }, provenance)

    is_connected = nx.is_connected(G) if n > 0 else False
    is_tree = nx.is_tree(G) if n > 0 else False
    is_forest = nx.is_forest(G) if n > 0 else False
    is_bipartite = nx.is_bipartite(G) if n > 0 else False
    is_eulerian = nx.is_eulerian(G) if n > 0 and is_connected else False

    # Regularity check
    degrees = [d for _, d in G.degree()]
    is_regular = len(set(degrees)) == 1 if n > 0 else False
    regular_degree = degrees[0] if is_regular else None

    skipped: list[str] = []

    # Chordal check (skipped for very large graphs)
    is_chordal = nx.is_chordal(G) if m <= MAX_CHORDAL_EDGES else None
    if is_chordal is None:
        skipped.append(f"chordality (more than {MAX_CHORDAL_EDGES:,} edges)")

    # Metric properties (diameter and radius for connected graphs)
    diameter = None
    radius = None
    if is_connected and n <= MAX_METRIC_NODES:
        diameter = int(nx.diameter(G))
        radius = int(nx.radius(G))

    # Girth (length of a shortest cycle). The minimum length over a cycle *basis* is not the girth
    # in general, so use the exact BFS-based algorithm. None for acyclic graphs.
    girth = None
    if n <= MAX_METRIC_NODES:
        g = nx.girth(G)
        girth = None if g == float("inf") else int(g)
    else:
        skipped.append(f"diameter, radius and girth (more than {MAX_METRIC_NODES:,} vertices)")

    # Transitivity and average clustering
    clustering_coeff = round(float(nx.average_clustering(G)), 4)
    transitivity_val = round(float(nx.transitivity(G)), 4)

    # Family identification label
    if is_tree:
        family = "Tree"
    elif is_forest:
        family = "Forest (Acyclic)"
    elif is_regular and regular_degree == 2 and is_connected:
        family = f"Cycle Graph C_{n}"
    elif is_regular and regular_degree == n - 1:
        family = f"Complete Graph K_{n}"
    elif is_bipartite:
        family = "Bipartite Graph"
    elif is_eulerian:
        family = "Eulerian Graph"
    else:
        family = "General Graph"

    value = {
        "family_name": family,
        "is_tree": is_tree,
        "is_forest": is_forest,
        "is_bipartite": is_bipartite,
        "is_eulerian": is_eulerian,
        "is_regular": is_regular,
        "regular_degree": regular_degree,
        "is_chordal": is_chordal,
        "girth": girth,
        "diameter": diameter,
        "radius": radius,
        "clustering_coefficient": clustering_coeff,
        "transitivity": transitivity_val,
    }
    if skipped:
        return Result(value, provenance, Status.PARTIAL, "Not computed: " + "; ".join(skipped) + ".")
    return Result(value, provenance)
