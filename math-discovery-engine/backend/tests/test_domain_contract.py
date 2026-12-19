"""
The domain plugin contract: registration rules, manifests, generated routes,
legacy aliases, the cache policy and the OpenAPI schema all follow from the
registry.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from mathcore.limits import COST_MODELS
from mde.app import CACHED_PATHS, app, successor_of
from mde.cache import math_cache
from mde.domains.contract import API_PREFIX, DomainPlugin, Workspace
from mde.domains.registry import BUILTIN_PLUGINS, DomainRegistry, domain_registry
from mde.errors import install_error_handlers
from mde.routes.compute import build_compute_router

PLUGINS = {plugin.id: plugin for plugin in BUILTIN_PLUGINS}
EXAMPLES = [
    pytest.param(plugin.id, example, id=f"{plugin.id}-{i}")
    for plugin in BUILTIN_PLUGINS
    for i, example in enumerate(plugin.examples)
]


class Echo(BaseModel):
    text: str


def _plugin(**overrides) -> DomainPlugin:
    fields = {
        "id": "echo",
        "name": "Echo",
        "summary": "Returns its input.",
        "category": "Testing",
        "input_model": Echo,
        "result_model": Echo,
        "compute": lambda payload: payload,
        "renderer": "invariants-table",
        "docs": "Test domain.",
    }
    return DomainPlugin(**(fields | overrides))


# --------------------------------------------------------------------------------------------
# Registration rules
# --------------------------------------------------------------------------------------------


def test_builtin_domains():
    assert len(domain_registry) == len(BUILTIN_PLUGINS) == 14
    assert [p.id for p in domain_registry] == [p.id for p in BUILTIN_PLUGINS]
    # Nine sidebar workspaces, in a strict order; the rest are used inside other views.
    workspaces = sorted((p.workspace.order, p.id) for p in BUILTIN_PLUGINS if p.workspace is not None)
    assert [i for _, i in workspaces] == [
        "surface", "graph", "knot", "circuit", "variety", "batch", "tda", "isomorphism", "polynomials",
    ]
    assert len({order for order, _ in workspaces}) == len(workspaces)


@pytest.mark.parametrize("plugin", BUILTIN_PLUGINS, ids=lambda p: p.id)
def test_every_builtin_plugin_is_complete(plugin):
    assert plugin.examples, "every domain ships at least one example"
    assert plugin.summary.strip() and plugin.docs.strip()
    assert plugin.endpoint == f"{API_PREFIX}/domains/{plugin.id}"
    if plugin.cost_model is not None:
        assert plugin.cost_model in COST_MODELS


def test_ids_must_be_unique():
    registry = DomainRegistry([_plugin()])
    with pytest.raises(ValueError, match="already registered"):
        registry.register(_plugin())


def test_legacy_paths_must_be_unique():
    registry = DomainRegistry([_plugin(legacy_path="/api/echo")])
    with pytest.raises(ValueError, match="already served"):
        registry.register(_plugin(id="echo-two", legacy_path="/api/echo"))


@pytest.mark.parametrize("bad_id", ["", "x", "Echo", "has space", "under_score", "-lead", "a" * 41])
def test_ids_are_short_lowercase_slugs(bad_id):
    with pytest.raises(ValueError, match="lowercase"):
        _plugin(id=bad_id)


def test_cost_model_must_exist():
    with pytest.raises(ValueError, match="unknown cost model"):
        _plugin(cost_model="no.such.model")


def test_examples_must_validate_against_the_input_model():
    with pytest.raises(ValueError):
        _plugin(examples=({"wrong": 1},))


def test_cached_paths_cover_cacheable_domains_and_their_legacy_paths():
    registry = DomainRegistry([
        _plugin(legacy_path="/api/echo"),
        _plugin(id="sampled", legacy_path="/api/sampled", cacheable=False),
    ])
    assert registry.cached_paths() == {f"{API_PREFIX}/domains/echo": f"{API_PREFIX}/domains/echo",
                                       "/api/echo": f"{API_PREFIX}/domains/echo"}
    assert registry.legacy_successors() == {"/api/echo": f"{API_PREFIX}/domains/echo",
                                            "/api/sampled": f"{API_PREFIX}/domains/sampled"}


# --------------------------------------------------------------------------------------------
# Manifests
# --------------------------------------------------------------------------------------------


def test_manifest_list(client):
    response = client.get(f"{API_PREFIX}/domains")
    assert response.status_code == 200
    manifests = response.json()
    assert [m["id"] for m in manifests] == [p.id for p in BUILTIN_PLUGINS]
    for manifest in manifests:
        plugin = PLUGINS[manifest["id"]]
        assert manifest["endpoint"] == plugin.endpoint
        assert manifest["input_schema"] == plugin.input_model.model_json_schema()
        assert manifest["result_schema"] == plugin.result_model.model_json_schema()
        assert manifest["examples"] == [dict(e) for e in plugin.examples]
        assert (manifest["workspace"] is None) == (plugin.workspace is None)


def test_manifest_carries_the_measured_cost(client):
    manifest = client.get(f"{API_PREFIX}/domains/polynomials").json()
    model = COST_MODELS["graph.polynomials"]
    assert manifest["cost"]["hard_limit"] == model.hard_limit == 60
    assert manifest["cost"]["measured_range"] == list(model.calibrated)
    assert 0 < manifest["cost"]["seconds_at_limit"] < 5
    assert manifest["workspace"]["label"] == "Graph Polynomials"
    assert client.get(f"{API_PREFIX}/domains/circuit").json()["cost"] is None


def test_unknown_domain_is_404(client):
    response = client.get(f"{API_PREFIX}/domains/no-such-domain")
    assert response.status_code == 404
    assert "no-such-domain" in response.json()["detail"]


# --------------------------------------------------------------------------------------------
# Generated routes
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("domain_id", "example"), EXAMPLES)
def test_every_example_computes(client, domain_id, example):
    plugin = PLUGINS[domain_id]
    response = client.post(plugin.endpoint, json=example)
    assert response.status_code == 200, response.text
    plugin.result_model.model_validate(response.json())


@pytest.mark.parametrize("plugin", [p for p in BUILTIN_PLUGINS if p.legacy_path], ids=lambda p: p.id)
def test_legacy_alias_returns_the_same_body_and_names_its_successor(client, plugin):
    example = plugin.examples[0]
    current = client.post(plugin.endpoint, json=example)
    legacy = client.post(plugin.legacy_path, json=example)
    assert legacy.status_code == current.status_code == 200
    if plugin.cacheable:  # sampled domains differ from call to call
        assert legacy.content == current.content
    assert legacy.headers["Deprecation"] == "true"
    assert legacy.headers["Link"] == f'<{plugin.endpoint}>; rel="successor-version"'
    assert "Deprecation" not in current.headers


@pytest.mark.parametrize(
    ("path", "successor"),
    [
        ("/api/narrate", "/api/v1/narrate"),
        ("/api/domains", "/api/v1/domains"),
        ("/api/sessions/abc", "/api/v1/sessions/abc"),
        ("/api/process-object", "/api/v1/domains/graph"),
        ("/api/frontiers/ricci", "/api/v1/domains/ricci"),
        ("/api/v1/narrate", None),
        ("/health", None),
        ("/apiary", None),
    ],
)
def test_successor_paths(path, successor):
    assert successor_of(path) == successor


def test_service_routes_answer_on_both_prefixes(client):
    current = client.get(f"{API_PREFIX}/cache/stats")
    legacy = client.get("/api/cache/stats")
    assert current.status_code == legacy.status_code == 200
    assert legacy.headers["Link"] == f'<{API_PREFIX}/cache/stats>; rel="successor-version"'


def test_user_errors_are_400_with_the_message(client):
    response = client.post(f"{API_PREFIX}/domains/knot", json={"formula": "figure-eight"})
    assert response.status_code == 400
    assert "Expected T_p_q" in response.json()["detail"]
    response = client.post(f"{API_PREFIX}/domains/polynomials", json={"input_type": "formula", "raw_data": "P_61"})
    assert response.status_code == 400
    assert "limited to 60 vertices" in response.json()["detail"]


def test_request_validation_is_422(client):
    response = client.post(f"{API_PREFIX}/domains/tda", json={"num_points": 10**9})
    assert response.status_code == 422


def _isolated_client(plugin: DomainPlugin) -> TestClient:
    test_app = FastAPI()
    install_error_handlers(test_app)
    test_app.include_router(build_compute_router(DomainRegistry([plugin])))
    return TestClient(test_app, raise_server_exceptions=False)


def test_a_result_that_breaks_its_own_schema_is_an_internal_error():
    def broken(_payload):
        return Echo.model_validate({"text": None})  # raises pydantic.ValidationError, a ValueError subclass

    response = _isolated_client(_plugin(compute=broken)).post(f"{API_PREFIX}/domains/echo", json={"text": "hi"})
    assert response.status_code == 500
    assert "error_id" in response.json()


def test_unexpected_exceptions_are_internal_errors_without_details():
    def explode(_payload):
        raise RuntimeError("secret")

    response = _isolated_client(_plugin(compute=explode)).post(f"{API_PREFIX}/domains/echo", json={"text": "hi"})
    assert response.status_code == 500 and "secret" not in response.text


def test_a_registered_plugin_is_served_with_its_legacy_alias():
    client = _isolated_client(_plugin(legacy_path="/api/echo"))
    assert client.post(f"{API_PREFIX}/domains/echo", json={"text": "hi"}).json() == {"text": "hi"}
    assert client.post("/api/echo", json={"text": "hi"}).json() == {"text": "hi"}


# --------------------------------------------------------------------------------------------
# Cache policy
# --------------------------------------------------------------------------------------------


def test_cache_policy_is_derived_from_the_registry():
    for plugin in BUILTIN_PLUGINS:
        assert (plugin.endpoint in CACHED_PATHS) == plugin.cacheable
        if plugin.legacy_path:
            assert (plugin.legacy_path in CACHED_PATHS) == plugin.cacheable
    # The frontier domains are cached now; the sampled batch is not.
    assert {"/api/v1/domains/ihara", "/api/frontiers/tropical"} <= set(CACHED_PATHS)
    assert "/api/v1/domains/batch" not in CACHED_PATHS


def test_current_and_legacy_paths_share_cache_entries(client):
    math_cache.clear()
    body = {"formula": "x**3 + y**3 - 1"}
    first = client.post(f"{API_PREFIX}/domains/tropical", json=body)
    second = client.post("/api/frontiers/tropical", json=body)
    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"
    assert first.content == second.content
    assert second.headers["Deprecation"] == "true"


def test_cache_hits_carry_cors_headers(client):
    """A cache hit used to skip the CORS middleware, so browsers rejected every repeated computation."""
    from mde.config import settings

    origin = settings.cors_origins[0]
    body = {"formula": "T_7_2"}
    first = client.post(f"{API_PREFIX}/domains/knot", json=body, headers={"Origin": origin})
    second = client.post(f"{API_PREFIX}/domains/knot", json=body, headers={"Origin": origin})
    assert second.headers["X-Cache"] == "HIT"
    for response in (first, second):
        assert response.headers["access-control-allow-origin"] == origin


def test_sampled_domains_are_not_cached(client):
    response = client.post(f"{API_PREFIX}/domains/batch", json={"num_samples": 3})
    assert response.status_code == 200 and "X-Cache" not in response.headers


# --------------------------------------------------------------------------------------------
# OpenAPI
# --------------------------------------------------------------------------------------------


def test_openapi_lists_v1_routes_only_with_stable_operation_ids():
    spec = app.openapi()
    paths = spec["paths"]
    assert all(path.startswith(f"{API_PREFIX}/") or path == "/health" for path in paths)
    operation_ids = [op["operationId"] for item in paths.values() for op in item.values()]
    assert len(operation_ids) == len(set(operation_ids))
    for plugin in BUILTIN_PLUGINS:
        operation = paths[plugin.endpoint]["post"]
        assert operation["operationId"] == plugin.operation_id
        assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(
            plugin.input_model.__name__
        )
        assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
            plugin.result_model.__name__
        )


# --------------------------------------------------------------------------------------------
# The tenth domain, end to end
# --------------------------------------------------------------------------------------------

PETERSEN = PLUGINS["polynomials"].examples[0]


def test_polynomials_of_the_petersen_graph(client):
    body = client.post(f"{API_PREFIX}/domains/polynomials", json=PETERSEN).json()
    assert body["status"] == "ok" and body["exactness"] == "exact"
    assert body["spanning_trees"] == "2000"
    assert body["chromatic_number"] == 3
    factors = {(f["factor"], f["multiplicity"]) for f in body["characteristic_polynomial"]["factors"]}
    assert factors == {("x - 3", 1), ("x - 1", 5), ("x + 2", 4)}


def test_polynomials_partial_when_a_block_is_too_large(client):
    # The 4 x 4 grid is 2-connected with 16 vertices, neither a cycle nor a clique.
    body = client.post(f"{API_PREFIX}/domains/polynomials", json={"input_type": "formula", "raw_data": "G_4_4"}).json()
    assert body["status"] == "partial"
    assert body["chromatic_polynomial"] is None and body["chromatic_number"] is None
    assert "15 vertices" in body["note"]
    assert body["spanning_trees"] == "100352"  # the 4 x 4 grid graph has 100352 spanning trees


def test_workspace_dataclass_is_exposed_verbatim(client):
    manifest = client.get(f"{API_PREFIX}/domains/graph").json()
    assert manifest["workspace"] == Workspace(
        label="Combinatorics", subtitle="Graphs & Networks", icon="⬡", color="#D19E4A", order=20
    ).__dict__
