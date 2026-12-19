"""
Graph polynomials
=================
Exact integer polynomials of a graph:

- the characteristic polynomial det(xI - A) of the adjacency matrix,
- the Laplacian characteristic polynomial det(xI - L),
- the number of spanning trees, read off the Laplacian polynomial
  (Kirchhoff's matrix-tree theorem),
- the chromatic polynomial P(G, x), the number of proper colourings with x
  colours, and the chromatic number.

All arithmetic is over the integers, so every coefficient is the true value.
Coefficients and the tree count can exceed 2^53, so they are returned as
decimal strings.

The chromatic polynomial is #P-hard in general. It is computed block by
block: P(G) is the product of P over connected components, and for a
connected graph P(G) = prod P(B) / x^(b - 1) over its b blocks (maximal
2-connected pieces), because blocks meet in single cut vertices. Bridges,
cycles and cliques have closed forms; any other block is counted exactly by
a dynamic programme over vertex subsets, which is exponential in the size
of the block and limited to ``MAX_CHROMATIC_BLOCK`` vertices.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from typing import Any

import networkx as nx
from sympy import ZZ, Poly, factor_list, latex, symbols
from sympy.polys.matrices import DomainMatrix

from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, skipped, timed

#: Characteristic polynomials over ZZ cost O(n^4) big-integer operations (Berkowitz).
MAX_VERTICES = 60
#: The subset dynamic programme is exponential in the vertices of a block.
MAX_CHROMATIC_BLOCK = 15

_X = symbols("x")

Coefficients = list[int]
"""Integer coefficients, lowest degree first."""


def _provenance() -> Provenance:
    return Provenance(
        algorithm=(
            "Characteristic polynomials of the adjacency and Laplacian matrices over the integers (Berkowitz, "
            "sympy DomainMatrix.charpoly); spanning trees = |coefficient of x in det(xI - L)| / n "
            "(matrix-tree theorem); chromatic polynomial as the product over blocks, each block by closed form "
            "(bridge, cycle, clique) or by counting partitions into independent sets over vertex subsets; "
            "exact factorisation over the integers (sympy factor_list)"
        ),
        exactness=Exactness.EXACT,
        complexity="O(n^4) for the characteristic polynomials; O(3^b) for a block of b vertices",
        libraries=libraries("networkx", "sympy"),
    )


def characteristic_polynomial(matrix: Sequence[Sequence[int]]) -> Coefficients:
    """det(xI - M) for a square integer matrix, lowest degree first."""
    n = len(matrix)
    if any(len(row) != n for row in matrix):
        raise ValueError("The matrix must be square.")
    if n == 0:
        return [1]
    rows = [[ZZ(int(v)) for v in row] for row in matrix]
    highest_first = DomainMatrix(rows, (n, n), ZZ).charpoly()
    return [int(c) for c in reversed(highest_first)]


def spanning_tree_count(laplacian_polynomial: Coefficients) -> int:
    """
    Kirchhoff: det(xI - L) = x * prod (x - mu_i) over the n - 1 remaining
    eigenvalues, so the coefficient of x is (-1)^(n-1) prod mu_i = (-1)^(n-1) n * t(G).
    """
    n = len(laplacian_polynomial) - 1
    if n <= 0:
        return 0
    if n == 1:
        return 1
    count, remainder = divmod(abs(laplacian_polynomial[1]), n)
    if remainder:  # pragma: no cover - the matrix-tree theorem guarantees divisibility
        raise ArithmeticError("Laplacian polynomial is inconsistent with the matrix-tree theorem.")
    return count


# --- polynomial arithmetic on integer coefficient lists (lowest degree first) -------------------------------


def _multiply(a: Coefficients, b: Coefficients) -> Coefficients:
    out = [0] * (len(a) + len(b) - 1)
    for i, ai in enumerate(a):
        if ai:
            for j, bj in enumerate(b):
                out[i + j] += ai * bj
    return out


def _add(a: Coefficients, b: Coefficients) -> Coefficients:
    if len(a) < len(b):
        a, b = b, a
    return [c + (b[i] if i < len(b) else 0) for i, c in enumerate(a)]


def _falling_factorial(k: int) -> Coefficients:
    """x (x - 1) ... (x - k + 1)."""
    out = [1]
    for i in range(k):
        out = _multiply(out, [-i, 1])
    return out


def _divide_by_x(p: Coefficients) -> Coefficients:
    if p[0] != 0:  # pragma: no cover - every chromatic polynomial of a non-empty graph has the factor x
        raise ArithmeticError("Polynomial is not divisible by x.")
    return p[1:]


def evaluate(p: Coefficients, value: int) -> int:
    total = 0
    for c in reversed(p):
        total = total * value + c
    return total


# --- chromatic polynomial -------------------------------------------------------------------------------------


def _block_by_partitions(block: nx.Graph) -> Coefficients:
    """
    P(B, x) = sum_j a_j x(x - 1)...(x - j + 1), where a_j counts the partitions
    of V(B) into j non-empty independent sets. a_j is computed by a dynamic
    programme over vertex subsets that always places the lowest vertex first.
    """
    nodes = list(block.nodes())
    index = {v: i for i, v in enumerate(nodes)}
    adjacency = [0] * len(nodes)
    for u, v in block.edges():
        adjacency[index[u]] |= 1 << index[v]
        adjacency[index[v]] |= 1 << index[u]

    def independent(mask: int) -> bool:
        rest = mask
        while rest:
            bit = rest & -rest
            if adjacency[bit.bit_length() - 1] & mask:
                return False
            rest ^= bit
        return True

    @functools.cache
    def partitions(mask: int) -> tuple[int, ...]:
        """counts[j] = partitions of the vertex set `mask` into j non-empty independent sets."""
        if mask == 0:
            return (1,)
        low = mask & -mask
        allowed = mask & ~low & ~adjacency[low.bit_length() - 1]
        counts: dict[int, int] = {}
        companions = allowed
        while True:  # every subset of `allowed`, including the empty one
            if independent(companions):
                for j, c in enumerate(partitions(mask & ~low & ~companions)):
                    counts[j + 1] = counts.get(j + 1, 0) + c
            if companions == 0:
                break
            companions = (companions - 1) & allowed
        return tuple(counts.get(j, 0) for j in range(max(counts) + 1))

    total = [0]
    for j, count in enumerate(partitions((1 << len(nodes)) - 1)):
        total = _add(total, [count * c for c in _falling_factorial(j)])
    return total


def _block_polynomial(block: nx.Graph) -> Coefficients:
    """P(B, x) for a block: closed forms for bridges, cycles and cliques, otherwise the subset programme."""
    n = block.number_of_nodes()
    m = block.number_of_edges()
    if m == n * (n - 1) // 2:  # a clique, including a bridge (K_2)
        return _falling_factorial(n)
    if m == n:  # a 2-connected graph with as many edges as vertices is a cycle
        # (x - 1)^n + (-1)^n (x - 1)
        power = [1]
        for _ in range(n):
            power = _multiply(power, [-1, 1])
        sign = 1 if n % 2 == 0 else -1
        power[0] += sign * -1
        power[1] += sign
        return power
    return _block_by_partitions(block)


def chromatic_polynomial(G: nx.Graph) -> Coefficients | None:
    """
    P(G, x) of a simple graph, lowest degree first, or None when some block
    that has no closed form exceeds ``MAX_CHROMATIC_BLOCK`` vertices.
    """
    if nx.number_of_selfloops(G):
        raise ValueError("The chromatic polynomial is defined here for graphs without self-loops.")
    result = [1]
    for component in nx.connected_components(G):
        sub = G.subgraph(component)
        if sub.number_of_nodes() == 1:
            result = _multiply(result, [0, 1])
            continue
        blocks = [sub.subgraph(b) for b in nx.biconnected_components(sub)]
        if any(
            b.number_of_nodes() > MAX_CHROMATIC_BLOCK
            and b.number_of_edges() not in (b.number_of_nodes(), b.number_of_nodes() * (b.number_of_nodes() - 1) // 2)
            for b in blocks
        ):
            return None
        component_poly = [0, 1]  # one factor x for the component; each block contributes P(B) / x
        for block in blocks:
            component_poly = _multiply(component_poly, _divide_by_x(_block_polynomial(block)))
        result = _multiply(result, component_poly)
    return result


def chromatic_number(p: Coefficients) -> int:
    """The least k >= 0 with P(G, k) > 0."""
    k = 0
    while evaluate(p, k) == 0:
        k += 1
    return k


# --- presentation ---------------------------------------------------------------------------------------------


def describe(p: Coefficients) -> dict[str, Any]:
    """
    Coefficients (highest degree first, as decimal strings), LaTeX, and the
    factorisation over the integers: the polynomial is ``content`` times the
    product of the factors raised to their multiplicities.
    """
    poly = Poly(list(reversed(p)), _X, domain=ZZ)
    content, factors = factor_list(poly)
    ordered = sorted(factors, key=lambda fm: (fm[0].degree(), str(fm[0].as_expr())))
    factored = [
        {
            "factor": latex(f.as_expr()),
            "coefficients": [str(c) for c in f.all_coeffs()],
            "multiplicity": multiplicity,
            "degree": f.degree(),
        }
        for f, multiplicity in ordered
    ]
    parts = []
    for (f, multiplicity), entry in zip(ordered, factored, strict=True):
        body = entry["factor"]
        if f.as_expr().is_Add and (len(ordered) > 1 or multiplicity > 1):
            body = f"\\left({body}\\right)"
        if multiplicity > 1:
            body += f"^{{{multiplicity}}}"
        parts.append(body)
    prefix = "" if content == 1 else ("-" if content == -1 else latex(content))
    return {
        "degree": poly.degree(),
        "coefficients": [str(c) for c in reversed(p)],
        "latex": latex(poly.as_expr()),
        "content": str(content),
        "factors": factored,
        "factored_latex": (prefix + " ".join(parts)) if parts else latex(content),
    }


@timed
def graph_polynomials(G: nx.Graph) -> Result[dict[str, Any]]:
    """
    Characteristic, Laplacian and chromatic polynomials, the spanning-tree count
    and the chromatic number. Returns SKIPPED above ``MAX_VERTICES`` vertices,
    and PARTIAL (no chromatic polynomial) when a block is too large for it.
    """
    if G.is_directed() or G.is_multigraph():
        raise ValueError("Graph polynomials are defined here for simple undirected graphs.")
    n = G.number_of_nodes()
    provenance = _provenance()
    if n > MAX_VERTICES:
        return skipped(
            provenance,
            f"Graph polynomials are limited to {MAX_VERTICES} vertices (this graph has {n}): the exact "
            "characteristic polynomial costs O(n^4) big-integer operations.",
        )
    nodes = sorted(G.nodes(), key=lambda v: (0, v) if isinstance(v, int) else (1, str(v)))
    simple = nx.Graph(G)
    simple.remove_edges_from(list(nx.selfloop_edges(simple)))
    position = {v: i for i, v in enumerate(nodes)}
    adjacency = [[0] * n for _ in range(n)]
    for u, v in simple.edges():
        adjacency[position[u]][position[v]] = adjacency[position[v]][position[u]] = 1
    laplacian = [[(sum(row) if i == j else -a) for j, a in enumerate(row)] for i, row in enumerate(adjacency)]

    characteristic = characteristic_polynomial(adjacency)
    laplacian_poly = characteristic_polynomial(laplacian)
    chromatic = chromatic_polynomial(simple)

    status, notes = Status.OK, []
    loops = nx.number_of_selfloops(G)
    if loops:
        notes.append(f"{loops} self-loop(s) ignored: every polynomial here is of the underlying simple graph.")
    if chromatic is None:
        status = Status.PARTIAL
        notes.append(
            f"Chromatic polynomial skipped: a block of this graph has more than {MAX_CHROMATIC_BLOCK} vertices and "
            "is neither a cycle nor a clique, and counting its colourings exactly is exponential in its size."
        )
    value = {
        "num_vertices": n,
        "num_edges": simple.number_of_edges(),
        "characteristic_polynomial": describe(characteristic),
        "laplacian_polynomial": describe(laplacian_poly),
        "spanning_trees": str(spanning_tree_count(laplacian_poly)) if n else "0",
        "chromatic_polynomial": describe(chromatic) if chromatic is not None else None,
        "chromatic_number": chromatic_number(chromatic) if chromatic is not None else None,
    }
    return Result(value, provenance, status, " ".join(notes))
