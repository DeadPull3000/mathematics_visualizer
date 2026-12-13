"""
Algebraic Geometry: Implicit Varieties
======================================
Evaluates an implicit equation F(x, y, z) = 0 on a voxel grid, extracts the
zero-level isosurface with Marching Cubes, and runs exact symbolic analysis
(Jacobian, Hessian determinant, Gröbner basis of <F, dF>, singular points).

User formulas are parsed by :mod:`expressions`; nothing here calls ``eval``.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import sympy as sp
from skimage.measure import marching_cubes

from mathcore.expressions import ExpressionError, evaluate, parse_expression, polynomial_degree, to_sympy
from mathcore.provenance import Exactness, Provenance, Result, Status, libraries, skipped, timed
from mathcore.timeouts import ComputationTimeout, run_with_timeout

log = logging.getLogger("mathcore.variety")

VARIABLES = ("x", "y", "z", "t")
# Gröbner bases are doubly exponential in the worst case; beyond this total degree we do not attempt them.
MAX_GROBNER_DEGREE = 8
DISPLAY_SCALE = 20.0
# Wall-clock budget for each exact symbolic step (Jacobian/Hessian, then Gröbner basis + solve).
DEFAULT_SOLVE_TIMEOUT = 5.0
# Budget: the formula is sampled on res^3 points.
MAX_RESOLUTION = 64
MIN_RESOLUTION = 2


def _jacobian_and_hessian(F: sp.Expr, xyz: tuple[sp.Symbol, ...]) -> tuple[list[str], str]:
    grads = [sp.diff(F, s) for s in xyz]
    hessian_det = sp.det(sp.hessian(F, xyz))
    return [str(g) for g in grads], str(hessian_det)


def _grobner_and_singularities(F: sp.Expr, xyz: tuple[sp.Symbol, ...]) -> tuple[list[str], list[dict]]:
    system = [F] + [sp.diff(F, s) for s in xyz]
    basis = sp.groebner(system, *xyz, order="lex")
    solutions = sp.solve(system, xyz, dict=True)
    return [str(p) for p in basis], [{str(k): str(v) for k, v in sol.items()} for sol in solutions]


def _symbolic_analysis(expr, parameter_t: float, budget: float) -> dict[str, Any]:
    """Exact symbolic invariants. Never raises: failures are reported in symbolic_status/symbolic_note."""
    result: dict[str, Any] = {
        "jacobian": [],
        "hessian_determinant": "",
        "grobner_basis": [],
        "exact_singularities": [],
        "symbolic_status": "complete",
        "symbolic_note": "",
    }
    x, y, z, t = sp.symbols("x y z t")
    xyz = (x, y, z)
    F = to_sympy(expr).subs(t, sp.Rational(repr(float(parameter_t))))

    try:
        result["jacobian"], result["hessian_determinant"] = run_with_timeout(
            _jacobian_and_hessian, F, xyz, timeout=budget
        )
    except ComputationTimeout:
        result.update(symbolic_status="timeout", symbolic_note="Jacobian/Hessian did not finish within the time budget.")
        return result
    except Exception:  # noqa: BLE001 - SymPy raises a wide variety of internal errors
        log.exception("Jacobian/Hessian computation failed")
        result.update(symbolic_status="failed", symbolic_note="Symbolic differentiation failed for this formula.")
        return result

    degree: int | None = polynomial_degree(expr)
    if degree is None:
        note = "F is not a polynomial, so the Gröbner basis and exact singular points were not computed."
        result.update(symbolic_status="partial", symbolic_note=note)
        result["exact_singularities"] = [{"error": note}]
        return result
    if degree > MAX_GROBNER_DEGREE:
        note = (
            f"F has total degree up to {degree}; exact Gröbner/singularity analysis is limited to degree "
            f"{MAX_GROBNER_DEGREE} because its cost grows doubly exponentially."
        )
        result.update(symbolic_status="partial", symbolic_note=note)
        result["exact_singularities"] = [{"error": note}]
        return result

    try:
        result["grobner_basis"], result["exact_singularities"] = run_with_timeout(
            _grobner_and_singularities, F, xyz, timeout=budget
        )
    except ComputationTimeout:
        note = f"The singular-locus system was too complex to solve exactly within {budget:g}s."
        result.update(symbolic_status="timeout", symbolic_note=note)
        result["exact_singularities"] = [{"error": note}]
    except Exception:  # noqa: BLE001
        log.exception("Gröbner/singularity computation failed")
        note = "Exact singularity analysis failed for this formula."
        result.update(symbolic_status="failed", symbolic_note=note)
        result["exact_singularities"] = [{"error": note}]
    return result


SYMBOLIC_ALGORITHM = (
    "Exact symbolic computation (sympy): gradient and Hessian determinant of F; lex Gröbner basis of "
    "<F, dF/dx, dF/dy, dF/dz> and its solutions, the singular points"
)
SURFACE_ALGORITHM = (
    "F sampled on a res^3 grid over [-bounds, bounds]^3 (numpy); zero level set by Marching Cubes "
    "(skimage.measure.marching_cubes); singularity score 1 / (1 + |grad F|) from the sampled gradient"
)


@timed
def generate_algebraic_variety(
    formula: str,
    res: int = 30,
    bounds: float = 3.0,
    parameter_t: float = 0.0,
    solve_timeout: float = DEFAULT_SOLVE_TIMEOUT,
) -> Result[dict[str, Any]]:
    """
    Extract the isosurface F(x, y, z) = 0 on [-bounds, bounds]^3 and compute symbolic invariants,
    giving each exact symbolic step at most ``solve_timeout`` seconds.

    The status is PARTIAL when a symbolic step timed out, failed or was not
    attempted; ``symbolic_status`` and ``symbolic_note`` in the value say which.
    Raises ValueError for malformed or disallowed formulas, and when the
    sampled box contains no surface.
    """
    if res < MIN_RESOLUTION:
        raise ValueError(f"The sampling resolution must be at least {MIN_RESOLUTION}.")
    try:
        expr = parse_expression(formula, VARIABLES)
    except ExpressionError as exc:
        raise ValueError(str(exc)) from None
    if res > MAX_RESOLUTION:
        return skipped(
            Provenance(SURFACE_ALGORITHM, Exactness.NUMERIC, "O(res^3)", libraries=libraries("numpy")),
            f"Varieties are sampled at most {MAX_RESOLUTION}^3 points (resolution {MAX_RESOLUTION}).",
        )

    symbolic = _symbolic_analysis(expr, parameter_t, solve_timeout)

    # --- Numeric isosurface ---------------------------------------------------
    axis = np.linspace(-bounds, bounds, res)
    X, Y, Z = np.meshgrid(axis, axis, axis, indexing="ij")
    V = np.broadcast_to(evaluate(expr, {"x": X, "y": Y, "z": Z, "t": float(parameter_t)}), X.shape)
    if not np.isfinite(V).any():
        raise ValueError("The formula is undefined everywhere inside the sampling box.")

    try:
        verts, faces, _normals, _values = marching_cubes(np.ascontiguousarray(V, dtype=float), level=0.0)
    except (ValueError, RuntimeError) as exc:
        raise ValueError("No zero-level surface found within the specified bounds.") from exc

    scale = (2.0 * bounds) / (res - 1)
    display_verts = (-bounds + verts * scale) * DISPLAY_SCALE

    # Singularity score: high where the sampled gradient |grad F| is small.
    grad_x, grad_y, grad_z = np.gradient(V)
    idx = np.clip(np.round(verts).astype(int), 0, res - 1)
    gx = grad_x[idx[:, 0], idx[:, 1], idx[:, 2]]
    gy = grad_y[idx[:, 0], idx[:, 1], idx[:, 2]]
    gz = grad_z[idx[:, 0], idx[:, 1], idx[:, 2]]
    raw_scores = 1.0 / (1.0 + np.sqrt(gx**2 + gy**2 + gz**2))
    raw_scores = np.nan_to_num(raw_scores, nan=0.0)
    lo, hi = float(np.min(raw_scores)), float(np.max(raw_scores))
    scores = (raw_scores - lo) / (hi - lo) if hi > lo else np.zeros_like(raw_scores)

    nodes = [
        {"id": i, "fx": float(v[0]), "fy": float(v[1]), "fz": float(v[2])}
        for i, v in enumerate(display_verts)
    ]
    faces_list = [[int(a), int(b), int(c)] for a, b, c in faces]
    edges_set: set[tuple[int, int]] = set()
    for a, b, c in faces_list:
        for p, q in ((a, b), (b, c), (c, a)):
            edges_set.add((p, q) if p < q else (q, p))

    libs = libraries("numpy", "scikit-image", "sympy")
    surface = Provenance(SURFACE_ALGORITHM, Exactness.NUMERIC, "O(res^3)", libraries=libs)
    exact = Provenance(SYMBOLIC_ALGORITHM, Exactness.EXACT, "doubly exponential in the degree (Gröbner)", libraries=libs)
    provenance = Provenance(
        f"{SURFACE_ALGORITHM}; {SYMBOLIC_ALGORITHM}; each symbolic step limited to {solve_timeout:g} s",
        Exactness.weakest(surface.exactness, exact.exactness),
        "O(res^3) numerically, plus the symbolic steps",
        libraries=libs,
        parts={
            "nodes": surface,
            "faces": surface,
            "edges": surface,
            "saliency_scores": surface,
            "jacobian": exact,
            "hessian_determinant": exact,
            "grobner_basis": exact,
            "exact_singularities": exact,
        },
    )
    complete = symbolic["symbolic_status"] == "complete"
    value = {
        "nodes": nodes,
        "faces": faces_list,
        "edges": [[a, b] for a, b in edges_set],
        "invariants": {"num_vertices": len(nodes), "num_faces": len(faces_list)},
        "saliency_scores": {i: float(s) for i, s in enumerate(scores)},
        **symbolic,
    }
    return Result(value, provenance, Status.OK if complete else Status.PARTIAL, symbolic["symbolic_note"])
