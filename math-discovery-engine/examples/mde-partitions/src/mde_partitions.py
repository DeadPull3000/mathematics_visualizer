"""
Integer partitions, as a third-party domain
===========================================
A complete plugin in one file: the mathematics, the request and response
models, and the `DomainPlugin` that the entry point in pyproject.toml names.
"""

from __future__ import annotations

from functools import cache

from pydantic import BaseModel, Field

from mathcore.provenance import Exactness, Provenance, Result, libraries, timed
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.provenance import DomainResult, ProvenanceInfo

MAX_N = 2_000


@cache
def _partition_counts() -> list[int]:
    """p(0), ..., p(MAX_N) by Euler's pentagonal number recurrence."""
    p = [1] + [0] * MAX_N
    for n in range(1, MAX_N + 1):
        k, total = 1, 0
        while (first := k * (3 * k - 1) // 2) <= n:
            sign = 1 if k % 2 else -1
            total += sign * p[n - first]
            if (second := first + k) <= n:
                total += sign * p[n - second]
            k += 1
        p[n] = total
    return p


def _count(n: int, parts: range, repeats: bool) -> int:
    """Partitions of n into the given parts, each used once or any number of times."""
    ways = [1] + [0] * n
    for part in parts:
        totals = range(part, n + 1) if repeats else range(n, part - 1, -1)
        for total in totals:
            ways[total] += ways[total - part]
    return ways[n]


@timed
def partition_counts(n: int) -> Result[dict[str, str]]:
    if not 0 <= n <= MAX_N:
        raise ValueError(f"n must be between 0 and {MAX_N:,}.")
    provenance = Provenance(
        algorithm="Euler's pentagonal number recurrence for p(n); coin-counting for restricted parts",
        exactness=Exactness.EXACT,
        complexity="O(n^2) integer additions",
        libraries=libraries(),
    )
    value = {
        "partitions": str(_partition_counts()[n]),
        "distinct_parts": str(_count(n, range(1, n + 1), repeats=False)),
        "odd_parts": str(_count(n, range(1, n + 1, 2), repeats=True)),
    }
    return Result(value, provenance)


class PartitionsRequest(BaseModel):
    n: int = Field(100, ge=0, le=MAX_N, description="The integer to partition")


class PartitionsResponse(DomainResult):
    # Strings: these exceed 2^53, beyond which JavaScript numbers lose digits.
    partitions: str = Field(..., description="p(n), the number of ways to write n as a sum of positive integers")
    distinct_parts: str = Field(..., description="Partitions of n with no repeated part")
    odd_parts: str = Field(..., description="Partitions of n into odd parts; equal to the number above (Euler)")


def compute(payload: PartitionsRequest) -> PartitionsResponse:
    result = partition_counts(payload.n)
    return PartitionsResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="partitions",
    name="Integer Partitions",
    summary="How many ways an integer splits into parts, with Euler's theorem on odd and distinct parts.",
    category="Combinatorics",
    input_model=PartitionsRequest,
    result_model=PartitionsResponse,
    compute=compute,
    renderer="invariants-table",
    docs="Counts are exact integers, returned as strings.",
    examples=({"n": 100}, {"n": 5}),
    workspace=Workspace(label="Integer Partitions", subtitle="Example plugin", icon="∑", color="#8FA698", order=200),
)
