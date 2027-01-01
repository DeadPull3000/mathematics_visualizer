"""
Boolean Circuit Complexity
==========================
Parses a Boolean formula into a circuit DAG and computes its depth and
critical path.

Operator precedence follows the standard convention, from tightest to loosest:

    NOT  >  AND  >  XOR  >  OR

The previous implementation rewrote XOR to Python's ``^`` and borrowed
Python's precedence, under which ``^`` binds *tighter* than ``and``: it parsed
``a AND b XOR c`` as ``a AND (b XOR c)``. This module uses its own
precedence-climbing parser instead.

Accepted spellings (keywords are case-insensitive):

    NOT : not  ~  !  ¬
    AND : and  &  &&  ∧
    XOR : xor  ^  ⊕
    OR  : or   |  ||  ∨

Fan-in model: an *unparenthesised* chain of the same associative operator
(``a & b & c``) becomes a single n-ary gate (unbounded fan-in). Explicit
parentheses are respected: ``(a & b) & c`` stays two binary gates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import networkx as nx

from mathcore.provenance import Exactness, Provenance, Result, libraries, timed

MAX_FORMULA_LENGTH = 2_000
MAX_NESTING_DEPTH = 100

_PRECEDENCE = {"OR": 1, "XOR": 2, "AND": 3}
_SYMBOLS = {
    "&&": "AND", "||": "OR",
    "&": "AND", "∧": "AND",
    "|": "OR", "∨": "OR",
    "^": "XOR", "⊕": "XOR",
    "~": "NOT", "!": "NOT", "¬": "NOT",
    "(": "(", ")": ")",
}
_KEYWORDS = {"AND", "OR", "XOR", "NOT"}
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass
class _Var:
    name: str


@dataclass
class _Gate:
    op: str
    children: list = field(default_factory=list)
    grouped: bool = False  # produced by an explicit parenthesised group


_Node = _Var | _Gate


def _tokenize(formula: str) -> list[tuple[str, str, int]]:
    """Return (kind, value, column) tokens. kind is VAR, an operator name, '(' or ')'."""
    tokens: list[tuple[str, str, int]] = []
    i = 0
    while i < len(formula):
        ch = formula[i]
        if ch.isspace():
            i += 1
            continue
        two = formula[i:i + 2]
        if two in _SYMBOLS:
            tokens.append((_SYMBOLS[two], two, i + 1))
            i += 2
            continue
        if ch in _SYMBOLS:
            tokens.append((_SYMBOLS[ch], ch, i + 1))
            i += 1
            continue
        match = _IDENT.match(formula, i)
        if match:
            word = match.group(0)
            upper = word.upper()
            tokens.append((upper, word, i + 1) if upper in _KEYWORDS else ("VAR", word, i + 1))
            i = match.end()
            continue
        raise ValueError(f"Unexpected character {ch!r} at column {i + 1}.")
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str, int]]):
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> tuple[str, str, int] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> tuple[str, str, int]:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse(self) -> _Node:
        if not self.tokens:
            raise ValueError("Formula is empty.")
        node = self.expression(0, depth=0)
        leftover = self.peek()
        if leftover is not None:
            _kind, value, col = leftover
            raise ValueError(f"Unexpected {value!r} at column {col}.")
        return node

    def expression(self, min_precedence: int, depth: int) -> _Node:
        if depth > MAX_NESTING_DEPTH:
            raise ValueError(f"Formula is nested more than {MAX_NESTING_DEPTH} levels deep.")
        left = self.unary(depth)
        while True:
            token = self.peek()
            if token is None or token[0] not in _PRECEDENCE:
                return left
            op = token[0]
            precedence = _PRECEDENCE[op]
            if precedence < min_precedence:
                return left
            self.take()
            right = self.expression(precedence + 1, depth + 1)  # left-associative
            if isinstance(left, _Gate) and left.op == op and not left.grouped:
                left.children.append(right)
            else:
                left = _Gate(op, [left, right])

    def unary(self, depth: int) -> _Node:
        token = self.peek()
        if token is None:
            raise ValueError("Formula ends unexpectedly; an operand is missing.")
        kind, value, col = token
        if kind == "NOT":
            self.take()
            return _Gate("NOT", [self.unary(depth + 1)])
        if kind == "(":
            self.take()
            inner = self.expression(0, depth + 1)
            closing = self.peek()
            if closing is None or closing[0] != ")":
                raise ValueError(f"Missing ')' for the '(' at column {col}.")
            self.take()
            if isinstance(inner, _Gate):
                inner.grouped = True
            return inner
        if kind == "VAR":
            self.take()
            return _Var(value)
        raise ValueError(f"Expected a variable, NOT or '(' at column {col}, found {value!r}.")


@timed
def parse_boolean_circuit(formula: str) -> Result[dict[str, Any]]:
    """
    Parse a Boolean formula into a circuit DAG. Computes depth (longest
    input-to-output path, in gates), size, fan-in and the critical path.
    Raises ValueError for malformed formulas.
    """
    if len(formula) > MAX_FORMULA_LENGTH:
        raise ValueError(f"Formula is too long ({len(formula)} characters; the limit is {MAX_FORMULA_LENGTH}).")
    root = _Parser(_tokenize(formula)).parse()

    G = nx.DiGraph()
    counters: dict[str, int] = {}

    def build(node: _Node) -> str:
        if isinstance(node, _Var):
            if node.name not in G:
                G.add_node(node.name, gate_type="VAR")
            return node.name
        counters[node.op] = counters.get(node.op, 0) + 1
        gate_id = f"{node.op}_{counters[node.op]}"  # deterministic, so identical formulas give identical circuits
        G.add_node(gate_id, gate_type=node.op)
        for child in node.children:
            G.add_edge(build(child), gate_id)
        return gate_id

    build(root)

    gate_nodes = [n for n, d in G.nodes(data=True) if d["gate_type"] != "VAR"]
    var_nodes = [n for n, d in G.nodes(data=True) if d["gate_type"] == "VAR"]
    critical_path = nx.dag_longest_path(G) if G.number_of_nodes() else []
    on_path = set(critical_path)

    provenance = Provenance(
        "Precedence-climbing parse (NOT > AND > XOR > OR) into a DAG with one gate per operator occurrence and "
        "shared variables; depth and critical path by longest path in topological order (networkx.dag_longest_path)",
        Exactness.EXACT,
        "O(L) for a formula of length L",
        libraries=libraries("networkx"),
    )
    return Result({
        "nodes": [{"id": str(n), "gate_type": d["gate_type"]} for n, d in G.nodes(data=True)],
        "edges": [[str(u), str(v)] for u, v in G.edges()],
        "invariants": {
            "depth": max(len(critical_path) - 1, 0),
            "num_gates": len(gate_nodes),
            "num_vars": len(var_nodes),
            "max_fan_in": max((G.in_degree(n) for n in gate_nodes), default=0),
            "fan_in_model": "unbounded (unparenthesised chains of one operator form a single gate)",
            "precedence": "NOT > AND > XOR > OR",
        },
        "saliency_scores": {str(n): (1.0 if n in on_path else 0.2) for n in G.nodes()},
    }, provenance)
