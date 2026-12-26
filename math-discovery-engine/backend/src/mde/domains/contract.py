"""
Domain Plugin Contract
======================
A domain is one kind of mathematical object the engine can compute with:
graphs, knots, surfaces, varieties and so on. Each domain is described once,
by a `DomainPlugin`, and everything else is derived from that description:

- the computation route ``POST /api/v1/domains/{id}`` and its legacy alias,
- the manifest served at ``GET /api/v1/domains/{id}`` (input and result JSON
  Schemas, renderer kind, cost model, examples),
- whether responses may be cached,
- the entry in the web app's sidebar.

A plugin's ``compute`` takes the validated input model and returns the result
model. It raises ``ValueError`` for input the user can fix (served as HTTP 400
with the message intact); anything else is an internal error (HTTP 500 with
a reference id). ``compute`` runs in a worker process (mde.runtime), so it
must be a module-level function, and its input and result must pickle.
See docs/adding-a-domain.md.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from mathcore.limits import COST_MODELS

API_PREFIX = "/api/v1"

#: How the web app draws a result. A new renderer needs frontend support;
#: "invariants-table" is the generic one that works for any result model.
RendererKind = Literal[
    "graph-3d",
    "knot-3d",
    "surface-mesh",
    "isosurface",
    "circuit-dag",
    "point-cloud",
    "graph-pair",
    "dataset",
    "conjectures",
    "zeta-poles",
    "edge-curvature",
    "newton-polygon",
    "gnn-attention",
    "invariants-table",
]

#: Systems a domain can write a program for (mathcore.export).
ExportFormat = Literal["python", "sage", "macaulay2", "tikz"]

_ID = re.compile(r"^[a-z][a-z0-9-]{1,39}$")


@dataclass(frozen=True)
class Workspace:
    """How a domain appears in the web app's sidebar. Domains without one are used inside other views."""

    label: str
    subtitle: str
    icon: str
    color: str
    order: int


@dataclass(frozen=True)
class DomainPlugin:
    """Everything the engine needs to serve, cache, document and draw one domain."""

    id: str
    name: str
    summary: str
    category: str
    input_model: type[BaseModel]
    result_model: type[BaseModel]
    compute: Callable[[Any], BaseModel]
    renderer: RendererKind
    docs: str
    #: Key into mathcore.limits.COST_MODELS for the algorithm that dominates the cost, if one does.
    cost_model: str | None = None
    #: Valid inputs, each checked against input_model at registration.
    examples: tuple[Mapping[str, Any], ...] = ()
    #: Pre-/api/v1 path, still served (hidden from the schema, with a Deprecation header).
    legacy_path: str | None = None
    #: Deterministic results may be cached; sampled ones may not.
    cacheable: bool = True
    workspace: Workspace | None = None
    #: Bump when the algorithm's output changes, so cached results from the old version are not served.
    version: str = "1"
    #: Whether a result is complete. Incomplete results (skipped, timed out, partial) are never cached,
    #: so a later request, perhaps on a less busy server, computes them again. None: always complete.
    complete: Callable[[Any], bool] | None = None
    #: Format -> function writing a validated input as a program that rebuilds and recomputes the object there.
    #: Runs in the server, so it must only write text. Raises ValueError when an input cannot be exported.
    exports: Mapping[ExportFormat, Callable[[Any], str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _ID.match(self.id):
            raise ValueError(f"Domain id {self.id!r} must be 2-40 lowercase letters, digits or hyphens.")
        if self.cost_model is not None and self.cost_model not in COST_MODELS:
            raise ValueError(f"Domain {self.id!r} names unknown cost model {self.cost_model!r}.")
        for example in self.examples:
            self.input_model.model_validate(example)

    def is_complete(self, result: BaseModel) -> bool:
        return self.complete is None or bool(self.complete(result))

    @property
    def endpoint(self) -> str:
        return f"{API_PREFIX}/domains/{self.id}"

    @property
    def operation_id(self) -> str:
        return "compute_" + self.id.replace("-", "_")

    def manifest(self) -> DomainManifest:
        cost = None
        if self.cost_model is not None:
            model = COST_MODELS[self.cost_model]
            cost = CostInfo(
                key=model.key,
                algorithm=model.algorithm,
                size=model.size,
                hard_limit=model.hard_limit,
                measured_range=list(model.calibrated),
                seconds_at_limit=round(model.seconds(model.hard_limit), 4),
                note=model.note,
            )
        workspace = None
        if self.workspace is not None:
            workspace = WorkspaceInfo(**self.workspace.__dict__)
        return DomainManifest(
            id=self.id,
            name=self.name,
            summary=self.summary,
            category=self.category,
            renderer=self.renderer,
            docs=self.docs,
            endpoint=self.endpoint,
            legacy_endpoint=self.legacy_path,
            cacheable=self.cacheable,
            version=self.version,
            input_schema=self.input_model.model_json_schema(),
            result_schema=self.result_model.model_json_schema(),
            examples=[dict(example) for example in self.examples],
            cost=cost,
            workspace=workspace,
            exports=list(self.exports),
        )


class CostInfo(BaseModel):
    """The measured cost of the domain's dominant algorithm (see mathcore.limits)."""

    key: str
    algorithm: str
    size: str = Field(..., description="What the input size n counts")
    hard_limit: int = Field(..., description="Largest n the engine accepts")
    measured_range: list[int] = Field(..., description="Smallest and largest n measured when the power law was fitted")
    seconds_at_limit: float = Field(..., description="Predicted seconds at the hard limit on the reference machine")
    note: str = ""


class WorkspaceInfo(BaseModel):
    label: str
    subtitle: str
    icon: str
    color: str
    order: int


class DomainManifest(BaseModel):
    """A domain's self-description: enough for a client to build its form and pick a renderer."""

    id: str
    name: str
    summary: str
    category: str
    renderer: RendererKind
    docs: str
    endpoint: str = Field(..., description="POST the input here")
    legacy_endpoint: str | None = Field(None, description="Deprecated pre-v1 path for the same computation")
    cacheable: bool
    version: str = Field(..., description="Algorithm version; results are cached per version")
    input_schema: dict[str, Any] = Field(..., description="JSON Schema of the request body")
    result_schema: dict[str, Any] = Field(..., description="JSON Schema of the response body")
    examples: list[dict[str, Any]] = Field(default_factory=list, description="Valid request bodies")
    cost: CostInfo | None = None
    workspace: WorkspaceInfo | None = Field(None, description="Sidebar entry; null for domains used inside other views")
    exports: list[ExportFormat] = Field(default_factory=list, description="Formats accepted by POST /api/v1/export")
