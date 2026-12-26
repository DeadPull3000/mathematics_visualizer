"""Request ids, logs, metrics, and unexpected errors a browser can read."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from mde import observability
from mde.app import app
from mde.config import settings
from mde.domains.registry import domain_registry
from mde.observability import JsonFormatter, configure_tracing

GRAPH = "/api/v1/domains/graph"
ORIGIN = {"Origin": "http://localhost:3000"}


def sample(client, name, **labels):
    """The value of one sample of /metrics, 0 if it is not there yet."""
    for family in text_string_to_metric_families(client.get("/metrics").text):
        for item in family.samples:
            if item.name == name and labels.items() <= item.labels.items():
                return item.value
    return 0.0


def test_request_ids(client):
    assert client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"
    generated = {client.get("/health").headers["X-Request-ID"] for _ in range(2)}
    assert len(generated) == 2
    # Anything that could forge a log line or is oversized is replaced.
    for bad in ("a b", "x" * 65, "a;b"):
        assert client.get("/health", headers={"X-Request-ID": bad}).headers["X-Request-ID"] != bad


def test_log_lines_carry_the_request_id_and_no_user_input(client, caplog):
    handler_filter = observability._RequestIdFilter()
    caplog.handler.addFilter(handler_filter)
    try:
        with caplog.at_level(logging.INFO, logger="math-engine.http"):
            client.get("/api/v1/sessions/secret-looking-id", headers={"X-Request-ID": "trace-me"})
    finally:
        caplog.handler.removeFilter(handler_filter)
    record = next(r for r in caplog.records if r.name == "math-engine.http")
    entry = json.loads(JsonFormatter().format(record))
    assert entry["request_id"] == "trace-me" and entry["status"] == 404
    assert entry["route"] == "/api/v1/sessions/{session_id}"
    assert "secret-looking-id" not in json.dumps(entry)


def test_json_logs_stay_on_one_line():
    record = logging.LogRecord("x", logging.ERROR, "f", 1, "first\nsecond", (), None)
    text = JsonFormatter().format(record)
    assert "\n" not in text and json.loads(text)["message"] == "first\nsecond"


def test_metrics_count_requests_and_computations(client):
    body = {"input_type": "formula", "raw_data": "C_17"}
    names = ("computed", "cached", "invalid")
    before = {n: sample(client, "mde_computations_total", domain="graph", outcome=n) for n in names}
    ok = sample(client, "mde_http_requests_total", route=GRAPH, status="200")
    assert client.post(GRAPH, json=body).status_code == 200
    assert client.post(GRAPH, json=body).status_code == 200
    assert client.post(GRAPH, json=body | {"raw_data": "nonsense"}).status_code == 400
    after = {n: sample(client, "mde_computations_total", domain="graph", outcome=n) for n in names}
    assert {n: after[n] - before[n] for n in names} == {"computed": 1, "cached": 1, "invalid": 1}
    assert sample(client, "mde_http_requests_total", route=GRAPH, status="200") - ok == 2
    assert sample(client, "mde_compute_seconds_count", domain="graph") >= 1
    assert sample(client, "mde_cache_entries") >= 1


def test_unknown_paths_and_methods_share_one_label(client):
    for i in range(3):
        client.get(f"/no/such/path/{i}")
    client.request("BREW", "/coffee")
    text = client.get("/metrics").text
    assert "/no/such" not in text and "BREW" not in text
    assert sample(client, "mde_http_requests_total", route="unmatched", method="OTHER") >= 1


def test_metrics_can_be_turned_off(client, monkeypatch):
    monkeypatch.setattr(settings, "metrics", False)
    assert client.get("/metrics").status_code == 404


def test_a_browser_can_read_unexpected_errors(monkeypatch):
    def broken(payload):
        raise RuntimeError("secret detail")

    monkeypatch.setitem(domain_registry.get("graph").__dict__, "compute", broken)
    with TestClient(app) as client:
        response = client.post(GRAPH, json={"input_type": "formula", "raw_data": "C_19"}, headers=ORIGIN)
        assert response.status_code == 500 and "secret" not in response.text
        assert response.json()["error_id"] in response.json()["detail"]
        assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]
        assert response.headers["X-Request-ID"]
        assert sample(client, "mde_computations_total", domain="graph", outcome="error") >= 1


def test_spans_nest_and_continue_the_callers_trace(client, monkeypatch):
    pytest.importorskip("opentelemetry.sdk")
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(observability, "_tracer", provider.get_tracer("test"))
    trace_id = "0af7651916cd43dd8448eb211c80319c"
    client.post(GRAPH, json={"input_type": "formula", "raw_data": "C_23"},
                headers={"traceparent": f"00-{trace_id}-b7ad6b7169203331-01"})
    spans = {s.name: s for s in exporter.get_finished_spans()}
    request, compute = spans[f"POST {GRAPH}"], spans["compute graph"]
    assert format(request.context.trace_id, "032x") == trace_id
    assert compute.parent.span_id == request.context.span_id
    assert request.attributes["http.response.status_code"] == 200


def test_tracing_without_the_extra_says_so(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "opentelemetry.exporter.otlp.proto.http.trace_exporter", None)
    with pytest.raises(RuntimeError, match="otel"):
        configure_tracing("http://localhost:4318/v1/traces")
