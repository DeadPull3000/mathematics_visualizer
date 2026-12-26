"""Topological data analysis: persistent homology of sampled point clouds."""

from __future__ import annotations

from mathcore.tda.persistence import process_tda
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.provenance import ProvenanceInfo
from mde.models.tda import TDARequest, TDAResponse


def compute(payload: TDARequest) -> TDAResponse:
    result = process_tda(payload.shape, payload.num_points, payload.noise_level, seed=payload.seed)
    return TDAResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="tda",
    name="Topological Data Analysis",
    summary="Vietoris-Rips persistence barcodes (H0, H1) of a noisy circle, sphere or random cloud.",
    category="Topological Data Analysis",
    input_model=TDARequest,
    result_model=TDAResponse,
    compute=compute,
    renderer="point-cloud",
    docs=(
        "Samples `num_points` points from `noisy_circle`, `noisy_sphere` or `random_noise` with Gaussian noise of "
        "standard deviation `noise_level`, then computes persistent homology. Long bars are features; short bars "
        "are noise."
    ),
    cost_model="tda.persistence",
    examples=({"shape": "noisy_circle", "num_points": 150, "noise_level": 0.15},),
    legacy_path="/api/process-tda",
    workspace=Workspace(label="Topological Data Analysis", subtitle="Persistent Homology", icon="⧖", color="#E2806A", order=70),
)
