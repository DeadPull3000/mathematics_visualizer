"""
Bounded, Time-Limited Execution
===============================
Runs potentially explosive computations (SymPy solve / Gröbner bases) on a
small dedicated thread pool and stops *waiting* for them after a deadline.

The previous implementation used ``with ThreadPoolExecutor() as ex:``, whose
``__exit__`` calls ``shutdown(wait=True)`` - so the request blocked until the
computation finished no matter what timeout was passed. This module keeps a
module-level pool instead, so the caller really does return on time.

Known limitation: Python threads cannot be killed, so a timed-out computation
keeps running in the background until it finishes. The pool is capped at
``MAX_WORKERS`` threads, which bounds the CPU that runaways can consume; once
both are busy, new tasks queue and time out. Phase 4 of the architecture plan
replaces this with a killable process pool.
"""

from __future__ import annotations

import concurrent.futures
from typing import Callable, TypeVar

T = TypeVar("T")

MAX_WORKERS = 2
_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="bounded-compute")


class ComputationTimeout(Exception):
    """The computation did not finish within its time budget."""


def run_with_timeout(fn: Callable[..., T], *args, timeout: float) -> T:
    """Run ``fn(*args)`` on the bounded pool; raise :class:`ComputationTimeout` after ``timeout`` seconds."""
    future = _EXECUTOR.submit(fn, *args)
    try:
        return future.result(timeout=timeout)
    except concurrent.futures.TimeoutError:
        future.cancel()  # only succeeds if it never started; see module docstring
        raise ComputationTimeout(f"Computation exceeded its {timeout:g}s time budget.") from None
