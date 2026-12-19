"""The process-wide runner, built from the settings on first use (so tests can change them first)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mde.config import settings
from mde.runtime.pool import InlineRunner, ProcessPool, Runner

if TYPE_CHECKING:
    from mde.runtime.jobs import JobStore  # jobs imports service, which imports this module

_runner: Runner | None = None
_jobs: JobStore | None = None


def build_runner() -> Runner:
    if settings.workers == 0:
        return InlineRunner(size=4, max_waiting=settings.max_queue)
    return ProcessPool(settings.workers, settings.max_queue, settings.blas_threads, settings.log_level)


def get_runner() -> Runner:
    global _runner
    if _runner is None:
        _runner = build_runner()
    return _runner


def set_runner(runner: Runner | None) -> Runner | None:
    """Replace the runner (None: rebuild from the settings on next use). Returns the previous one."""
    global _runner
    previous, _runner = _runner, runner
    return previous


def get_job_store() -> JobStore:
    global _jobs
    if _jobs is None:
        from mde.runtime.jobs import JobStore

        _jobs = JobStore(settings.max_active_jobs, settings.max_retained_jobs, settings.job_ttl_sec,
                         settings.job_timeout_sec)
    return _jobs


def set_job_store(store: JobStore | None) -> JobStore | None:
    global _jobs
    previous, _jobs = _jobs, store
    return previous
