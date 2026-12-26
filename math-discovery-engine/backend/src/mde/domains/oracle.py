"""The conjecture oracle: linear and polynomial laws in tabulated invariants."""

from __future__ import annotations

from mathcore.oracle.laws import discover_all_laws
from mde.domains.contract import DomainPlugin
from mde.models.oracle import OracleRequest, OracleResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: OracleRequest) -> OracleResponse:
    result = discover_all_laws(payload.batch_data)
    discovery = result.unwrap()
    return OracleResponse(
        conjectures=discovery["conjectures"],
        linear_conjectures=discovery["linear_conjectures"],
        polynomial_conjectures=discovery["polynomial_conjectures"],
        anomalies=discovery["anomalies"],
        provenance=ProvenanceInfo.of(result),
    )


PLUGIN = DomainPlugin(
    id="oracle",
    name="Conjecture Oracle",
    summary="Finds exact linear and quadratic relations among invariants by SVD null space, and flags outliers.",
    category="Machine Discovery",
    input_model=OracleRequest,
    result_model=OracleResponse,
    compute=compute,
    renderer="conjectures",
    docs=(
        "Accepts rows of numeric invariants (as produced by the batch domain). Relations that hold on every row "
        "are reported as conjectures: they are observations about the sample, not theorems. Isolation Forest "
        "flags anomalous rows."
    ),
    cost_model="oracle.laws",
    examples=(
        {
            "batch_data": [
                {"vertices": 5, "edges": 4, "betti_0": 1},
                {"vertices": 6, "edges": 9, "betti_0": 1},
                {"vertices": 7, "edges": 3, "betti_0": 4},
            ]
        },
    ),
    legacy_path="/api/process-oracle",
)
