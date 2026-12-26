"""
Topology orchestration
======================
Combines the mathcore graph invariants into the topology response models,
and generates the Python export of a graph.
"""

from __future__ import annotations

import logging
from typing import Any

import networkx as nx

from mathcore.frontiers.ihara import compute_ihara_zeta
from mathcore.frontiers.ricci import compute_ollivier_ricci
from mathcore.graph.families import classify_graph
from mathcore.graph.homology import compute_simplicial_homology
from mathcore.graph.saliency import METHOD as SALIENCY_METHOD
from mathcore.graph.saliency import compute_structural_saliency
from mathcore.graph.spectral import compute_spectral_topology
from mathcore.graph.summary import graph_summary
from mathcore.provenance import Result
from mde.models.topology import GraphMetadata, TopologyMetadata

log = logging.getLogger("math-engine.services.topology")

# The frontier invariants are dense and super-linear; they are only attached to small graphs here.
IHARA_MAX_NODES = 60
RICCI_MAX_EDGES = 200
# Homology status as reported by the API
_HOMOLOGY_STATUS = {"ok": "computed", "partial": "computed", "skipped": "skipped"}


def compute_metadata(
    graph: nx.Graph, planarity_limit: int = 1000, results: dict[str, Result[Any]] | None = None
) -> GraphMetadata:
    """Size, density, connectivity and planarity of a validated graph. ``results`` collects the provenance."""
    summary = graph_summary(graph, planarity_edge_limit=planarity_limit)
    if results is not None:
        results["metadata"] = summary
    if summary.note:
        log.info(summary.note)
    return GraphMetadata(**summary.unwrap())


def _homology(graph: nx.Graph, results: dict[str, Result[Any]]) -> dict:
    """Homology fields of the topology response. A failure is reported as such, never as Betti numbers."""
    try:
        result = compute_simplicial_homology(graph)
    except Exception:  # noqa: BLE001 - report, never guess
        log.exception("Simplicial homology computation failed")
        return {
            "betti_numbers": None,
            "torsion": None,
            "triangles": [],
            "h1_generators": [],
            "homology_status": "failed",
            "homology_note": "Exact homology computation failed for this graph.",
        }
    results["homology"] = result
    value = result.value or {"betti_numbers": None, "torsion": None, "triangles": [], "h1_generators": []}
    return {**value, "homology_status": _HOMOLOGY_STATUS[result.status], "homology_note": result.note}


def compute_full_topology(graph: nx.Graph, results: dict[str, Result[Any]] | None = None) -> TopologyMetadata:
    """
    Compute Combinatorial Laplacian eigenvalues, Normalized Laplacian, Cheeger bounds,
    Heat Kernel Signatures, Betti numbers, triangles, H1 cycle generators and structural saliency,
    plus the Ihara zeta function and Ollivier-Ricci curvature for small graphs. ``results`` collects
    the underlying mathcore results, whose provenance the caller reports.
    """
    results = {} if results is None else results
    results["spectrum"] = spectrum = compute_spectral_topology(graph)
    spec = spectrum.unwrap()
    homology = _homology(graph, results)
    results["saliency_scores"] = saliency = compute_structural_saliency(graph)
    results["graph_family"] = family = classify_graph(graph)
    family_classification = family.unwrap()

    # Phase 6: Mathematical Frontiers (Ihara Zeta & Ollivier-Ricci Curvature)
    ihara_data = None
    ricci_data = None
    try:
        if graph.number_of_nodes() <= IHARA_MAX_NODES:
            results["ihara_zeta"] = ihara = compute_ihara_zeta(graph)
            ihara_data = ihara.value
    except Exception as e:
        log.warning(f"Ihara zeta calculation skipped: {e}")

    try:
        if graph.number_of_edges() <= RICCI_MAX_EDGES:
            results["ricci_curvature"] = ricci = compute_ollivier_ricci(graph)
            ricci_data = ricci.value
    except Exception as e:
        log.warning(f"Ricci curvature calculation skipped: {e}")

    return TopologyMetadata(
        laplacian_eigenvalues=spec["laplacian_eigenvalues"],
        fiedler_vector=spec["fiedler_vector"],
        algebraic_connectivity=spec["algebraic_connectivity"],
        betti_numbers=homology["betti_numbers"],
        torsion=homology["torsion"],
        homology_status=homology["homology_status"],
        homology_note=homology["homology_note"],
        saliency_scores=saliency.unwrap(),
        saliency_method=SALIENCY_METHOD,
        saliency_note=saliency.note,
        normalized_eigenvalues=spec["normalized_eigenvalues"],
        spectral_gap=spec["spectral_gap"],
        cheeger_bounds=spec["cheeger_bounds"],
        heat_kernel_signatures=spec["heat_kernel_signatures"],
        h1_generators=homology["h1_generators"],
        triangles=homology["triangles"],
        graph_family=family_classification,
        ihara_zeta=ihara_data,
        ricci_curvature=ricci_data,
    )


def generate_python_export(graph: nx.Graph) -> str:
    """
    Generate standalone Python script reproducing the parsed graph state
    and spectral Laplacian analysis.
    """
    nodes_repr = repr(list(graph.nodes()))
    edges_repr = repr(list(graph.edges()))

    return f'''import networkx as nx
import numpy as np
import scipy.linalg as la

# Generated by Visual Mathematical Discovery Engine
G = nx.Graph()
G.add_nodes_from({nodes_repr})
G.add_edges_from({edges_repr})

# Compute Laplacian
L = nx.laplacian_matrix(G).todense()
eigenvalues = la.eigvalsh(L)
print(f"Algebraic Connectivity: {{eigenvalues[1]:.4f}}")
'''
