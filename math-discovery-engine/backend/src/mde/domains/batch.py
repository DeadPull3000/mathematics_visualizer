"""Batch ensembles: random graphs and their invariants, for the conjecture oracle."""

from __future__ import annotations

from mathcore.graph.sampling import generate_batch_data
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.batch import BatchRequest, BatchResponse


def compute(payload: BatchRequest) -> BatchResponse:
    return BatchResponse(data=generate_batch_data(payload.num_samples).unwrap())


PLUGIN = DomainPlugin(
    id="batch",
    name="Batch Ensemble Explorer",
    summary="Samples random Erdos-Renyi graphs and tabulates their invariants for statistical exploration.",
    category="Machine Discovery",
    input_model=BatchRequest,
    result_model=BatchResponse,
    compute=compute,
    renderer="dataset",
    docs=(
        "Returns `num_samples` random graphs with vertex and edge counts, density, algebraic connectivity and "
        "Betti numbers. The samples are random, so responses are never cached. The same ensemble can be streamed "
        "sample by sample from GET /api/v1/stream-batch."
    ),
    examples=({"num_samples": 100},),
    legacy_path="/api/process-batch",
    cacheable=False,
    workspace=Workspace(label="Batch Explorer", subtitle="Statistical Trends", icon="⋯", color="#6B8075", order=60),
)
