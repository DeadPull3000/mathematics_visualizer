"""Weisfeiler-Lehman colour refinement & exact graph isomorphism routes."""

from __future__ import annotations

import networkx as nx
from fastapi import APIRouter, HTTPException, status

from mathcore.graph.isomorphism import compute_wl_test, exact_isomorphism
from mathcore.graph.parsing import parse_edge_list, parse_formula
from mde.models.wl import WLRequest, WLResponse

router = APIRouter(tags=["Graph Theory"])


def _parse_graph(text: str) -> nx.Graph:
    """Formula notation first (K_5, C_6, ...), then edge list. Raises ValueError with both reasons."""
    try:
        return parse_formula(text)
    except ValueError as formula_error:
        try:
            return parse_edge_list(text)
        except ValueError as edge_error:
            raise ValueError(
                f"Could not read {text.strip()[:60]!r} as a graph formula ({formula_error}) "
                f"or as an edge list ({edge_error})."
            ) from None


@router.post(
    "/api/process-wl",
    response_model=WLResponse,
    summary="1-Weisfeiler-Lehman colour refinement plus an exact isomorphism verdict",
    status_code=status.HTTP_200_OK,
)
def process_wl(payload: WLRequest) -> WLResponse:
    """
    Runs joint 1-WL refinement on two graphs. If WL separates them they are
    certainly non-isomorphic; if not, the exact VF2++ verdict decides.
    """
    try:
        g1 = _parse_graph(payload.formula1)
        g2 = _parse_graph(payload.formula2)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    steps1, steps2, indistinguishable = compute_wl_test(g1, g2).unwrap()
    exact = exact_isomorphism(g1, g2, indistinguishable)
    # A skipped exact check (graphs too large) has no verdict; its note says why.
    verdict = exact.value.isomorphic if exact.value is not None else None
    method = exact.value.reason if exact.value is not None else exact.note

    return WLResponse(
        graph1_nodes=[{"id": n} for n in g1.nodes()],
        graph1_edges=[[u, v] for u, v in g1.edges()],
        graph2_nodes=[{"id": n} for n in g2.nodes()],
        graph2_edges=[[u, v] for u, v in g2.edges()],
        wl_steps1=steps1,
        wl_steps2=steps2,
        wl_indistinguishable=indistinguishable,
        is_isomorphic=verdict,
        isomorphism_method=method,
    )
