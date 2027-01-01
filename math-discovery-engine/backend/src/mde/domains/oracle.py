"""The conjecture oracle: linear and polynomial laws in tabulated invariants."""

from __future__ import annotations

from dataclasses import asdict

from mathcore.oracle.laws import discover_all_laws
from mde.domains.contract import DomainPlugin
from mde.models.oracle import ConjecturedLaw, OracleRequest, OracleResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: OracleRequest) -> OracleResponse:
    result = discover_all_laws(payload.batch_data)
    discovery = result.unwrap()
    linear, polynomial = discovery["linear_laws"], discovery["polynomial_laws"]
    conjectures = [f"[{law.kind.capitalize()}] {law.equation}" for law in linear + polynomial]
    return OracleResponse(
        conjectures=conjectures or [result.note or "No linear or quadratic law holds on every sample."],
        linear_conjectures=[law.equation for law in linear],
        polynomial_conjectures=[law.equation for law in polynomial],
        laws=[ConjecturedLaw(**asdict(law)) for law in linear + polynomial],
        anomalies=discovery["anomalies"],
        provenance=ProvenanceInfo.of(result),
    )


PLUGIN = DomainPlugin(
    id="oracle",
    name="Conjecture Oracle",
    summary="Finds linear and quadratic laws among invariants, tests them on held-out samples and small graphs, and flags outliers.",
    category="Machine Discovery",
    input_model=OracleRequest,
    result_model=OracleResponse,
    compute=compute,
    renderer="conjectures",
    docs=(
        "Accepts rows of numeric invariants (as produced by the batch domain). A law is reported when it holds on "
        "every row, those held out of the search included. It is then tried on all 1,252 graphs with 1 to 7 "
        "vertices, and the smallest counterexample is given if there is one. Laws are observations about the "
        "sample, not theorems. An isolation forest flags anomalous rows."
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
    version="2",  # rational laws, held-out samples, counterexamples
)
