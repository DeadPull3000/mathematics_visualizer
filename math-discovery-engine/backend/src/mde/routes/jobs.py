"""
Job Routes
==========
Long computations as background jobs (see mde.runtime.jobs), and the
runtime's own counters.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from mde import sse
from mde.config import settings
from mde.domains.contract import API_PREFIX
from mde.domains.registry import domain_registry
from mde.models.jobs import JobRequest, JobView, RuntimeView
from mde.routes.compute import RETRY_AFTER_SECONDS
from mde.runtime.jobs import Job, TooManyJobs
from mde.runtime.state import get_job_store, get_runner

router = APIRouter(tags=["Jobs"])


def _job(job_id: str) -> Job:
    job = get_job_store().get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No job {job_id!r}: it never existed or has expired.")
    return job


@router.post(
    "/jobs",
    response_model=JobView,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a computation in the background",
    responses={
        404: {"description": "Unknown domain"},
        503: {"description": "Too many jobs are already running or waiting"},
    },
)
async def submit_job(request: JobRequest) -> JSONResponse:
    """
    Validates `input` against the domain's input schema and starts the computation, which may run for up to
    the job time limit. Answers at once with the job (its `Location` header names it); follow it with
    GET /api/v1/jobs/{id} or its event stream.
    """
    plugin = domain_registry.get(request.domain)
    if plugin is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown domain {request.domain!r}.")
    try:
        payload = plugin.input_model.model_validate(request.input)
    except ValidationError as exc:
        errors = [{**error, "loc": ["body", "input", *error["loc"]]} for error in exc.errors(include_url=False, include_context=False)]
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=errors) from None
    try:
        job = get_job_store().submit(plugin, payload)
    except TooManyJobs:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Too many jobs are running or waiting. Please retry shortly.",
            headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
        ) from None
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content=job.view(),
        headers={"Location": f"{API_PREFIX}/jobs/{job.id}"},
    )


@router.get("/jobs/{job_id}", response_model=JobView, summary="A job's state, and its result once finished",
            responses={404: {"description": "Unknown or expired job"}})
async def get_job(job_id: str) -> dict:
    return _job(job_id).view()


@router.delete(
    "/jobs/{job_id}",
    response_model=JobView,
    summary="Cancel a job",
    responses={404: {"description": "Unknown or expired job"}, 409: {"description": "The job has already finished"}},
)
async def cancel_job(job_id: str) -> dict:
    """Stops the job; if it is running, the worker process running it is stopped and replaced."""
    job = _job(job_id)
    if job.finished:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"The job has already finished ({job.state}).")
    await get_job_store().cancel(job)
    return job.view()


@router.get(
    "/jobs/{job_id}/events",
    summary="Follow a job with Server-Sent Events",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "One `state` event per change of state"},
               404: {"description": "Unknown or expired job"}},
)
async def job_events(
    job_id: str,
    request: Request,
    last_event_id: str | None = Header(default=None, description="Resume after this event (sent by reconnecting clients)"),
) -> StreamingResponse:
    """
    Sends the job's current state at once, then an event at each change (the event id is the job's
    `sequence`), and a keep-alive comment while nothing changes. The last event is the finished job, with its
    result; then the stream ends. A client reconnecting with `Last-Event-ID` gets only newer states.
    """
    job = _job(job_id)
    try:
        sent = int(last_event_id) if last_event_id is not None else -1
    except ValueError:
        sent = -1

    async def stream() -> AsyncIterator[str]:
        nonlocal sent
        yield f"retry: {sse.RETRY_MS}\n\n"
        while True:
            changed = job.changed()
            if job.sequence > sent:
                sent = job.sequence
                yield sse.event(job.view(with_result=job.finished), name="state", id=job.sequence)
            if job.finished:
                return
            if await request.is_disconnected():
                return
            async for item in sse.await_with_heartbeats(changed.wait(), settings.sse_heartbeat_sec):
                if item is sse.HEARTBEAT:
                    yield sse.HEARTBEAT

    return StreamingResponse(stream(), media_type="text/event-stream", headers=sse.STREAM_HEADERS)


@router.get("/runtime", response_model=RuntimeView, summary="Worker pool and job counters", tags=["Meta"])
async def runtime_stats() -> dict:
    return {
        **get_runner().stats().as_dict(),
        "request_timeout_sec": settings.request_timeout_sec,
        "job_timeout_sec": settings.job_timeout_sec,
        "jobs": get_job_store().stats(),
    }
