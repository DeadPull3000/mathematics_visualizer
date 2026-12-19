"""Request limits (413, 429), response headers, and their order relative to CORS."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from mde.app import app as real_app
from mde.config import settings
from mde.middleware import BodySizeLimit, RateLimit, ResponseHeaders, TokenBuckets

ORIGIN = "http://localhost:3000"


def small_app(*, max_bytes: int = 1024, per_minute: float = 0, burst: int = 2) -> FastAPI:
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request) -> dict:
        return {"length": len(await request.body())}

    @app.post("/model")
    def model(payload: dict) -> dict:
        return {"keys": len(payload)}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    app.add_middleware(ResponseHeaders, successor_of=lambda path: "/new" if path == "/echo" else None)
    app.add_middleware(BodySizeLimit, max_bytes=max_bytes)
    app.add_middleware(RateLimit, per_minute=per_minute, burst=burst)
    app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN], allow_methods=["*"], allow_headers=["*"],
                       expose_headers=["Retry-After"])
    return app


def test_bodies_over_the_limit_are_refused_by_their_declared_length():
    client = TestClient(small_app(max_bytes=1024))
    assert client.post("/echo", content=b"x" * 1024).json() == {"length": 1024}
    refused = client.post("/echo", content=b"x" * 1025, headers={"Origin": ORIGIN})
    assert refused.status_code == 413 and "1024-byte" in refused.json()["detail"]
    assert refused.headers["access-control-allow-origin"] == ORIGIN


def test_chunked_bodies_over_the_limit_are_refused_while_reading():
    client = TestClient(small_app(max_bytes=1024))

    def chunks():  # type: ignore[no-untyped-def]
        for _ in range(4):
            yield b"x" * 400

    assert client.post("/echo", content=chunks()).status_code == 413
    # A model route reads the body through FastAPI, which would otherwise turn the error into a 400.
    assert client.post("/model", content=chunks(), headers={"content-type": "application/json"}).status_code == 413


def test_the_real_app_limits_bodies(client):
    response = client.post("/api/v1/domains/polynomials", content=b"x" * (settings.max_body_bytes + 1),
                           headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_clients_over_the_rate_are_told_when_to_retry():
    client = TestClient(small_app(per_minute=60, burst=2))
    assert [client.post("/echo").status_code for _ in range(2)] == [200, 200]
    refused = client.post("/echo", headers={"Origin": ORIGIN})
    assert refused.status_code == 429 and refused.headers["Retry-After"] == "1"
    assert refused.headers["access-control-allow-origin"] == ORIGIN  # browsers can read why
    # Health checks and CORS preflights are not counted.
    assert client.get("/health").status_code == 200
    preflight = client.options("/echo", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 200


def test_rate_limiting_can_be_turned_off():
    client = TestClient(small_app(per_minute=0, burst=1))
    assert {client.post("/echo").status_code for _ in range(10)} == {200}


def test_token_buckets_refill_at_the_rate_and_keep_separate_clients():
    now = [0.0]
    buckets = TokenBuckets(rate=1.0, capacity=2, clock=lambda: now[0])
    assert [buckets.take("a"), buckets.take("a")] == [0, 0]
    assert buckets.take("a") == 1.0
    assert buckets.take("b") == 0  # another client has its own bucket
    now[0] = 1.5
    assert buckets.take("a") == 0
    assert 0 < buckets.take("a") <= 1


def test_token_buckets_forget_the_least_recent_clients():
    buckets = TokenBuckets(rate=1.0, capacity=1, max_keys=2, clock=lambda: 0.0)
    for key in "abc":
        buckets.take(key)
    assert list(buckets._buckets) == ["b", "c"]


def test_response_headers_time_and_deprecate():
    client = TestClient(small_app())
    response = client.post("/echo")
    assert float(response.headers["X-Process-Time-Ms"]) >= 0
    assert response.headers["Deprecation"] == "true" and response.headers["Link"] == '</new>; rel="successor-version"'
    assert "Deprecation" not in client.post("/model", json={}).headers


def test_the_real_app_exposes_runtime_headers_to_browsers():
    with TestClient(real_app) as client:
        response = client.post("/api/v1/domains/knot", json={"formula": "T_3_2"}, headers={"Origin": ORIGIN})
    exposed = {h.strip().lower() for h in response.headers["access-control-expose-headers"].split(",")}
    assert {"retry-after", "x-cache", "x-result-complete"} <= exposed
