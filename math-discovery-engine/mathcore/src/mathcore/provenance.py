"""
Provenance: how every value was obtained
=========================================
Every public computation in mathcore returns a :class:`Result`: the value,
plus a :class:`Provenance` recording

* the algorithm, and its complexity,
* whether the value is exact, numerical (with an error bound when one is
  known) or heuristic,
* the versions of the libraries that produced it,
* the random seed, when the computation samples,
* how long it took.

Two kinds of function return plain values instead: parsers and constructors
(graphs, meshes, point clouds, matrices) return what they build, and
utilities such as :mod:`mathcore.limits` return numbers. Every function raises
``ValueError`` for input outside its mathematical domain.

A computation whose input exceeds a budget is not an error: it returns a
``Result`` with status :attr:`Status.SKIPPED`, no value, and a note saying
which budget was exceeded.
"""

from __future__ import annotations

import enum
import functools
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from importlib.metadata import PackageNotFoundError, version
from types import MappingProxyType


class Exactness(enum.StrEnum):
    """How far a value can be trusted, from strongest to weakest."""

    EXACT = "exact"
    """Exact arithmetic or exact combinatorics. Integers, booleans and symbolic
    expressions are the true answer. A float is the true value rounded for
    display, within ``error_bound``."""

    NUMERIC = "numeric"
    """Floating-point computation, which can differ from the true value by more
    than display rounding. The true value is within ``error_bound`` when one is
    given; ``None`` means no bound is claimed."""

    HEURISTIC = "heuristic"
    """No guarantee: a statistical, sampled, learned or otherwise approximate
    method. Treat the value as a hint, never as a theorem."""

    @staticmethod
    def weakest(*levels: Exactness) -> Exactness:
        """The least trustworthy of the given levels: what a value built from all of them can claim."""
        return max(levels, key=_ORDER.__getitem__, default=Exactness.EXACT)


_ORDER = {Exactness.EXACT: 0, Exactness.NUMERIC: 1, Exactness.HEURISTIC: 2}


class Status(enum.StrEnum):
    """Whether a computation produced its whole value."""

    OK = "ok"
    """The value is complete."""

    PARTIAL = "partial"
    """Part of the value could not be computed (a sub-step was over budget or
    timed out). The value says which parts are missing, and ``note`` says why."""

    SKIPPED = "skipped"
    """The input exceeds a budget, so nothing was computed. ``value`` is ``None``
    and ``note`` names the budget."""


@dataclass(frozen=True, slots=True)
class Provenance:
    """How a value was obtained."""

    algorithm: str
    """What was computed and how, precisely enough to reproduce it."""

    exactness: Exactness

    complexity: str = ""
    """Asymptotic cost, e.g. ``"O(n^3)"``, with the variables named in ``algorithm``."""

    error_bound: float | None = None
    """An upper bound on the absolute error of every float in the value, including
    display rounding. ``None`` means no bound is claimed."""

    libraries: Mapping[str, str] = field(default_factory=dict)
    """Distribution name -> version, for every library the result depends on (mathcore included)."""

    seed: int | None = None
    """The random seed used, so a sampled result can be reproduced exactly."""

    seconds: float = 0.0
    """Wall-clock time of the computation."""

    parts: Mapping[str, Provenance] = field(default_factory=dict)
    """Provenance of individual fields of a compound value, where they differ from
    the whole (for example an exact Euler characteristic next to numerical
    curvatures). Keys are field names of the value; a dotted name such as
    ``"invariants.writhe"`` addresses a nested field."""


@dataclass(frozen=True, slots=True)
class Result[T]:
    """A computed value together with its provenance."""

    value: T | None
    provenance: Provenance
    status: Status = Status.OK
    note: str = ""
    """What a reader of the value should know: caveats, truncation, or why it was skipped."""

    @property
    def ok(self) -> bool:
        """True when the value is complete."""
        return self.status is Status.OK

    def unwrap(self) -> T:
        """The value. Raises ``ValueError`` carrying the note when nothing was computed."""
        if self.value is None:
            raise ValueError(self.note or f"No value was computed (status: {self.status}).")
        return self.value


def skipped[T](provenance: Provenance, note: str) -> Result[T]:
    """A result for an input over budget: no value, and a note naming the budget."""
    return Result(value=None, provenance=provenance, status=Status.SKIPPED, note=note)


@functools.cache
def _versions(names: tuple[str, ...]) -> Mapping[str, str]:
    found = {}
    for name in ("mathcore", *names):
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = "unknown"
    return MappingProxyType(dict(sorted(found.items())))


def libraries(*names: str) -> Mapping[str, str]:
    """Installed versions of the named distributions, plus mathcore itself. Read-only, cached."""
    return _versions(tuple(sorted(set(names))))


def timed[**P, T](fn: Callable[P, Result[T]]) -> Callable[P, Result[T]]:
    """Decorator: record the wall-clock time of a Result-returning function in its provenance."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> Result[T]:
        start = time.perf_counter()
        result = fn(*args, **kwargs)
        return replace(result, provenance=replace(result.provenance, seconds=time.perf_counter() - start))

    return wrapper
