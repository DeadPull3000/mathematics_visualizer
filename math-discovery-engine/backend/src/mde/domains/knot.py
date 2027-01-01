"""Knots: torus knots and their classical invariants."""

from __future__ import annotations

import re

from mathcore.knot.torus import generate_torus_knot
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.knots import KnotRequest, KnotResponse
from mde.models.provenance import ProvenanceInfo

_TORUS = re.compile(r"^T_(\d{1,3})_(\d{1,3})$", re.IGNORECASE)


def compute(payload: KnotRequest) -> KnotResponse:
    formula = payload.formula.strip()
    match = _TORUS.match(formula)
    if not match:
        raise ValueError(f"Unsupported knot formula: {formula!r}. Expected T_p_q, e.g. T_3_2 for the trefoil.")
    result = generate_torus_knot(int(match.group(1)), int(match.group(2)))
    return KnotResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="knot",
    name="Knot Theory & Alexander Invariants",
    summary="Torus knots T(p, q): 3D geometry, crossing number, Seifert genus, bridge index and Alexander polynomial.",
    category="Topology & Knots",
    input_model=KnotRequest,
    result_model=KnotResponse,
    compute=compute,
    renderer="knot-3d",
    docs=(
        "Accepts `T_p_q` with gcd(p, q) = 1, e.g. `T_3_2` (trefoil) or `T_5_2` (cinquefoil). The invariants of "
        "torus knots have closed forms, so every invariant returned is exact."
    ),
    cost_model="knot.torus",
    examples=({"formula": "T_3_2"}, {"formula": "T_5_2"}),
    legacy_path="/api/process-knot",
    workspace=Workspace(label="Knot Theory", subtitle="Links & Tangles", icon="∞", color="#E2806A", order=30),
)
