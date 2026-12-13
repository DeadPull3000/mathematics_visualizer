"""
Mathematical Frontiers Routes
=============================
Ihara zeta function, Ollivier-Ricci curvature and tropical geometry,
served under /api/frontiers/*.
"""

from __future__ import annotations

from collections.abc import Callable

import networkx as nx
from fastapi import APIRouter, HTTPException, status

from mathcore.frontiers.ihara import compute_ihara_zeta
from mathcore.frontiers.ricci import compute_ollivier_ricci
from mathcore.frontiers.tropical import analyze_tropical_curve
from mathcore.graph.parsing import parse_edge_list, parse_formula, parse_json
from mde.models.frontiers import (
    IharaRequest,
    IharaResponse,
    RicciRequest,
    RicciResponse,
    TropicalRequest,
    TropicalResponse,
)

router = APIRouter(prefix="/api/frontiers", tags=["Mathematical Frontiers"])

_PARSERS: dict[str, Callable[[str], nx.Graph]] = {
    "edge_list": parse_edge_list,
    "formula": parse_formula,
    "json": parse_json,
}


def _bad_request(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/ihara",
    response_model=IharaResponse,
    summary="Compute Ihara Zeta function, Bass determinant, and Ramanujan certificate",
)
def get_ihara_zeta(payload: IharaRequest) -> IharaResponse:
    try:
        graph = _PARSERS[payload.input_type](payload.raw_data)
        return IharaResponse(**compute_ihara_zeta(graph).unwrap())
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.post(
    "/ricci",
    response_model=RicciResponse,
    summary="Compute discrete Ollivier-Ricci curvature on graph edges",
)
def get_ollivier_ricci(payload: RicciRequest) -> RicciResponse:
    try:
        graph = _PARSERS[payload.input_type](payload.raw_data)
        return RicciResponse(**compute_ollivier_ricci(graph, alpha=payload.alpha).unwrap())
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.post(
    "/tropical",
    response_model=TropicalResponse,
    summary="Analyze algebraic curve via Newton polygon and tropical corner locus",
)
def get_tropical_analysis(payload: TropicalRequest) -> TropicalResponse:
    try:
        return TropicalResponse(**analyze_tropical_curve(payload.formula).unwrap())
    except ValueError as exc:
        raise _bad_request(exc) from exc
