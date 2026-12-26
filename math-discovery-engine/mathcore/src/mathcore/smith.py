"""
Smith normal form of sparse integer matrices
============================================
Every integer matrix A equals U D V with U, V invertible over the integers and
D diagonal, each entry dividing the next. The nonzero entries, the invariant
factors, determine the cokernel: coker A = Z^(rows - rank) + sum of Z/d. That
is what homology needs, and floating-point ranks cannot give it.

Boundary matrices are sparse with entries +-1, so most pivots are units, and
eliminating those first, rarest row first, leaves little or nothing. What is
left is reduced by Euclidean steps. Python integers cannot overflow.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Mapping
from math import gcd

Column = Mapping[int, int]
"""A sparse column: row -> nonzero entry."""


class _Matrix:
    """Sparse columns, plus the columns that meet each row."""

    def __init__(self, columns: Iterable[Column]) -> None:
        self.columns: dict[int, dict[int, int]] = {}
        self.rows: dict[int, set[int]] = {}
        for j, column in enumerate(columns):
            entries = {i: a for i, a in column.items() if a}
            if entries:
                self.columns[j] = entries
                for i in entries:
                    self.rows.setdefault(i, set()).add(j)

    def _set(self, i: int, j: int, value: int) -> None:
        if value:
            self.columns[j][i] = value
            self.rows[i].add(j)
        elif i in self.columns[j]:
            del self.columns[j][i]
            self.rows[i].discard(j)

    def subtract_column(self, target: int, q: int, source: int) -> None:
        column = self.columns[target]
        for i, a in self.columns[source].items():
            self._set(i, target, column.get(i, 0) - q * a)

    def subtract_row(self, target: int, q: int, source: int) -> None:
        for j in list(self.rows[source]):
            column = self.columns[j]
            self._set(target, j, column.get(target, 0) - q * column[source])

    def drop(self, i: int, j: int) -> None:
        """Remove row i and column j. Row i must be zero outside column j."""
        for r in self.columns.pop(j):
            self.rows[r].discard(j)
        del self.rows[i]

    def eliminate_units(self) -> int:
        """Use up every pivot +-1; returns how many there were."""
        count, progress = 0, True
        while progress:
            progress = False
            queue = [(len(js), i) for i, js in self.rows.items() if js]
            heapq.heapify(queue)
            while queue:
                size, i = heapq.heappop(queue)
                js = self.rows.get(i)
                if not js:
                    continue
                if len(js) > size:  # the row has filled in since: let sparser rows go first
                    heapq.heappush(queue, (len(js), i))
                    continue
                units = [j for j in js if abs(self.columns[j][i]) == 1]
                if not units:
                    continue
                j = min(units, key=lambda j: (len(self.columns[j]), j))
                pivot = self.columns[j][i]
                for k in [k for k in js if k != j]:
                    self.subtract_column(k, self.columns[k][i] * pivot, j)
                self.drop(i, j)  # the rest of column j is cleared by row operations, which change nothing else
                count += 1
                progress = True
        return count

    def next_factor(self) -> int | None:
        """Diagonalise one pivot by Euclidean steps and return it; None when the matrix is zero."""
        entries = [(abs(a), i, j) for j, column in self.columns.items() for i, a in column.items()]
        if not entries:
            return None
        _, i, j = min(entries)
        while True:
            pivot = self.columns[j][i]
            for k in [k for k in self.rows[i] if k != j]:
                self.subtract_column(k, self.columns[k][i] // pivot, j)
            for r in [r for r in self.columns[j] if r != i]:
                self.subtract_row(r, self.columns[j][r] // pivot, i)
            rest = [(abs(self.columns[k][i]), i, k) for k in self.rows[i] if k != j]
            rest += [(abs(a), r, j) for r, a in self.columns[j].items() if r != i]
            if not rest:
                self.drop(i, j)
                return abs(pivot)
            _, i, j = min(rest)  # a remainder, smaller than the pivot: this terminates


def invariant_factors(columns: Iterable[Column]) -> list[int]:
    """
    The invariant factors d1 | d2 | ... | dr of the integer matrix with these
    columns. Their number is the rank; those above 1 are the torsion of the
    cokernel.
    """
    matrix = _Matrix(columns)
    units = matrix.eliminate_units()
    factors: list[int] = []
    while (factor := matrix.next_factor()) is not None:
        factors.append(factor)
    # Any diagonal form becomes the Smith form by replacing pairs (a, b) with (gcd, lcm).
    for a in range(len(factors)):
        for b in range(a + 1, len(factors)):
            g = gcd(factors[a], factors[b])
            factors[a], factors[b] = g, factors[a] * factors[b] // g
    return [1] * units + factors
