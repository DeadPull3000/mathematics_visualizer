"""
Certificates: short proofs of yes/no invariants
===============================================
A program that answers "planar: no" asks to be believed. A certificate lets a
reader check the answer by hand, or with a few lines of code that share nothing
with the algorithm that found it: a Kuratowski subgraph proves a graph
non-planar, an odd cycle proves it not bipartite.

:func:`graph_certificates` finds a witness for every yes/no invariant of a
graph, and :func:`check` verifies one from its definition, without networkx's
algorithms. Every certificate returned here has passed that check.
"""

from __future__ import annotations

import itertools
from collections import Counter, deque
from dataclasses import dataclass
from typing import Any, Literal

import networkx as nx

from mathcore.graph.families import MAX_CHORDAL_EDGES
from mathcore.graph.summary import DEFAULT_PLANARITY_EDGE_LIMIT
from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, timed

Claim = Literal["connected", "acyclic", "bipartite", "eulerian", "regular", "chordal", "planar"]
Kind = Literal[
    "spanning_tree", "separation", "leaf_order", "cycle", "two_colouring", "odd_cycle", "euler_circuit", "odd_vertex",
    "degree", "unequal_degrees", "elimination_order", "chordless_cycle", "rotation_system", "kuratowski_subdivision",
    "no_vertices",
]


@dataclass(frozen=True, slots=True)
class Certificate:
    claim: Claim
    holds: bool
    kind: Kind
    witness: dict[str, Any]
    """What proves the answer; its keys depend on ``kind``."""
    explanation: str
    """Why the witness proves it, in one or two sentences."""


# --------------------------------------------------------------------------------------------
# Finding witnesses
# --------------------------------------------------------------------------------------------


def _path_up(parent: dict, v: Any) -> list:
    path = [v]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    return path


def _tree_cycle(parent: dict, u: Any, v: Any) -> list:
    """The cycle that the non-tree edge uv closes in a BFS forest."""
    up, vp = _path_up(parent, u), _path_up(parent, v)
    on_up = {x: i for i, x in enumerate(up)}
    j = next(i for i, x in enumerate(vp) if x in on_up)
    return up[: on_up[vp[j]] + 1] + vp[:j][::-1]


def _connected(G: nx.Graph) -> Certificate:
    root = next(iter(G))
    tree = list(nx.bfs_edges(G, root))
    if len(tree) == len(G) - 1:
        return Certificate("connected", True, "spanning_tree", {"edges": [list(e) for e in tree]},
                           "These edges join every vertex to the first without a cycle, so any two vertices are linked.")
    part = [root, *(v for _, v in tree)]
    return Certificate("connected", False, "separation", {"vertices": part},
                       "No edge leaves this set of vertices, and it is not the whole graph.")


def _bfs_forest(G: nx.Graph) -> tuple[dict, dict]:
    parent: dict = {}
    level: dict = {}
    for root in G:
        if root in parent:
            continue
        parent[root], level[root] = None, 0
        queue = deque([root])
        while queue:
            v = queue.popleft()
            for w in G[v]:
                if w not in parent:
                    parent[w], level[w] = v, level[v] + 1
                    queue.append(w)
    return parent, level


def _acyclic(G: nx.Graph, parent: dict) -> Certificate:
    for u, v in G.edges():
        if parent[u] != v and parent[v] != u:
            return Certificate("acyclic", False, "cycle", {"cycle": _tree_cycle(parent, u, v)}, "This is a cycle.")
    order = list(reversed(parent))  # BFS order reversed: each vertex comes before its parent
    return Certificate("acyclic", True, "leaf_order", {"order": order},
                       "Removing vertices in this order, each has at most one neighbour left when its turn comes. The "
                       "first vertex of a cycle to go would have two.")


def _bipartite(G: nx.Graph, parent: dict, level: dict) -> Certificate:
    for u, v in G.edges():
        if (level[u] - level[v]) % 2 == 0:
            return Certificate("bipartite", False, "odd_cycle", {"cycle": _tree_cycle(parent, u, v)},
                               "A cycle of odd length cannot be coloured with two alternating colours.")
    sides = [[v for v in G if level[v] % 2 == s] for s in (0, 1)]
    return Certificate("bipartite", True, "two_colouring", {"first": sides[0], "second": sides[1]},
                       "Every edge joins the first set to the second.")


def _eulerian(G: nx.Graph, connected: Certificate) -> Certificate:
    odd = [v for v, d in G.degree() if d % 2]
    if odd:
        return Certificate("eulerian", False, "odd_vertex", {"vertex": odd[0], "neighbours": list(G[odd[0]])},
                           "This vertex has an odd number of edges, but a closed walk leaves a vertex as often as it "
                           "enters it.")
    if not connected.holds:
        return Certificate("eulerian", False, "separation", connected.witness,
                           "No edge leaves this set of vertices, so no walk visits every vertex.")
    walk = [u for u, _ in nx.eulerian_circuit(G)] if G.number_of_edges() else []
    return Certificate("eulerian", True, "euler_circuit", {"walk": walk},
                       "Walking these vertices in order and back to the first uses every edge exactly once.")


def _regular(G: nx.Graph) -> Certificate:
    degrees = dict(G.degree())
    first = next(iter(G))
    other = next((v for v in G if degrees[v] != degrees[first]), None)
    if other is None:
        return Certificate("regular", True, "degree", {"degree": degrees[first]},
                           "Every vertex has this many neighbours.")
    return Certificate("regular", False, "unequal_degrees",
                       {"vertices": [first, other], "degrees": [degrees[first], degrees[other]]},
                       "These two vertices have different numbers of neighbours.")


def _chordless_cycle(G: nx.Graph) -> list:
    """An induced cycle of length at least 4 of a graph that is not chordal."""
    for v in G:
        near = list(G[v])
        for a, b in itertools.combinations(near, 2):
            if G.has_edge(a, b):
                continue
            # A shortest a-b path avoiding v and v's other neighbours closes a chordless cycle through v.
            blocked = (set(near) | {v}) - {a, b}
            view = nx.restricted_view(G, blocked, [])
            try:
                return [v, *nx.shortest_path(view, a, b)]
            except nx.NetworkXNoPath:
                continue
    raise AssertionError("a graph without a chordless cycle is chordal")


def _chordal(G: nx.Graph) -> Certificate:
    # Maximum cardinality search: its reverse order is a perfect elimination order exactly when G is chordal
    # (Tarjan and Yannakakis 1984).
    weight = dict.fromkeys(G, 0)
    buckets: list[dict] = [dict.fromkeys(G)]
    order = []
    top = 0
    while weight:
        while not buckets[top]:
            top -= 1
        v = next(iter(buckets[top]))
        del buckets[top][v], weight[v]
        order.append(v)
        for w in G[v]:
            if w in weight:
                del buckets[weight[w]][w]
                weight[w] += 1
                if weight[w] == len(buckets):
                    buckets.append({})
                buckets[weight[w]][w] = None
        top = min(top + 1, len(buckets) - 1)
    order.reverse()
    found = Certificate("chordal", True, "elimination_order", {"order": order},
                        "Removing vertices in this order, the remaining neighbours of each are all joined to each other. "
                        "The first vertex of a cycle to go therefore leaves a chord behind.")
    if check(G, found):
        return found
    return Certificate("chordal", False, "chordless_cycle", {"cycle": _chordless_cycle(G)},
                       "This cycle has at least four vertices and no edge between two that are not consecutive.")


def _kuratowski_edges(G: nx.Graph) -> nx.Graph:
    """
    A minimal non-planar subgraph, which by Kuratowski's theorem is a subdivision of K5 or K3,3. Its edges are found
    one at a time, each by a binary search over the edges that may still be needed: k log |E| planarity tests for k
    edges, where dropping edges one by one (networkx's counterexample) takes |E|.
    """
    needed: list = []
    candidates = list(G.edges())

    def planar_with(count: int) -> bool:
        return nx.check_planarity(nx.Graph(needed + candidates[:count]))[0]

    while planar_with(0):
        low, high = 0, len(candidates)  # planar with `low` candidates, not planar with `high`
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if planar_with(middle) else (low, middle)
        needed.append(candidates[high - 1])
        del candidates[high - 1:]
    return nx.Graph(needed)


def _planar(G: nx.Graph) -> Certificate:
    planar, evidence = nx.check_planarity(G)
    if planar:
        rotation = [[v, list(evidence.neighbors_cw_order(v)) if len(G[v]) else []] for v in G]
        return Certificate("planar", True, "rotation_system", {"clockwise_neighbours": rotation},
                           "Drawing the edges around each vertex in this order gives V - E + F = 1 + C, which is Euler's "
                           "formula for a drawing in the plane.")
    evidence = _kuratowski_edges(G)
    ends = [v for v, d in evidence.degree() if d >= 3]
    kind = "K5" if len(ends) == 5 else "K3,3"
    return Certificate("planar", False, "kuratowski_subdivision",
                       {"minor": kind, "branch_vertices": ends, "edges": [list(e) for e in evidence.edges()]},
                       f"These edges form {kind} with some edges replaced by paths. {kind} cannot be drawn in the plane "
                       "without crossings, so neither can a graph that contains it (Kuratowski's theorem).")


# --------------------------------------------------------------------------------------------
# Checking them, from the definitions
# --------------------------------------------------------------------------------------------


def _is_cycle(G: nx.Graph, cycle: list) -> bool:
    return (
        len(cycle) >= 3
        and len(set(cycle)) == len(cycle)
        and all(G.has_edge(cycle[i - 1], cycle[i]) for i in range(len(cycle)))
    )


def _is_order(G: nx.Graph, order: list) -> bool:
    return len(order) == len(G) and set(order) == set(G)


def _spans(G: nx.Graph, edges: list) -> bool:
    if len(edges) != len(G) - 1 or not all(G.has_edge(u, v) for u, v in edges):
        return False
    root = {v: v for v in G}

    def find(v: Any) -> Any:
        while root[v] != v:
            v = root[v]
        return v

    for u, v in edges:
        a, b = find(u), find(v)
        if a == b:
            return False
        root[a] = b
    return True


def _separates(G: nx.Graph, vertices: list) -> bool:
    part = set(vertices)
    return 0 < len(part) < len(G) and part <= set(G) and all(w in part for v in part for w in G[v])


def _is_rotation_system(G: nx.Graph, rotation: list) -> bool:
    around = {v: list(order) for v, order in rotation}
    if set(around) != set(G) or any(Counter(around[v]) != Counter(list(G[v])) for v in G):
        return False
    after = {v: {w: order[(i + 1) % len(order)] for i, w in enumerate(order)} for v, order in around.items()}
    unseen = {(u, v) for u in G for v in G[u]}
    faces = 0
    while unseen:  # walk along each face boundary once
        start = u, v = unseen.pop()
        while (step := (v, after[v][u])) != start:
            unseen.discard(step)
            u, v = step
        faces += 1
    # Each component with edges traces its own outer face, and an isolated vertex traces none. A component is drawn in
    # the plane when V - E + F = 2, and that is the largest value possible, so the sum over components decides.
    components = 0
    left = set(G)
    while left:
        stack = [left.pop()]
        components += 1
        if not G[stack[0]]:
            faces += 1
        while stack:
            new = left.intersection(G[stack.pop()])
            left -= new
            stack.extend(new)
    return len(G) - G.number_of_edges() + faces == 2 * components


def _is_kuratowski(G: nx.Graph, witness: dict[str, Any]) -> bool:
    neighbours: dict[Any, set] = {}
    for u, v in witness["edges"]:
        if not G.has_edge(u, v):
            return False
        neighbours.setdefault(u, set()).add(v)
        neighbours.setdefault(v, set()).add(u)
    branch = set(witness["branch_vertices"])
    if any(len(adjacent) != 2 for v, adjacent in neighbours.items() if v not in branch) or not branch <= set(neighbours):
        return False
    joined: dict[Any, list] = {}
    used = set(branch)
    for b in branch:  # follow each path from a branch vertex to the next one
        joined[b] = []
        for step in neighbours[b]:
            previous, here = b, step
            while here not in branch:
                used.add(here)
                previous, here = here, next(w for w in neighbours[here] if w != previous)
            joined[b].append(here)
    if used != set(neighbours) or any(b in ends or len(set(ends)) != len(ends) for b, ends in joined.items()):
        return False
    if witness["minor"] == "K5":
        return len(branch) == 5 and all(len(ends) == 4 for ends in joined.values())
    side = set(joined[next(iter(branch))])
    return (
        len(branch) == 6
        and len(side) == 3
        and all(set(ends) == (branch - side if b in side else side) for b, ends in joined.items())
    )


def check(G: nx.Graph, certificate: Certificate) -> bool:
    """Whether the witness proves the claim for G. Uses only adjacency and counting, and trusts nothing it is given."""
    w = certificate.witness
    match certificate.kind:
        case "no_vertices":
            return len(G) == 0
        case "spanning_tree":
            return _spans(G, w["edges"])
        case "separation":
            return _separates(G, w["vertices"])
        case "cycle":
            return _is_cycle(G, w["cycle"])
        case "odd_cycle":
            return len(w["cycle"]) % 2 == 1 and _is_cycle(G, w["cycle"])
        case "leaf_order":
            place = {v: i for i, v in enumerate(w["order"])}
            return _is_order(G, w["order"]) and all(sum(place[x] > place[v] for x in G[v]) <= 1 for v in G)
        case "two_colouring":
            first, second = set(w["first"]), set(w["second"])
            return not first & second and first | second == set(G) and all((u in first) != (v in first) for u, v in G.edges())
        case "euler_circuit":
            walk = w["walk"]
            steps = Counter(frozenset((walk[i - 1], walk[i])) for i in range(len(walk)))
            edges = Counter(frozenset(e) for e in G.edges())
            return steps == edges and (set(walk) == set(G) or (len(G) == 1 and not walk))
        case "odd_vertex":
            return set(w["neighbours"]) == set(G[w["vertex"]]) and len(w["neighbours"]) % 2 == 1
        case "degree":
            return all(len(G[v]) == w["degree"] for v in G)
        case "unequal_degrees":
            degrees = [len(G[v]) for v in w["vertices"]]
            return degrees == w["degrees"] and degrees[0] != degrees[1]
        case "elimination_order":
            place = {v: i for i, v in enumerate(w["order"])}
            if not _is_order(G, w["order"]):
                return False
            for v in G:
                later = sorted((x for x in G[v] if place[x] > place[v]), key=place.__getitem__)
                # Enough to compare with the first: it is then responsible for the rest (Golumbic, ch. 4).
                if later and not all(G.has_edge(later[0], x) for x in later[1:]):
                    return False
            return True
        case "chordless_cycle":
            cycle = w["cycle"]
            n = len(cycle)
            return n >= 4 and _is_cycle(G, cycle) and not any(
                G.has_edge(cycle[i], cycle[j]) for i in range(n) for j in range(i + 2, n) if (i, j) != (0, n - 1)
            )
        case "rotation_system":
            return _is_rotation_system(G, w["clockwise_neighbours"])
        case "kuratowski_subdivision":
            return _is_kuratowski(G, w)


# --------------------------------------------------------------------------------------------


@timed
def graph_certificates(G: nx.Graph) -> Result[list[Certificate]]:
    """
    A checked certificate for each yes/no invariant of G: connected, acyclic,
    bipartite, Eulerian, regular, chordal and planar. PARTIAL without the
    chordality or planarity certificate of a graph over their edge limits.
    """
    provenance = Provenance(
        "Witnesses by breadth-first search, Hierholzer's algorithm, maximum cardinality search and the planarity test, "
        "with a binary search for Kuratowski subgraphs (networkx); each is then verified from the definition by separate code",
        Exactness.EXACT,
        complexity="O(|V| |E|), and up to O(|V|^2 |E|) for a chordless cycle",
        libraries=libraries("networkx"),
    )
    if len(G) == 0:
        claims: tuple[Claim, ...] = ("connected", "acyclic", "bipartite", "eulerian", "regular", "chordal")
        note = "A graph with no vertices: these answers are conventions."
        value = [Certificate(c, False, "no_vertices", {}, "By convention for the graph with no vertices.") for c in claims]
        return Result(value, provenance, note=note)

    parent, level = _bfs_forest(G)
    connected = _connected(G)
    found = [connected, _acyclic(G, parent), _bipartite(G, parent, level), _eulerian(G, connected), _regular(G)]
    missing = []
    if G.number_of_edges() <= MAX_CHORDAL_EDGES:
        found.append(_chordal(G))
    else:
        missing.append(f"chordality (more than {MAX_CHORDAL_EDGES:,} edges)")
    if G.number_of_edges() <= DEFAULT_PLANARITY_EDGE_LIMIT:
        found.append(_planar(G))
    else:
        missing.append(f"planarity (more than {DEFAULT_PLANARITY_EDGE_LIMIT:,} edges)")
    for certificate in found:
        if not check(G, certificate):
            raise AssertionError(f"The certificate for {certificate.claim!r} does not hold: {certificate}")
    if missing:
        return Result(found, provenance, Status.PARTIAL, "No certificate for " + " or ".join(missing) + ".")
    return Result(found, provenance)
