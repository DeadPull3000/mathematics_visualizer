"""stream-batch: reproducible by seed, resumable by Last-Event-ID, with keep-alive comments."""

from __future__ import annotations

import json
import time

import mde.routes.stream
from mde.config import settings

STREAM = "/api/v1/stream-batch"


def read(client, **kwargs) -> list[dict]:  # type: ignore[no-untyped-def]
    parsed, current = [], {}
    with client.stream("GET", STREAM, **kwargs) as response:
        assert response.status_code == 200, response.read()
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
    return parsed


def samples(events: list[dict]) -> list[tuple[str, dict]]:
    return [(e["id"], json.loads(e["data"])) for e in events if "id" in e and "event" not in e]


def test_the_stream_starts_with_its_seed_and_ends_complete(client):
    events = read(client, params={"num_samples": 5})
    meta = json.loads(events[0]["data"])
    assert events[0]["event"] == "meta" and events[0]["retry"] == "3000"
    assert meta["total"] == 5 and meta["start"] == 0 and isinstance(meta["seed"], int)
    received = samples(events)
    assert [event_id for event_id, _ in received] == [f"{meta['seed']}:{i}" for i in range(5)]
    assert [payload["current"] for _, payload in received] == [1, 2, 3, 4, 5]
    assert events[-1]["event"] == "complete" and json.loads(events[-1]["data"])["seed"] == meta["seed"]


def test_the_same_seed_streams_the_same_ensemble(client):
    first = samples(read(client, params={"num_samples": 6, "seed": 1234}))
    second = samples(read(client, params={"num_samples": 6, "seed": 1234}))
    other = samples(read(client, params={"num_samples": 6, "seed": 4321}))
    assert first == second
    assert [p["sample"] for _, p in first] != [p["sample"] for _, p in other]


def test_a_reconnecting_client_resumes_after_its_last_event(client):
    full = samples(read(client, params={"num_samples": 8, "seed": 99}))
    resumed_events = read(client, params={"num_samples": 8}, headers={"Last-Event-ID": full[4][0]})
    assert json.loads(resumed_events[0]["data"]) == {"seed": 99, "total": 8, "start": 5}
    assert samples(resumed_events) == full[5:]


def test_bad_resume_points_are_refused(client):
    for bad in ("nonsense", "12", "-1:3", f"{2**64}:0", "5:-2"):
        response = client.get(STREAM, params={"num_samples": 5}, headers={"Last-Event-ID": bad})
        assert response.status_code == 400, bad


def test_slow_samples_are_padded_with_keep_alive_comments(client, monkeypatch):
    real = mde.routes.stream._sample

    def slow(seed: int, index: int) -> dict:
        time.sleep(0.15)
        return real(seed, index)

    monkeypatch.setattr(mde.routes.stream, "_sample", slow)
    monkeypatch.setattr(settings, "sse_heartbeat_sec", 0.03)
    events = read(client, params={"num_samples": 5, "seed": 7})
    assert sum(len(e.get("comments", [])) for e in events) >= 5
    assert len(samples(events)) == 5
