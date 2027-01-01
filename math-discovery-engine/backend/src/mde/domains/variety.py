"""Algebraic varieties: isosurfaces F(x, y, z) = 0 and their exact singular points."""

from __future__ import annotations

from mathcore.export import variety_to_macaulay2, variety_to_python, variety_to_sage
from mathcore.variety.implicit import generate_algebraic_variety
from mde.config import settings
from mde.domains.contract import DomainPlugin, Workspace
from mde.models.algebraic import AlgebraicRequest, AlgebraicResponse
from mde.models.provenance import ProvenanceInfo


def compute(payload: AlgebraicRequest) -> AlgebraicResponse:
    result = generate_algebraic_variety(
        formula=payload.formula,
        res=payload.resolution,
        bounds=payload.bounds,
        parameter_t=payload.parameter_t,
        solve_timeout=settings.algebraic_solve_timeout_sec,
    )
    return AlgebraicResponse(**result.unwrap(), provenance=ProvenanceInfo.of(result))


PLUGIN = DomainPlugin(
    id="variety",
    name="Algebraic Varieties & Singularity Theory",
    summary="The surface F(x, y, z) = 0 by marching cubes, with its singular points solved exactly.",
    category="Algebraic Geometry",
    input_model=AlgebraicRequest,
    result_model=AlgebraicResponse,
    compute=compute,
    complete=lambda result: result.symbolic_status == "complete",
    renderer="isosurface",
    docs=(
        "Accepts a polynomial (or elementary) expression in x, y, z and an optional parameter t. The surface is "
        "extracted numerically from a resolution^3 grid; the singular locus F = grad F = 0 is solved symbolically "
        "within a time budget, and symbolic_status says whether that finished."
    ),
    cost_model="variety.isosurface",
    examples=({"formula": "x**2 + y**2 - z**2"}, {"formula": "x**2 + y**2 + z**2 - 1", "bounds": 2}),
    legacy_path="/api/process-algebraic",
    exports={
        "python": lambda p: variety_to_python(p.formula, p.parameter_t),
        "sage": lambda p: variety_to_sage(p.formula, p.parameter_t, p.bounds),
        "macaulay2": lambda p: variety_to_macaulay2(p.formula, p.parameter_t),
    },
    workspace=Workspace(label="Algebraic Geometry", subtitle="Varieties & Schemes", icon="∿", color="#D19E4A", order=50),
)
