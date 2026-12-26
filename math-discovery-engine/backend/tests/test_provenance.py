"""Every result says how it was computed, and a sampled one can be computed again from its seed."""

from __future__ import annotations

import json

import pytest

from mathcore.provenance import Exactness, Provenance, Result
from mde.domains.registry import BUILTIN_PLUGINS
from mde.models.provenance import MAX_SEED, ProvenanceInfo

EXAMPLES = [
    pytest.param(plugin.id, example, id=f"{plugin.id}-{i}")
    for plugin in BUILTIN_PLUGINS
    for i, example in enumerate(plugin.examples)
]
SAMPLED = {"batch": {"num_samples": 12}, "tda": {"shape": "noisy_circle", "num_points": 40, "noise_level": 0.1}}


def _post(client, domain, body):
    response = client.post(f"/api/v1/domains/{domain}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(("domain", "example"), EXAMPLES)
def test_every_result_has_provenance(client, domain, example):
    provenance = _post(client, domain, example)["provenance"]
    assert provenance["algorithm"].strip()
    assert provenance["exactness"] in {"exact", "numeric", "heuristic"}
    if provenance["exactness"] == "exact":
        assert all(part["exactness"] == "exact" for part in provenance["parts"].values())


@pytest.mark.parametrize("domain", SAMPLED)
def test_the_reported_seed_reproduces_the_result(client, domain):
    first = _post(client, domain, SAMPLED[domain])
    seed = first["provenance"]["seed"]
    assert isinstance(seed, int) and 0 <= seed <= MAX_SEED
    again = _post(client, domain, SAMPLED[domain] | {"seed": seed})
    for result in (first, again):
        del result["provenance"]
    assert again == first
    other = _post(client, domain, SAMPLED[domain] | {"seed": (seed + 1) % MAX_SEED})
    del other["provenance"]
    assert other != first


@pytest.mark.parametrize("domain", SAMPLED)
@pytest.mark.parametrize("seed", [-1, MAX_SEED + 1])
def test_seeds_javascript_cannot_hold_are_refused(client, domain, seed):
    assert client.post(f"/api/v1/domains/{domain}", json=SAMPLED[domain] | {"seed": seed}).status_code == 422


def test_batch_and_stream_give_the_same_ensemble(client):
    batch = _post(client, "batch", {"num_samples": 12, "seed": 5})["data"]
    text = client.get("/api/v1/stream-batch", params={"num_samples": 12, "seed": 5}).text
    events = [json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:")]
    streamed = [event["sample"] for event in events if "sample" in event]
    assert len(streamed) == 12
    assert streamed == batch
    assert events[-1]["provenance"]["seed"] == 5 and events[-1]["provenance"]["algorithm"]


def test_a_combination_is_as_weak_as_its_weakest_part():
    exact = Result(1, Provenance("counting", Exactness.EXACT, seconds=1.0, libraries={"a": "1"}))
    guess = Result(2, Provenance("guessing", Exactness.HEURISTIC, seconds=2.0, libraries={"b": "2"}))
    combined = ProvenanceInfo.combine("both", {"x": exact, "y": guess})
    assert combined.exactness == "heuristic" and combined.seconds == 3.0
    assert combined.libraries == {"a": "1", "b": "2"} and set(combined.parts) == {"x", "y"}
