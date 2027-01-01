"""Guided labs: every stored answer is what the engine computes, and the API never gives one away unasked."""

from __future__ import annotations

import pytest

from mde.domains.registry import domain_registry
from mde.labs import BooleanAnswer, Lab, NumberAnswer, all_labs

STEPS = [pytest.param(lab, step, id=f"{lab.id}-{step.id}") for lab in all_labs().values() for step in lab.steps]


def read(value, path):
    for key in path.split("."):
        if key == "#":
            value = len(value)
        else:
            value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def compute(domain, request):
    plugin = domain_registry.get(domain)
    return plugin.compute(plugin.input_model.model_validate(request)).model_dump(mode="json")


@pytest.mark.parametrize(("lab", "step"), STEPS)
def test_the_answer_is_what_the_engine_computes(lab, step):
    source = step.answer.computed_by
    computed = read(compute(source.domain, source.request), source.path)
    assert computed is not None
    assert step.is_correct(computed)
    if isinstance(step.answer, NumberAnswer):
        assert abs(computed - step.answer.value) <= 1e-5  # the stored value itself, not only within the tolerance
        assert not step.is_correct(step.answer.value + step.answer.tolerance + 0.5)
        assert not step.is_correct(True)
    else:
        assert not step.is_correct(not computed)
        assert not step.is_correct(float(computed))


@pytest.mark.parametrize(("lab", "step"), STEPS)
def test_the_starting_input_computes_in_a_domain_with_a_view(lab, step):
    assert domain_registry.get(step.domain).workspace is not None
    compute(step.domain, step.request)


def test_content_is_consistent():
    labs = all_labs()
    assert len(labs) >= 5
    assert len({lab.order for lab in labs.values()}) == len(labs)
    for lab in labs.values():
        assert len({step.id for step in lab.steps}) == len(lab.steps)
    assert any(isinstance(s.answer, BooleanAnswer) for lab in labs.values() for s in lab.steps)
    with pytest.raises(ValueError):
        Lab.model_validate({"id": "x"})


def test_the_list_holds_no_answers(client):
    response = client.get("/api/v1/labs")
    assert response.status_code == 200
    body = response.json()
    assert [lab["id"] for lab in body] == list(all_labs())
    for lab in body:
        for step in lab["steps"]:
            assert set(step) == {"id", "title", "theory", "task", "domain", "request", "question", "answer_kind"}
            source = all_labs()[lab["id"]].step(step["id"])
            assert source.explanation not in response.text and source.hint not in response.text


def test_answers_are_checked(client):
    url = "/api/v1/labs/bottlenecks/steps/barbell/answer"
    right = client.post(url, json={"answer": 0.21}).json()
    assert right["correct"] and "0.21" in right["feedback"]
    wrong = client.post(url, json={"answer": 0.3}).json()
    assert not wrong["correct"] and "algebraic connectivity" in wrong["feedback"]
    planar = "/api/v1/labs/petersen/steps/planar/answer"
    assert client.post(planar, json={"answer": False}).json()["correct"]
    assert not client.post(planar, json={"answer": True}).json()["correct"]
    assert not client.post(planar, json={"answer": 0}).json()["correct"]


@pytest.mark.parametrize("answer", ["1", None, [1]])
def test_malformed_answers_are_422(client, answer):
    assert client.post("/api/v1/labs/petersen/steps/girth/answer", json={"answer": answer}).status_code == 422


def test_unknown_steps_are_404(client):
    for path in ("nope/steps/girth", "petersen/steps/nope"):
        assert client.post(f"/api/v1/labs/{path}/answer", json={"answer": 1}).status_code == 404
