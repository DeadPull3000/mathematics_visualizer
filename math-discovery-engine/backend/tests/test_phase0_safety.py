"""
Phase 0 regression suite, HTTP half: security and mathematical correctness as
seen through the API.

Each test pins down one finding from docs/AUDIT-AND-ARCHITECTURE.md so it
cannot silently come back. The half that tests the mathematics directly is
in mathcore/tests/test_regressions.py.
"""

from __future__ import annotations

import inspect
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from mde.app import app
from mde.cache import math_cache

# --------------------------------------------------------------------------------------------
# 0.1  No user formula reaches eval (was: RCE via sympy.sympify)
# --------------------------------------------------------------------------------------------

# The same payloads as mathcore/tests/test_regressions.py, sent through every endpoint that takes a formula.
INJECTIONS = [
    "__import__('os').system('echo pwned')",
    "__import__('sys').version_info[0]",
    "open('secrets.txt').read()",
    "x.__class__.__bases__",
    "(lambda: 1)()",
    "[c for c in ()]",
    "getattr(x, 'real')",
    "exec('1')",
    "x if y else z",
    "'abc'",
    "sin(x, y)",
    "sin(x=1)",
]


@pytest.mark.parametrize("payload", INJECTIONS)
def test_algebraic_endpoint_rejects_code(client, payload):
    assert client.post("/api/process-algebraic", json={"formula": payload, "resolution": 12}).status_code == 400


@pytest.mark.parametrize("payload", INJECTIONS)
def test_tropical_endpoint_rejects_code(client, payload):
    assert client.post("/api/frontiers/tropical", json={"formula": payload}).status_code == 400


@pytest.mark.parametrize("payload", INJECTIONS[:4])
def test_manifold_custom_expressions_reject_code(client, payload):
    body = {"shape": "Custom", "expr_x": payload, "expr_y": "v", "expr_z": "u", "u_min": 0, "u_max": 1, "v_min": 0, "v_max": 1}
    assert client.post("/api/process-manifold", json=body).status_code == 400


def test_injected_code_has_no_side_effect(client, tmp_path):
    marker = tmp_path / "pwned.txt"
    payload = f"__import__('pathlib').Path(r'{marker}').write_text('x')"
    client.post("/api/process-algebraic", json={"formula": payload, "resolution": 12})
    client.post("/api/frontiers/tropical", json={"formula": payload})
    assert not marker.exists()


def test_algebraic_still_finds_cone_apex(client):
    data = client.post("/api/process-algebraic", json={"formula": "x^2 + y^2 - z^2", "resolution": 15}).json()
    assert data["symbolic_status"] == "complete"
    assert {"x": "0", "y": "0", "z": "0"} in data["exact_singularities"]


def test_algebraic_reports_skipped_symbolic_analysis(client):
    data = client.post("/api/process-algebraic", json={"formula": "sin(x) + y^2 + z^2 - 1", "resolution": 15}).json()
    assert data["symbolic_status"] == "partial"
    assert data["grobner_basis"] == []
    assert "not a polynomial" in data["symbolic_note"]


# --------------------------------------------------------------------------------------------
# 0.2  WL never claims isomorphism it has not proved
# --------------------------------------------------------------------------------------------


def test_wl_endpoint_reports_c6_vs_two_triangles_correctly(client):
    data = client.post("/api/process-wl", json={"formula1": "C_6", "formula2": "0 1\n1 2\n2 0\n3 4\n4 5\n5 3"}).json()
    assert data["wl_indistinguishable"] is True
    assert data["is_isomorphic"] is False


def test_wl_endpoint_confirms_true_isomorphism(client):
    data = client.post("/api/process-wl", json={"formula1": "C_6", "formula2": "0 3\n3 1\n1 4\n4 2\n2 5\n5 0"}).json()
    assert data["wl_indistinguishable"] is True and data["is_isomorphic"] is True


# --------------------------------------------------------------------------------------------
# 0.3  Saliency is deterministic and never silently all-zero
# --------------------------------------------------------------------------------------------


def test_topology_endpoint_reports_saliency_method(client):
    topology = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "B_4_2"}).json()["topology"]
    assert "random-walk" in topology["saliency_method"]
    assert max(topology["saliency_scores"].values()) == 1.0


# --------------------------------------------------------------------------------------------
# 0.4  Failures are reported, never converted into plausible values
# --------------------------------------------------------------------------------------------


def test_homology_failure_is_reported_not_guessed(monkeypatch, client):
    def boom(*_args, **_kwargs):
        raise np.linalg.LinAlgError("forced")
    monkeypatch.setattr("mathcore.graph.homology.invariant_factors", boom)
    # The response cache must neither answer this request nor keep the degraded result for later tests.
    math_cache.clear()
    try:
        response = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "K_5"})
    finally:
        math_cache.clear()
    topology = response.json()["topology"]
    assert topology["homology_status"] == "failed" and topology["betti_numbers"] is None
    assert topology["homology_note"] == "Exact homology computation failed for this graph."


def test_torus_link_is_not_reported_as_a_knot(client):
    response = client.post("/api/process-knot", json={"formula": "T_2_4"})
    assert response.status_code == 400 and "link" in response.json()["detail"]


# --------------------------------------------------------------------------------------------
# Circuit precedence (was: borrowed Python precedence, so AND XOR parsed wrongly)
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("formula", ["a b", "(a & b", "a &", "& a", "a $ b", "(" * 150 + "a" + ")" * 150])
def test_circuit_malformed_input_is_400(client, formula):
    assert client.post("/api/process-circuit", json={"formula": formula}).status_code == 400


# --------------------------------------------------------------------------------------------
# 0.5 / 0.6  Inputs are bounded before work begins
# --------------------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "path, body",
    [
        ("/api/process-algebraic", {"formula": "x", "resolution": 2000}),
        ("/api/process-algebraic", {"formula": "x" * 5000}),
        ("/api/process-tda", {"num_points": 10**6}),
        ("/api/process-batch", {"num_samples": 10**6}),
        ("/api/process-manifold", {"shape": "Sphere", "resolution": 1000}),
        ("/api/process-manifold", {"shape": "Klein"}),
        ("/api/frontiers/ricci", {"raw_data": "0 1", "alpha": 1.5}),
        ("/api/gnn-inspect", {"nodes": list(range(10_000)), "edges": []}),
        ("/api/process-circuit", {"formula": "a|" * 5000 + "a"}),
        ("/api/process-object", {"input_type": "edge_list", "raw_data": "0 1\n" * 300_000}),
    ],
)
def test_oversized_requests_are_rejected(client, path, body):
    assert client.post(path, json=body).status_code == 422


def test_dense_graph_endpoint_reports_skipped_homology(client):
    start = time.perf_counter()
    response = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "K_25"})
    assert response.status_code == 200 and time.perf_counter() - start < 5
    topology = response.json()["topology"]
    assert topology["homology_status"] == "skipped" and topology["betti_numbers"] is None


# --------------------------------------------------------------------------------------------
# 0.7  No CPU work on the event loop
# --------------------------------------------------------------------------------------------

def test_no_async_route_handlers_except_streaming_and_the_runtime():
    """
    An async handler runs on the event loop, so CPU work there stalls every request. The only async handlers
    are the streams and the routes that hand their work to mde.runtime (computations and jobs).
    """
    from mde.domains.registry import domain_registry

    runtime_paths = {plugin.endpoint for plugin in domain_registry}
    runtime_paths |= {plugin.legacy_path for plugin in domain_registry if plugin.legacy_path}
    runtime_paths |= {"/api/v1/jobs", "/api/v1/jobs/{job_id}", "/api/v1/jobs/{job_id}/events", "/api/v1/runtime"}
    async_routes = {
        route.path for route in app.routes
        if getattr(route, "endpoint", None) is not None and inspect.iscoroutinefunction(route.endpoint)
        and route.path.startswith(("/api", "/health"))
    }
    assert async_routes - runtime_paths == {"/api/stream-batch", "/api/v1/stream-batch"}


# --------------------------------------------------------------------------------------------
# 0.8  Internal errors expose a reference id, never exception text
# --------------------------------------------------------------------------------------------

def test_internal_errors_do_not_leak_details(monkeypatch):
    import mde.domains.graph

    def explode(_graph):
        raise RuntimeError(r"secret internal detail C:\srv\engine\topology.py")
    monkeypatch.setattr(mde.domains.graph, "compute_full_topology", explode)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "C_5"})
    assert response.status_code == 500
    body = response.json()
    assert "secret" not in response.text and "topology.py" not in response.text
    assert len(body["error_id"]) == 12 and body["error_id"] in body["detail"]


def test_narrator_handles_skipped_homology(client):
    result = client.post("/api/process-object", json={"input_type": "formula", "raw_data": "K_25"}).json()
    response = client.post("/api/narrate", json={"domain": "topology", "invariants": result})
    assert response.status_code == 200
    assert "not computed" in response.json()["summary"]
