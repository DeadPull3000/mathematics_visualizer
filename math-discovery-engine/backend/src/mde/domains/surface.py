"""Surfaces: parametric meshes, discrete curvature and Laplacian harmonics."""

from __future__ import annotations

from mathcore.manifold.surfaces import generate_manifold
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.manifolds import ManifoldRequest, ManifoldResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: ManifoldRequest) -> ManifoldResponse:
    result = generate_manifold(
        shape=payload.shape,
        res=payload.resolution,
        deformation=payload.deformation,
        parameter_t=payload.parameter_t,
        expr_x=payload.expr_x,
        expr_y=payload.expr_y,
        expr_z=payload.expr_z,
        u_min=payload.u_min,
        u_max=payload.u_max,
        v_min=payload.v_min,
        v_max=payload.v_max,
        deleted_nodes=payload.deleted_nodes,
    )
    return ManifoldResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="surface",
    name="Riemannian Manifolds & Curvature",
    summary="Sphere, torus or custom parametric surfaces: Euler characteristic, angle-deficit and mean curvature, harmonics.",
    category="Differential Geometry",
    input_model=ManifoldRequest,
    result_model=ManifoldResponse,
    compute=compute,
    renderer="surface-mesh",
    docs=(
        "Meshes a sphere, a torus or a custom surface (x(u, v), y(u, v), z(u, v)) on a resolution x resolution "
        "grid. Returns the exact Euler characteristic of the mesh, discrete Gaussian curvature (angle deficits, "
        "so Gauss-Bonnet holds exactly), mean curvature and the second Laplacian eigenvector. Vertices can be "
        "deleted to cut holes and watch the Euler characteristic change."
    ),
    cost_model="manifold.surface",
    examples=({"shape": "Torus", "resolution": 15}, {"shape": "Sphere", "resolution": 12, "deformation": "ripple"}),
    legacy_path="/api/process-manifold",
    workspace=Workspace(label="Topology", subtitle="Surfaces & Manifolds", icon="◎", color="#8FA698", order=10),
)
