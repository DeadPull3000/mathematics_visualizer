"""
Jobs
====
A job is a domain computation that runs in the background under the longer
job time limit. ``POST /api/v1/jobs`` answers 202 at once with the job's id;
the client then polls ``GET /api/v1/jobs/{id}``, or follows
``GET /api/v1/jobs/{id}/events`` (Server-Sent Events, one event per change of
state), and may cancel with ``DELETE /api/v1/jobs/{id}``, which stops the
worker running it.

Jobs live in memory, in this process: they do not survive a restart. At most
``max_active_jobs`` run or wait at once (more are refused with 503); finished
jobs are kept for ``job_ttl_sec`` and at most ``max_retained_jobs`` of them.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from mde.domains.contract import DomainPlugin
from mde.errors import new_error_id
from mde.runtime import service
from mde.runtime.pool import RemoteError, Saturated, TimeLimitExceeded

log = logging.getLogger("math-engine.jobs")

JobState = Literal["queued", "running", "succeeded", "failed", "cancelled", "timed_out"]
TERMINAL: frozenset[str] = frozenset({"succeeded", "failed", "cancelled", "timed_out"})


class TooManyJobs(Exception):
    """max_active_jobs jobs are already queued or running."""


@dataclass
class Job:
    id: str
    domain: str
    state: JobState = "queued"
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    result: bytes | None = None
    complete: bool | None = None
    cache_hit: bool = False
    error_status: int | None = None
    error: str | None = None
    error_id: str | None = None
    #: Increases by one on every change of state; Server-Sent Event ids.
    sequence: int = 0
    task: asyncio.Task[None] | None = None
    _changed: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def finished(self) -> bool:
        return self.state in TERMINAL

    def changed(self) -> asyncio.Event:
        """An event set at the next change of state."""
        return self._changed

    def move(self, state: JobState) -> None:
        self.state = state
        now = time.time()
        if state == "running":
            self.started_at = now
        if state in TERMINAL:
            self.finished_at = now
        self.sequence += 1
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    def view(self, *, with_result: bool = True) -> dict[str, Any]:
        end = self.finished_at if self.finished_at is not None else time.time()
        elapsed = None if self.started_at is None else round((end - self.started_at) * 1000, 2)
        error = None
        if self.error is not None:
            error = {"status": self.error_status, "detail": self.error, "error_id": self.error_id}
        return {
            "id": self.id,
            "domain": self.domain,
            "state": self.state,
            "sequence": self.sequence,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "elapsed_ms": elapsed,
            "complete": self.complete,
            "cache_hit": self.cache_hit,
            "error": error,
            "result": json.loads(self.result) if with_result and self.result is not None else None,
        }


class JobStore:
    def __init__(self, max_active: int, max_retained: int, ttl_seconds: float, timeout: float) -> None:
        self.max_active = max_active
        self.max_retained = max_retained
        self.ttl_seconds = ttl_seconds
        self.timeout = timeout
        self._jobs: OrderedDict[str, Job] = OrderedDict()

    def _active(self) -> int:
        return sum(1 for job in self._jobs.values() if not job.finished)

    def _prune(self) -> None:
        now = time.time()
        finished = [job for job in self._jobs.values() if job.finished]
        expired = {job.id for job in finished if job.finished_at is not None and now - job.finished_at > self.ttl_seconds}
        overflow = max(0, len(finished) - len(expired) - self.max_retained)
        for job in finished:  # oldest first: the store keeps submission order
            if job.id in expired:
                continue
            if overflow == 0:
                break
            expired.add(job.id)
            overflow -= 1
        for job_id in expired:
            del self._jobs[job_id]

    def submit(self, plugin: DomainPlugin, payload: BaseModel) -> Job:
        self._prune()
        if self._active() >= self.max_active:
            raise TooManyJobs
        job = Job(id=uuid.uuid4().hex, domain=plugin.id)
        self._jobs[job.id] = job
        job.task = asyncio.get_running_loop().create_task(self._run(job, plugin, payload), name=f"job-{job.id}")
        return job

    def get(self, job_id: str) -> Job | None:
        self._prune()
        return self._jobs.get(job_id)

    def _fail(self, job: Job, state: JobState, status: int, detail: str, error_id: str | None = None) -> None:
        job.error_status, job.error, job.error_id = status, detail, error_id
        job.move(state)

    async def _run(self, job: Job, plugin: DomainPlugin, payload: BaseModel) -> None:
        job.move("running")
        try:
            computed = await service.compute(plugin, payload, timeout=self.timeout, bounded=False)
        except asyncio.CancelledError:
            if not job.finished:
                self._fail(job, "cancelled", 499, "The job was cancelled.")
            return
        except TimeLimitExceeded as exc:
            self._fail(job, "timed_out", 504, f"{exc} Jobs may run for at most {self.timeout:g} s.")
        except Saturated:  # not raised for jobs (bounded=False); kept for safety
            self._fail(job, "failed", 503, "The server is busy.")
        except ValidationError as exc:  # a result that does not fit its model: our bug
            self._internal(job, exc)
        except ValueError as exc:
            self._fail(job, "failed", 400, str(exc))
        except (RemoteError, Exception) as exc:  # noqa: BLE001 - reported on the job and logged in full
            self._internal(job, exc)
        else:
            job.result, job.complete, job.cache_hit = computed.body, computed.complete, computed.cache_hit
            job.move("succeeded")

    def _internal(self, job: Job, exc: BaseException) -> None:
        error_id = new_error_id()
        log.error("Job %s (%s) failed: error %s", job.id, job.domain, error_id, exc_info=(type(exc), exc, exc.__traceback__))
        self._fail(job, "failed", 500,
                   f"An internal error occurred while computing this result (reference {error_id}).", error_id)

    async def cancel(self, job: Job) -> None:
        if job.finished or job.task is None:
            return
        job.task.cancel()
        try:
            await job.task
        except asyncio.CancelledError:
            pass
        if not job.finished:  # cancelled before it started running
            self._fail(job, "cancelled", 499, "The job was cancelled.")

    async def shutdown(self) -> None:
        for job in list(self._jobs.values()):
            await self.cancel(job)

    def stats(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for job in self._jobs.values():
            counts[job.state] = counts.get(job.state, 0) + 1
        return {"active": self._active(), "retained": len(self._jobs), **counts}
