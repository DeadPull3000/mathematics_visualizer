"""How a result was obtained, as served by the API: mathcore's provenance, one for the whole and one per part."""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, Field

from mathcore.provenance import Exactness, Provenance, Result, Status

#: Seeds are JSON numbers, and JavaScript reads integers exactly only below 2^53.
MAX_SEED = 2**53 - 1


class ProvenanceInfo(BaseModel):
    """How a value was computed, and how far it can be trusted."""

    algorithm: str = Field(..., description="What was computed and how")
    exactness: Literal["exact", "numeric", "heuristic"] = Field(
        ...,
        description=(
            "exact: the true answer (a float is the true value rounded for display); numeric: floating-point, within "
            "error_bound when one is given; heuristic: no guarantee"
        ),
    )
    complexity: str = Field("", description="Asymptotic cost")
    error_bound: float | None = Field(None, description="Upper bound on the absolute error of every float; null: none claimed")
    libraries: dict[str, str] = Field(default_factory=dict, description="Library versions the result depends on")
    seed: int | None = Field(None, description="Random seed of a sampled result: send it back to get the same result")
    seconds: float = Field(0.0, description="Wall-clock time of the computation")
    status: Literal["ok", "partial", "skipped"] = Field("ok", description="Whether the whole value was computed")
    note: str = Field("", description="Caveats, in plain language")
    parts: dict[str, ProvenanceInfo] = Field(
        default_factory=dict, description="Provenance of individual fields or groups, where it differs from the whole"
    )

    @classmethod
    def of(cls, result: Result[Any]) -> Self:
        """The provenance of one mathcore result."""
        return cls.describe(result.provenance, status=result.status, note=result.note)

    @classmethod
    def describe(cls, provenance: Provenance, *, status: Status = Status.OK, note: str = "") -> Self:
        """A mathcore provenance as the API serves it."""
        return cls(
            algorithm=provenance.algorithm,
            exactness=provenance.exactness.value,
            complexity=provenance.complexity,
            error_bound=provenance.error_bound,
            libraries=dict(provenance.libraries),
            seed=provenance.seed,
            seconds=round(provenance.seconds, 6),
            status=status.value,
            note=note,
            parts={name: cls.describe(part) for name, part in provenance.parts.items()},
        )

    @classmethod
    def combine(cls, algorithm: str, results: dict[str, Result[Any]]) -> Self:
        """The provenance of a value assembled from several results: only as trustworthy as the weakest of them."""
        parts = {name: cls.of(result) for name, result in results.items()}
        return cls(
            algorithm=algorithm,
            exactness=Exactness.weakest(*(r.provenance.exactness for r in results.values())).value,
            libraries=dict(sorted({k: v for p in parts.values() for k, v in p.libraries.items()}.items())),
            seconds=round(sum(p.seconds for p in parts.values()), 6),
            status="ok" if all(p.status == "ok" for p in parts.values()) else "partial",
            parts=parts,
        )


class DomainResult(BaseModel):
    """Base of every domain's result model."""

    provenance: ProvenanceInfo | None = Field(None, description="How this result was computed")
