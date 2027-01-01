"""
Jobs and the synchronous routes' runtime behaviour over HTTP: 202 and polling,
Server-Sent Events, cancellation, failures, 503 and 504, and the result cache.
Computations run on threads here (conftest); test_runtime.py covers processes.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator

import pytest

import mde.domains.polynomials
from mde.cache import math_cache
from mde.config import settings
from mde.domains.registry import domain_registry
from mde.runtime.jobs import JobStore
from mde.runtime.pool import InlineRunner
from mde.runtime.state import get_runner, set_job_store, set_runner

JOBS = "/api/v1/jobs"
PETERSEN = dict(domain_registry.get("polynomials").examples[0])  # the Petersen graph as an edge list
FINISHED = {"succeeded", "failed", "cancelled", "timed_out"}


@pytest.fixture
def slow_polynomials(monkeypatch) -> Iterator[threading.Event]:
    """Polynomials that block until the returned event is set (or 10 s pass); released after the test."""
    release = threading.Event()
    real = mde.domains.polynomials.graph_polynomials
    math_cache.clear()  # a cached result would never reach the slow function

    def slow(graph):  # type: ignore[no-untyped-def]
        release.wait(10)
        return real(graph)

    monkeypatch.setattr(mde.domains.polynomials, "graph_polynomials", slow)
    yield release
    release.set()


def wait_for(client, job_id: str, states: set[str], timeout: float = 20) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"{JOBS}/{job_id}").json()
        if job["state"] in states:
            return job
        if job["state"] in FINISHED:
            break
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not reach {states}: {job}")


def events(response) -> list[dict]:  # type: ignore[no-untyped-def]
    parsed, current = [], {}
    for line in response.iter_lines():
        if not line:
            if current:
                parsed.append(current)
            current = {}
        elif line.startswith(":"):
            current.setdefault("comments", []).append(line)
        else:
            field, _, value = line.partition(": ")
            current[field] = value
    if current:
        parsed.append(current)
    return parsed


# --------------------------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------------------------


def test_a_job_is_accepted_at_once_and_its_result_matches_the_synchronous_route(client):
    math_cache.clear()
    response = client.post(JOBS, json={"domain": "polynomials", "input": PETERSEN})
    assert response.status_code == 202
    job = response.json()
    assert response.headers["Location"] == f"{JOBS}/{job['id']}"
    assert job["domain"] == "polynomials" and job["state"] in {"queued", "running", "succeeded"}
    done = wait_for(client, job["id"], {"succeeded"})
    assert done["complete"] is True and done["error"] is None and done["elapsed_ms"] >= 0
    assert done["result"] == client.post("/api/v1/domains/polynomials", json=PETERSEN).json()


def test_a_job_uses_and_fills_the_result_cache(client):
    math_cache.clear()
    first = wait_for(client, client.post(JOBS, json={"domain": "knot", "input": {"formula": "T_5_2"}}).json()["id"],
                     {"succeeded"})
    second = wait_for(client, client.post(JOBS, json={"domain": "knot", "input": {"formula": "T_5_2"}}).json()["id"],
                      {"succeeded"})
    assert (first["cache_hit"], second["cache_hit"]) == (False, True)
    assert client.post("/api/v1/domains/knot", json={"formula": "T_5_2"}).headers["X-Cache"] == "HIT"


def test_job_events_stream_each_state_and_end_with_the_result(client):
    job = client.post(JOBS, json={"domain": "polynomials", "input": {"input_type": "formula", "raw_data": "C_9"}}).json()
    with client.stream("GET", f"{JOBS}/{job['id']}/events") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        received = events(response)
    assert received[0] == {"retry": "3000"}
    states = [e for e in received if e.get("event") == "state"]
    ids = [int(e["id"]) for e in states]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    last = json.loads(states[-1]["data"])
    assert last["state"] == "succeeded" and last["result"]["num_vertices"] == 9


def test_job_events_resume_after_the_last_event_id(client):
    job = client.post(JOBS, json={"domain": "polynomials", "input": PETERSEN}).json()
    done = wait_for(client, job["id"], {"succeeded"})
    with client.stream("GET", f"{JOBS}/{job['id']}/events",
                       headers={"Last-Event-ID": str(done["sequence"])}) as response:
        received = events(response)
    assert [e for e in received if e.get("event") == "state"] == []
    with client.stream("GET", f"{JOBS}/{job['id']}/events", headers={"Last-Event-ID": "0"}) as response:
        received = events(response)
    assert [json.loads(e["data"])["state"] for e in received if e.get("event") == "state"] == ["succeeded"]


def test_job_events_send_keep_alive_comments_while_waiting(client, slow_polynomials, monkeypatch):
    monkeypatch.setattr(settings, "sse_heartbeat_sec", 0.05)
    job = client.post(JOBS, json={"domain": "polynomials", "input": PETERSEN}).json()
    threading.Timer(0.4, slow_polynomials.set).start()
    with client.stream("GET", f"{JOBS}/{job['id']}/events") as response:
        received = events(response)
    assert any(": keep-alive" in e.get("comments", []) for e in received)
    assert json.loads([e for e in received if e.get("event") == "state"][-1]["data"])["state"] == "succeeded"


def test_cancelling_a_running_job(client, slow_polynomials):
    job = client.post(JOBS, json={"domain": "polynomials", "input": PETERSEN}).json()
    wait_for(client, job["id"], {"running"})
    response = client.delete(f"{JOBS}/{job['id']}")
    assert response.status_code == 200 and response.json()["state"] == "cancelled"
    assert client.get(f"{JOBS}/{job['id']}").json()["error"]["status"] == 499
    assert client.delete(f"{JOBS}/{job['id']}").status_code == 409


def test_job_failures_carry_the_status_the_synchronous_route_would_give(client, monkeypatch):
    bad = client.post(JOBS, json={"domain": "polynomials", "input": {"input_type": "edge_list", "raw_data": "0 1 2 3"}})
    failed = wait_for(client, bad.json()["id"], {"failed"})
    assert failed["error"]["status"] == 400 and failed["result"] is None

    def explode(_graph):  # type: ignore[no-untyped-def]
        raise RuntimeError(r"secret internal detail C:\srv\engine.py")

    monkeypatch.setattr(mde.domains.polynomials, "graph_polynomials", explode)
    broken = client.post(JOBS, json={"domain": "polynomials", "input": {"input_type": "formula", "raw_data": "C_11"}})
    failed = wait_for(client, broken.json()["id"], {"failed"})
    assert failed["error"]["status"] == 500 and "secret" not in json.dumps(failed)
    assert failed["error"]["error_id"] in failed["error"]["detail"]


def test_a_job_past_its_time_limit_is_stopped(client, slow_polynomials):
    previous = set_job_store(JobStore(max_active=4, max_retained=16, ttl_seconds=60, timeout=0.2))
    try:
        job = client.post(JOBS, json={"domain": "polynomials", "input": {"input_type": "formula", "raw_data": "C_13"}})
        done = wait_for(client, job.json()["id"], {"timed_out"})
        assert done["error"]["status"] == 504 and "0.2 s" in done["error"]["detail"]
    finally:
        set_job_store(previous)


def test_too_many_jobs_are_refused_with_retry_after(client, slow_polynomials):
    previous = set_job_store(JobStore(max_active=1, max_retained=16, ttl_seconds=60, timeout=30))
    try:
        assert client.post(JOBS, json={"domain": "polynomials", "input": PETERSEN}).status_code == 202
        refused = client.post(JOBS, json={"domain": "polynomials", "input": PETERSEN})
        assert refused.status_code == 503 and refused.headers["Retry-After"] == "2"
    finally:
        slow_polynomials.set()
        set_job_store(previous)


def test_finished_jobs_are_dropped_oldest_first():
    store = JobStore(max_active=4, max_retained=2, ttl_seconds=60, timeout=30)
    from mde.runtime.jobs import Job

    for index in range(4):
        job = Job(id=str(index), domain="graph")
        job.move("succeeded")
        store._jobs[job.id] = job
    store._prune()
    assert list(store._jobs) == ["2", "3"]
    store._jobs["3"].finished_at = time.time() - 120
    assert store.get("3") is None and store.get("2") is not None


def test_job_request_errors(client):
    assert client.post(JOBS, json={"domain": "nope", "input": {}}).status_code == 404
    invalid = client.post(JOBS, json={"domain": "polynomials", "input": {"input_type": "sideways"}})
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"][:3] == ["body", "input", "input_type"]
    assert client.get(f"{JOBS}/0123").status_code == 404
    assert client.delete(f"{JOBS}/0123").status_code == 404


def test_runtime_counters(client):
    body = client.get("/api/v1/runtime").json()
    assert body["mode"] == "threads" and body["request_timeout_sec"] == settings.request_timeout_sec
    assert {"active", "retained"} <= set(body["jobs"])


# --------------------------------------------------------------------------------------------
# Synchronous routes: 503, 504 and the result cache
# --------------------------------------------------------------------------------------------


def test_a_request_past_its_time_limit_gets_504_and_is_pointed_at_jobs(client, slow_polynomials, monkeypatch):
    monkeypatch.setattr(settings, "request_timeout_sec", 0.2)
    response = client.post("/api/v1/domains/polynomials", json={"input_type": "formula", "raw_data": "C_15"})
    assert response.status_code == 504
    assert "POST /api/v1/jobs" in response.json()["detail"]


def test_a_full_waiting_line_gets_503_with_retry_after(client, slow_polynomials):
    previous = set_runner(InlineRunner(size=1, max_waiting=0))
    try:
        body = {"input_type": "formula", "raw_data": "C_17"}
        first = threading.Thread(target=client.post, args=("/api/v1/domains/polynomials",), kwargs={"json": body})
        first.start()
        deadline = time.monotonic() + 10
        while get_runner().stats().busy == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        refused = client.post("/api/v1/domains/polynomials", json=body)
        assert refused.status_code == 503 and refused.headers["Retry-After"] == "2"
        slow_polynomials.set()
        first.join(10)
    finally:
        set_runner(previous)


def test_incomplete_results_are_served_but_never_cached(client):
    math_cache.clear()
    grid = {"input_type": "formula", "raw_data": "G_4_4"}
    first = client.post("/api/v1/domains/polynomials", json=grid)
    second = client.post("/api/v1/domains/polynomials", json=grid)
    assert first.json()["status"] == "partial" and first.headers["X-Result-Complete"] == "false"
    assert (first.headers["X-Cache"], second.headers["X-Cache"]) == ("MISS", "MISS")
    assert math_cache.stats()["size"] == 0


def test_equivalent_inputs_share_a_cache_entry(client):
    math_cache.clear()
    explicit = client.post("/api/v1/domains/polynomials", json={"input_type": "formula", "raw_data": "C_7"})
    defaulted = client.post("/api/v1/domains/polynomials", json={"raw_data": "C_7"})
    assert (explicit.headers["X-Cache"], defaulted.headers["X-Cache"]) == ("MISS", "HIT")
    assert explicit.content == defaulted.content


def test_cache_keys_change_with_the_algorithm_version():
    from dataclasses import replace

    from mde.runtime.service import cache_key

    plugin = domain_registry.get("polynomials")
    payload = plugin.input_model.model_validate(PETERSEN)
    assert cache_key(plugin, payload) != cache_key(replace(plugin, version="2"), payload)
    assert cache_key(domain_registry.get("batch"), domain_registry.get("batch").input_model()) is None
