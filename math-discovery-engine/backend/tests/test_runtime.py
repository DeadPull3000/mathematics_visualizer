"""
The worker-process pool (mde.runtime.pool) with real processes: results, the
three kinds of failure, time limits, cancellation, the bounded waiting line,
recovery from a dead worker, and shutdown.

Workers take seconds to start (each imports every domain, torch included), so
one pool on one event loop serves the whole module.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator

import pytest

import runtime_helpers as helpers
from mde.domains.registry import domain_registry
from mde.runtime.pool import ProcessPool, RemoteError, Saturated, TimeLimitExceeded

START_TIMEOUT = 300  # seconds; a loaded Windows machine can take half a minute per worker


@pytest.fixture(scope="module")
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module")
def pool(loop: asyncio.AbstractEventLoop) -> Iterator[ProcessPool]:
    pool = ProcessPool(2, max_waiting=0)
    assert loop.run_until_complete(pool.ready(START_TIMEOUT)), "the workers did not start"
    yield pool
    processes = [worker.process for worker in pool._live]
    loop.run_until_complete(pool.stop())
    assert processes and not any(process.is_alive() for process in processes)


def run(loop: asyncio.AbstractEventLoop, coroutine):  # type: ignore[no-untyped-def]
    return loop.run_until_complete(coroutine)


def ready(loop: asyncio.AbstractEventLoop, pool: ProcessPool) -> None:
    assert run(loop, pool.ready(START_TIMEOUT))


def test_every_domain_example_round_trips_through_a_worker(loop, pool):
    for plugin in domain_registry:
        if not plugin.examples:
            continue
        payload = plugin.input_model.model_validate(plugin.examples[0])
        result = run(loop, pool.run(plugin.compute, payload, timeout=120))
        assert isinstance(result, plugin.result_model), plugin.id


def test_work_runs_in_other_processes(loop, pool):
    import os

    assert run(loop, pool.run(helpers.pid, None, timeout=30)) != os.getpid()


def test_value_errors_keep_their_message(loop, pool):
    with pytest.raises(ValueError, match="not a graph"):
        run(loop, pool.run(helpers.raise_value_error, "not a graph", timeout=30))


def test_a_plugin_value_error_reaches_the_caller(loop, pool):
    plugin = domain_registry.get("polynomials")
    payload = plugin.input_model.model_validate({"input_type": "edge_list", "raw_data": "0 1 2 3 4"})
    with pytest.raises(ValueError):
        run(loop, pool.run(plugin.compute, payload, timeout=30))


def test_internal_errors_carry_the_worker_traceback(loop, pool):
    with pytest.raises(RemoteError, match="RuntimeError: secret detail"):
        run(loop, pool.run(helpers.raise_runtime_error, "secret detail", timeout=30))


def test_an_unpicklable_result_is_an_internal_error(loop, pool):
    with pytest.raises(RemoteError, match="pickle"):
        run(loop, pool.run(helpers.unpicklable, None, timeout=30))
    assert run(loop, pool.run(helpers.pid, None, timeout=30))  # and the worker still serves


def test_the_time_limit_stops_the_worker(loop, pool):
    ready(loop, pool)
    before = {worker.process.pid for worker in pool._live}
    restarts = pool.stats().restarts
    started = time.perf_counter()
    with pytest.raises(TimeLimitExceeded, match="more than 0.5 s"):
        run(loop, pool.run(helpers.sleep_then_pid, 60, timeout=0.5))
    assert time.perf_counter() - started < 10  # not 60: the worker was killed
    assert pool.stats().restarts == restarts + 1 and pool.stats().timed_out >= 1
    ready(loop, pool)
    after = {worker.process.pid for worker in pool._live}
    assert len(after) == 2 and len(before - after) == 1


def test_cancelling_stops_the_worker(loop, pool):
    ready(loop, pool)
    restarts = pool.stats().restarts

    async def scenario() -> None:
        task = asyncio.ensure_future(pool.run(helpers.sleep_then_pid, 60, timeout=120))
        await asyncio.sleep(0.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    started = time.perf_counter()
    run(loop, scenario())
    assert time.perf_counter() - started < 10
    assert pool.stats().restarts == restarts + 1
    ready(loop, pool)


def test_a_full_line_is_refused_at_once_but_jobs_may_wait(loop, pool):
    ready(loop, pool)

    async def scenario() -> None:
        busy = [asyncio.ensure_future(pool.run(helpers.sleep_then_pid, 1.0, timeout=30)) for _ in range(2)]
        await asyncio.sleep(0.2)
        started = time.perf_counter()
        with pytest.raises(Saturated):
            await pool.run(helpers.pid, None, timeout=30)
        assert time.perf_counter() - started < 0.1
        assert await pool.run(helpers.pid, None, timeout=30, bounded=False)
        await asyncio.gather(*busy)

    run(loop, scenario())
    assert pool.stats().rejected >= 1


def test_a_worker_that_dies_is_replaced(loop, pool):
    ready(loop, pool)
    with pytest.raises(RemoteError, match="died"):
        run(loop, pool.run(helpers.exit_process, 3, timeout=30))
    ready(loop, pool)
    assert run(loop, pool.run(helpers.pid, None, timeout=30))
