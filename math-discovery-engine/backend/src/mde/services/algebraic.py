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

from mde.config import settings
from mde.expressions import ExpressionError, evaluate, parse_expression, polynomial_degree, to_sympy
from mde.timeouts import ComputationTimeout, run_with_timeout

log = logging.getLogger("math-engine.algebraic")

VARIABLES = ("x", "y", "z", "t")
# Gröbner bases are doubly exponential in the worst case; beyond this total degree we do not attempt them.
MAX_GROBNER_DEGREE = 8
DISPLAY_SCALE = 20.0


def _jacobian_and_hessian(F: sp.Expr, xyz: tuple[sp.Symbol, ...]) -> tuple[list[str], str]:
    grads = [sp.diff(F, s) for s in xyz]
    hessian_det = sp.det(sp.hessian(F, xyz))
    return [str(g) for g in grads], str(hessian_det)


def _grobner_and_singularities(F: sp.Expr, xyz: tuple[sp.Symbol, ...]) -> tuple[list[str], list[dict]]:
    system = [F] + [sp.diff(F, s) for s in xyz]
    basis = sp.groebner(system, *xyz, order="lex")
    solutions = sp.solve(system, xyz, dict=True)
    return [str(p) for p in basis], [{str(k): str(v) for k, v in sol.items()} for sol in solutions]


def _symbolic_analysis(expr, parameter_t: float) -> dict[str, Any]:
    """Exact symbolic invariants. Never raises: failures are reported in symbolic_status/symbolic_note."""
    result: dict[str, Any] = {
        "jacobian": [],
        "hessian_determinant": "",
        "grobner_basis": [],
        "exact_singularities": [],
        "symbolic_status": "complete",
        "symbolic_note": "",
    }
    budget = settings.algebraic_solve_timeout_sec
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


def generate_algebraic_variety(formula: str, res: int = 30, bounds: float = 3.0, parameter_t: float = 0.0) -> dict:
    """
    Extract the isosurface F(x, y, z) = 0 on [-bounds, bounds]^3 and compute symbolic invariants.
    Raises ValueError (-> HTTP 400) for malformed or disallowed formulas.
    """
    try:
        expr = parse_expression(formula, VARIABLES)
    except ExpressionError as exc:
        raise ValueError(str(exc)) from None

    symbolic = _symbolic_analysis(expr, parameter_t)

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

    return {
        "nodes": nodes,
        "faces": faces_list,
        "edges": [[a, b] for a, b in edges_set],
        "invariants": {"num_vertices": len(nodes), "num_faces": len(faces_list)},
        "saliency_scores": {i: float(s) for i, s in enumerate(scores)},
        **symbolic,
    }
