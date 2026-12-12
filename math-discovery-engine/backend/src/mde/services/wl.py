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

import networkx as nx

# VF2++ is fast in practice but exponential in the worst case; above this size we do not attempt it.
MAX_EXACT_ISOMORPHISM_NODES = 150


def exact_isomorphism(G1: nx.Graph, G2: nx.Graph, wl_indistinguishable: bool) -> tuple[bool | None, str]:
    """
    Decide isomorphism exactly. Returns (verdict, method). The verdict is None
    when the graphs are too large to check exactly.
    """
    if not wl_indistinguishable:
        return False, "1-WL colour histograms differ, which certifies the graphs are non-isomorphic."
    if G1.number_of_nodes() != G2.number_of_nodes() or G1.number_of_edges() != G2.number_of_edges():
        return False, "Vertex or edge counts differ."
    if max(G1.number_of_nodes(), G2.number_of_nodes()) > MAX_EXACT_ISOMORPHISM_NODES:
        return None, (
            f"Exact check skipped: graphs exceed {MAX_EXACT_ISOMORPHISM_NODES} vertices. "
            "1-WL indistinguishability alone does not imply isomorphism."
        )
    verdict = bool(nx.vf2pp_is_isomorphic(G1, G2))
    if verdict:
        return True, "Exact VF2++ search found an explicit vertex bijection preserving all edges."
    return False, (
        "Exact VF2++ search proved no isomorphism exists, even though 1-WL could not distinguish the graphs."
    )


def compute_wl_test(G1: nx.Graph, G2: nx.Graph) -> tuple[list, list, bool]:
    """
    Run joint 1-WL colour refinement on G1 and G2.

    Returns (colour steps for G1, colour steps for G2, wl_indistinguishable).
    The final flag is True when refinement stabilised without separating the
    graphs. That is evidence, not proof, of isomorphism: see exact_isomorphism().
    """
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
