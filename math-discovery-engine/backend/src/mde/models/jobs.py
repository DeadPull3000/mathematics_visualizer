"""Request and response models of the job and runtime routes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

JobStateName = Literal["queued", "running", "succeeded", "failed", "cancelled", "timed_out"]


class JobRequest(BaseModel):
    domain: str = Field(..., description="A domain id from GET /api/v1/domains", examples=["polynomials"])
    input: dict[str, Any] = Field(
        default_factory=dict, description="The request body the domain's POST route takes",
        examples=[{"input_type": "formula", "raw_data": "Petersen"}],
    )


class JobError(BaseModel):
    status: int = Field(..., description="The HTTP status the same failure gets from the synchronous route")
    detail: str
    error_id: str | None = Field(None, description="Reference id of an internal error, as logged on the server")


class JobView(BaseModel):
    id: str
    domain: str
    state: JobStateName
    sequence: int = Field(..., description="Increases by one at every change of state")
    created_at: float = Field(..., description="Unix time")
    started_at: float | None = None
    finished_at: float | None = None
    elapsed_ms: float | None = Field(None, description="Running time so far, or in total once finished")
    complete: bool | None = Field(None, description="False for a degraded result (skipped, partial, timed out)")
    cache_hit: bool = False
    error: JobError | None = None
    result: dict[str, Any] | None = Field(None, description="The domain's result once the job has succeeded")


class RuntimeView(BaseModel):
    mode: Literal["processes", "threads"]
    workers: int
    starting: int = Field(..., description="Workers still starting (importing their libraries) or being replaced")
    busy: int
    waiting: int
    max_waiting: int
    completed: int
    failed: int
    timed_out: int
    cancelled: int
    rejected: int
    restarts: int
    request_timeout_sec: float
    job_timeout_sec: float
    jobs: dict[str, int]
