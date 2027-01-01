"""
1-Weisfeiler-Lehman Colour Refinement & Exact Isomorphism
=========================================================
1-WL is a *one-sided* test. If the colour histograms ever differ, the graphs
are certainly non-isomorphic. If refinement stabilises with equal histograms,
the graphs are merely **WL-indistinguishable**: that does NOT imply
isomorphism. C_6 and C_3 + C_3 are the smallest counterexample, since both are
2-regular. Every regular graph pair of equal size and degree is
indistinguishable to 1-WL.

``exact_isomorphism`` settles the question separately with VF2++.
"""

from __future__ import annotations

import hashlib
from typing import Any, NamedTuple

import networkx as nx

from mathcore.provenance import Exactness, Provenance, Result, libraries, skipped, timed

# VF2++ is fast in practice but exponential in the worst case; above this size we do not attempt it.
MAX_EXACT_ISOMORPHISM_NODES = 150


class WLRefinement(NamedTuple):
    """Colour classes of each graph after every round of joint 1-WL refinement."""

    steps1: list[dict[Any, int]]
    steps2: list[dict[Any, int]]
    indistinguishable: bool
    """True when refinement stabilised without separating the graphs: evidence, not proof, of isomorphism."""


class IsomorphismVerdict(NamedTuple):
    isomorphic: bool
    reason: str
    mapping: dict[Any, Any] | None = None
    """For isomorphic graphs, a vertex bijection G1 -> G2 preserving every edge: a checkable certificate."""


@timed
def exact_isomorphism(G1: nx.Graph, G2: nx.Graph, wl_indistinguishable: bool) -> Result[IsomorphismVerdict]:
    """
    Decide isomorphism exactly. ``wl_indistinguishable`` is the outcome of
    compute_wl_test: when 1-WL already separated the graphs, they are certainly
    not isomorphic. Returns a SKIPPED result for graphs above
    MAX_EXACT_ISOMORPHISM_NODES vertices.
    """
    provenance = Provenance(
        "Vertex and edge counts, then the 1-WL verdict, then exact VF2++ search (networkx.vf2pp_isomorphism)",
        Exactness.EXACT,
        complexity="exponential in the worst case; fast on most graphs",
        libraries=libraries("networkx"),
    )
    if not wl_indistinguishable:
        reason = "1-WL colour histograms differ, which certifies the graphs are non-isomorphic."
        return Result(IsomorphismVerdict(False, reason), provenance)
    if G1.number_of_nodes() != G2.number_of_nodes() or G1.number_of_edges() != G2.number_of_edges():
        return Result(IsomorphismVerdict(False, "Vertex or edge counts differ."), provenance)
    if max(G1.number_of_nodes(), G2.number_of_nodes()) > MAX_EXACT_ISOMORPHISM_NODES:
        return skipped(
            provenance,
            f"Exact check skipped: graphs exceed {MAX_EXACT_ISOMORPHISM_NODES} vertices. "
            "1-WL indistinguishability alone does not imply isomorphism.",
        )
    mapping = nx.vf2pp_isomorphism(G1, G2)
    if mapping is not None:
        reason = "Exact VF2++ search found an explicit vertex bijection preserving all edges."
        return Result(IsomorphismVerdict(True, reason, dict(mapping)), provenance)
    reason = "Exact VF2++ search proved no isomorphism exists, even though 1-WL could not distinguish the graphs."
    return Result(IsomorphismVerdict(False, reason), provenance)


@timed
def compute_wl_test(G1: nx.Graph, G2: nx.Graph) -> Result[WLRefinement]:
    """
    Run joint 1-WL colour refinement on G1 and G2.

    The colours are integers shared by both graphs, so equal colours mean equal
    refinement histories. Refinement stops when the histograms differ (the
    graphs are certainly non-isomorphic) or the colouring of G1 is stable.
    """
    provenance = Provenance(
        "Joint 1-Weisfeiler-Lehman colour refinement; a vertex's new colour is the SHA-256 of its colour and the "
        "sorted multiset of its neighbours' colours",
        Exactness.EXACT,
        complexity="O((n + m) log n) per round, at most n rounds",
        libraries=libraries("networkx"),
    )
    return Result(WLRefinement(*_refine(G1, G2)), provenance)


def _refine(G1: nx.Graph, G2: nx.Graph) -> tuple[list, list, bool]:
    color_map_1 = {n: "1" for n in G1.nodes()}
    color_map_2 = {n: "1" for n in G2.nodes()}
    
    hash_to_int: dict[str, int] = {}
    
    def get_int_for_hash(h_str):
        if h_str not in hash_to_int:
            hash_to_int[h_str] = len(hash_to_int)
        return hash_to_int[h_str]

    # Step 0 colors
    step0_c1 = {n: get_int_for_hash(c) for n, c in color_map_1.items()}
    step0_c2 = {n: get_int_for_hash(c) for n, c in color_map_2.items()}
    steps1 = [step0_c1]
    steps2 = [step0_c2]
    
    # Check step 0 histogram
    hist1: dict[str, int] = {}
    for c in step0_c1.values():
        hist1[c] = hist1.get(c, 0) + 1
    hist2: dict[str, int] = {}
    for c in step0_c2.values():
        hist2[c] = hist2.get(c, 0) + 1
        
    if hist1 != hist2:
        return steps1, steps2, False
        
    max_nodes = max(len(G1), len(G2))
    if max_nodes == 0:
        return steps1, steps2, True
        
    for _ in range(max_nodes):
        new_color_map_1 = {}
        for n in G1.nodes():
            neighbor_colors = sorted([color_map_1[nbr] for nbr in G1.neighbors(n)])
            sig = f"{color_map_1[n]}_{','.join(neighbor_colors)}"
            h = hashlib.sha256(sig.encode('utf-8')).hexdigest()
            new_color_map_1[n] = h
            
        new_color_map_2 = {}
        for n in G2.nodes():
            neighbor_colors = sorted([color_map_2[nbr] for nbr in G2.neighbors(n)])
            sig = f"{color_map_2[n]}_{','.join(neighbor_colors)}"
            h = hashlib.sha256(sig.encode('utf-8')).hexdigest()
            new_color_map_2[n] = h
            
        # Record integer colors for this step
        step_c1 = {n: get_int_for_hash(c) for n, c in new_color_map_1.items()}
        step_c2 = {n: get_int_for_hash(c) for n, c in new_color_map_2.items()}
        
        steps1.append(step_c1)
        steps2.append(step_c2)
        
        # Check histograms
        hist1 = {}
        for c in step_c1.values():
            hist1[c] = hist1.get(c, 0) + 1
        hist2 = {}
        for c in step_c2.values():
            hist2[c] = hist2.get(c, 0) + 1
            
        if hist1 != hist2:
            return steps1, steps2, False
            
        # Check for stabilization
        num_unique_prev = len(set(steps1[-2].values()))
        num_unique_curr = len(set(steps1[-1].values()))
        
        if num_unique_curr == num_unique_prev:
            break
            
        color_map_1 = new_color_map_1
        color_map_2 = new_color_map_2

    return steps1, steps2, True
