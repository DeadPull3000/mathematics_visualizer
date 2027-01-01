"""
Guided labs
===========
Each lab is a JSON file in ``content/``: steps to work through, each with an
input to load, a task, and a question whose answer the server checks. To add a
lab, add a file; tests/test_labs.py validates it.

An answer names the computation it comes from (``computed_by``), and the test
suite repeats that computation, so no lab can teach a wrong number.
"""

from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

_SLUG = r"^[a-z][a-z0-9-]{1,39}$"


class _Content(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ComputedBy(_Content):
    """Where an answer can be read off: a field of one computation's result."""
    domain: str
    request: dict[str, Any]
    path: str = Field(..., description="Dotted path into the result; a final '#' means the length of the list")


class NumberAnswer(_Content):
    kind: Literal["number"]
    value: float
    tolerance: float = Field(0.0, ge=0, description="Largest accepted distance from the value")
    computed_by: ComputedBy


class BooleanAnswer(_Content):
    kind: Literal["boolean"]
    value: bool
    computed_by: ComputedBy


class Step(_Content):
    id: str = Field(..., pattern=_SLUG)
    title: str
    theory: str
    task: str
    domain: str = Field(..., description="Domain that opens when the step starts")
    request: dict[str, Any] = Field(..., description="The input it opens with")
    question: str
    answer: Annotated[NumberAnswer | BooleanAnswer, Field(discriminator="kind")]
    hint: str = Field(..., description="Shown after a wrong answer")
    explanation: str = Field(..., description="Shown after the right one")

    def is_correct(self, given: float | bool) -> bool:
        if isinstance(self.answer, BooleanAnswer) or isinstance(given, bool):
            return given is self.answer.value
        return abs(given - self.answer.value) <= self.answer.tolerance


class Lab(_Content):
    id: str = Field(..., pattern=_SLUG)
    order: int
    title: str
    category: str
    description: str
    steps: tuple[Step, ...] = Field(..., min_length=1)

    def step(self, step_id: str) -> Step | None:
        return next((s for s in self.steps if s.id == step_id), None)


@cache
def all_labs() -> dict[str, Lab]:
    """Every lab by id, in order."""
    content = files("mde.labs") / "content"
    labs = [
        Lab.model_validate(json.loads(entry.read_text(encoding="utf-8")))
        for entry in content.iterdir()
        if entry.name.endswith(".json")
    ]
    return {lab.id: lab for lab in sorted(labs, key=lambda lab: lab.order)}
