"""Guided labs: their steps, without the answers, and the check of an answer."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, StrictBool, StrictFloat, StrictInt

from mde.labs import all_labs

router = APIRouter(prefix="/labs", tags=["Labs"])


class LabStep(BaseModel):
    id: str
    title: str
    theory: str
    task: str
    domain: str = Field(..., description="Domain to open")
    request: dict[str, Any] = Field(..., description="The input to open it with")
    question: str
    answer_kind: Literal["number", "boolean"]


class LabInfo(BaseModel):
    id: str
    title: str
    category: str
    description: str
    steps: list[LabStep]


class AnswerRequest(BaseModel):
    answer: StrictBool | StrictInt | StrictFloat = Field(..., description="A number, or true or false for a yes/no question")


class AnswerCheck(BaseModel):
    correct: bool
    feedback: str = Field(..., description="Why the answer is right, or a hint")


@router.get("", response_model=list[LabInfo], summary="List the guided labs")
def list_labs() -> list[LabInfo]:
    """Every lab with its steps. The answers are left out: check one with POST."""
    return [
        LabInfo(
            **lab.model_dump(include={"id", "title", "category", "description"}),
            steps=[
                LabStep(**step.model_dump(exclude={"answer", "hint", "explanation"}), answer_kind=step.answer.kind)
                for step in lab.steps
            ],
        )
        for lab in all_labs().values()
    ]


@router.post(
    "/{lab_id}/steps/{step_id}/answer",
    response_model=AnswerCheck,
    summary="Check the answer to a lab step",
    responses={404: {"description": "No such lab or step"}},
)
def check_answer(lab_id: str, step_id: str, request: AnswerRequest) -> AnswerCheck:
    lab = all_labs().get(lab_id)
    step = lab.step(step_id) if lab is not None else None
    if step is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such lab step.")
    correct = step.is_correct(request.answer)
    return AnswerCheck(correct=correct, feedback=step.explanation if correct else step.hint)
