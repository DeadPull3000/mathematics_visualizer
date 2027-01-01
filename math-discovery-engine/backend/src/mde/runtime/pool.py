"""
Execution runtime
=================
Computations run in a bounded pool of worker processes, so that

- a slow computation cannot block the event loop or other requests,
- every computation has a hard time limit: a worker that runs past it is
  killed and replaced, whatever it was doing (a thread cannot be stopped),
- a cancelled computation (a job's DELETE, a client that went away) stops,
- when every worker is busy and the waiting line is full, new work is refused
  at once (HTTP 503 with Retry-After) instead of piling up.

``InlineRunner`` runs work on threads in this process instead: no isolation and
no hard limit (a timed-out thread runs on in the background), but it runs
closures and sees monkeypatching, which tests need. ``MDE_WORKERS=0`` selects it.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import multiprocessing
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from multiprocessing.connection import Connection
from typing import Any, Protocol

from mde.observability import request_id_var
from mde.runtime import worker as worker_module

log = logging.getLogger("math-engine.runtime")

class Saturated(Exception):
    """Every worker is busy and the waiting line is full."""


class TimeLimitExceeded(Exception):
    """The computation ran past its time limit and was stopped."""

    def __init__(self, limit: float) -> None:
        super().__init__(f"The computation ran for more than {limit:g} s and was stopped.")
        self.limit = limit


class RemoteError(Exception):
    """An internal error in a worker. The message carries the worker's traceback, for the server log only."""


@dataclass(frozen=True)
class RuntimeStats:
    mode: str
    workers: int
    starting: int
    busy: int
    waiting: int
    max_waiting: int
    completed: int
    failed: int
    timed_out: int
    cancelled: int
    rejected: int
    restarts: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class Runner(Protocol):
    size: int

    async def run[A, R](self, function: Callable[[A], R], argument: A, *, timeout: float, bounded: bool = True) -> R:
        """Run function(argument), waiting for a free worker; raise Saturated when the line is full (if bounded)."""
        ...

    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    def stats(self) -> RuntimeStats: ...


@dataclass
class _Counters:
    completed: int = 0
    failed: int = 0
    timed_out: int = 0
    cancelled: int = 0
    rejected: int = 0
    restarts: int = 0


def _consume(future: asyncio.Future[Any]) -> None:
    """Retrieve an abandoned future's outcome, so asyncio does not log it as never retrieved."""
    if not future.cancelled():
        future.exception()


#: How long a new worker may take to import its libraries and report ready.
READY_TIMEOUT_SECONDS = 300.0


class _Worker:
    """A worker process and our end of its pipe. The constructor blocks until the worker is ready."""

    def __init__(self, context: Any, blas_threads: int, log_level: str) -> None:
        parent, child = context.Pipe()
        self.process = context.Process(
            target=worker_module.main, args=(child, blas_threads, log_level), daemon=True, name="mde-worker"
        )
        self.process.start()
        child.close()
        self.conn: Connection = parent
        try:
            if not parent.poll(READY_TIMEOUT_SECONDS):
                raise RuntimeError(f"A worker process did not start within {READY_TIMEOUT_SECONDS:g} s.")
            kind, self.pid = parent.recv()
            if kind != "ready":
                raise RuntimeError(f"A worker process sent {kind!r} before it was ready.")
        except BaseException:
            self.kill()
            raise

    def alive(self) -> bool:
        return bool(self.process.is_alive())

    def kill(self) -> None:
        """Stop at once. Closing the pipe after the process is gone ends any thread blocked reading it."""
        try:
            self.process.kill()
            self.process.join(timeout=5)
        finally:
            self.conn.close()

    def close(self) -> None:
        """Ask the worker to exit; kill it if it does not."""
        try:
            self.conn.send(None)
        except (OSError, EOFError):
            pass
        self.process.join(timeout=2)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(timeout=5)
        self.conn.close()


class ProcessPool:
    """A fixed number of worker processes, each running one computation at a time."""

    def __init__(self, size: int, max_waiting: int, blas_threads: int = 1, log_level: str = "INFO") -> None:
        if size < 1:
            raise ValueError("A process pool needs at least one worker.")
        self.size = size
        self.max_waiting = max_waiting
        self._blas_threads = blas_threads
        self._log_level = log_level
        self._context = multiprocessing.get_context("spawn")  # the same everywhere; fork is unsafe with threads
        self._idle: asyncio.Queue[_Worker] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._respawns: set[asyncio.Task[None]] = set()
        # Every worker process alive, idle or busy, so stop() can end them all; a spawn that finishes after
        # stop() (its generation is stale) ends its own worker.
        self._live: set[_Worker] = set()
        self._live_lock = threading.Lock()
        self._generation = 0
        self._waiting = 0
        self._busy = 0
        self._counters = _Counters()
        # One thread per worker blocks reading its pipe, so waiting for a result never blocks the event loop.
        self._io = concurrent.futures.ThreadPoolExecutor(max_workers=size, thread_name_prefix="mde-pool-io")

    def _spawn(self, generation: int) -> _Worker:
        worker = _Worker(self._context, self._blas_threads, self._log_level)
        with self._live_lock:
            if generation == self._generation:
                self._live.add(worker)
                return worker
        worker.kill()
        raise asyncio.CancelledError  # the pool was stopped while this worker started

    def _forget(self, worker: _Worker) -> None:
        with self._live_lock:
            self._live.discard(worker)

    async def start(self) -> None:
        """Start the workers in the background. Work submitted meanwhile waits in line for the first one ready."""
        loop = asyncio.get_running_loop()
        if self._idle is not None and self._loop is loop:
            return
        if self._idle is not None:  # started on another event loop, which has gone: start afresh
            await self.stop()
        self._loop = loop
        self._idle = asyncio.Queue()
        for _ in range(self.size):
            self._launch(self._idle)
        log.info("Starting %d worker processes", self.size)

    def _launch(self, idle: asyncio.Queue[_Worker]) -> None:
        task = asyncio.get_running_loop().create_task(self._respawn(idle))
        self._respawns.add(task)
        task.add_done_callback(self._respawns.discard)

    async def stop(self) -> None:
        """End every worker, busy ones included (their computations fail), and any still starting."""
        with self._live_lock:
            self._generation += 1
            workers, self._live = list(self._live), set()
        for task in list(self._respawns):
            task.cancel()
        self._idle = None
        await asyncio.gather(*(asyncio.to_thread(worker.close) for worker in workers))
        if workers:
            log.info("Stopped %d worker processes", len(workers))

    async def _respawn(self, idle: asyncio.Queue[_Worker]) -> None:
        delay = 1.0
        generation = self._generation
        while True:
            try:
                worker = await asyncio.to_thread(self._spawn, generation)
                break
            except Exception:
                log.exception("Could not start a worker process; retrying in %g s", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60.0)
        idle.put_nowait(worker)

    async def _replace(self, worker: _Worker, idle: asyncio.Queue[_Worker]) -> None:
        """Kill a worker now; start its replacement in the background (unless the pool has stopped)."""
        self._forget(worker)
        await asyncio.to_thread(worker.kill)
        self._counters.restarts += 1
        if self._idle is idle:
            self._launch(idle)

    async def ready(self, timeout: float | None = None) -> bool:
        """Wait until every worker is ready (True), or until timeout seconds have passed (False)."""
        await self.start()
        deadline = None if timeout is None else asyncio.get_running_loop().time() + timeout
        while self._respawns:
            remaining = None if deadline is None else deadline - asyncio.get_running_loop().time()
            if remaining is not None and remaining <= 0:
                return False
            await asyncio.wait(set(self._respawns), timeout=remaining)
        return True

    async def _checkout(self, idle: asyncio.Queue[_Worker], bounded: bool) -> _Worker:
        if bounded and idle.empty() and self._waiting >= self.max_waiting:
            self._counters.rejected += 1
            raise Saturated
        self._waiting += 1
        try:
            while True:
                worker = await idle.get()
                if worker.alive():
                    return worker
                log.warning("A worker process had exited (code %s); replacing it", worker.process.exitcode)
                await self._replace(worker, idle)
        finally:
            self._waiting -= 1

    async def run[A, R](self, function: Callable[[A], R], argument: A, *, timeout: float, bounded: bool = True) -> R:
        await self.start()
        assert self._idle is not None
        idle = self._idle
        worker = await self._checkout(idle, bounded)
        loop = asyncio.get_running_loop()
        self._busy += 1
        healthy = False
        try:
            await asyncio.to_thread(worker.conn.send, (function, argument, request_id_var.get()))
            reply = loop.run_in_executor(self._io, worker.conn.recv)
            reply.add_done_callback(_consume)
            try:
                kind, value = await asyncio.wait_for(asyncio.shield(reply), timeout)
            except TimeoutError:
                self._counters.timed_out += 1
                log.warning("Stopped %s after %g s", getattr(function, "__qualname__", function), timeout)
                raise TimeLimitExceeded(timeout) from None
            except asyncio.CancelledError:
                self._counters.cancelled += 1
                raise
            except (EOFError, OSError) as exc:
                self._counters.failed += 1
                raise RemoteError(f"The worker process died: {exc!r}") from None
            healthy = True
        finally:
            self._busy -= 1
            if healthy:
                idle.put_nowait(worker)
            else:
                await asyncio.shield(self._replace(worker, idle))
        if kind == "ok":
            self._counters.completed += 1
            return value
        if kind == "value_error":
            self._counters.completed += 1
            raise ValueError(value)
        self._counters.failed += 1
        raise RemoteError(value)

    def stats(self) -> RuntimeStats:
        return RuntimeStats("processes", self.size, len(self._respawns), self._busy, self._waiting, self.max_waiting,
                            **asdict(self._counters))


class InlineRunner:
    """Threads in this process, for tests and MDE_WORKERS=0. A thread past its time limit runs on unobserved."""

    def __init__(self, size: int = 4, max_waiting: int = 32) -> None:
        self.size = size
        self.max_waiting = max_waiting
        self._slots: asyncio.Semaphore | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._waiting = 0
        self._busy = 0
        self._counters = _Counters()

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        if self._slots is None or self._loop is not loop:
            self._loop = loop
            self._slots = asyncio.Semaphore(self.size)

    async def stop(self) -> None:
        self._slots = None

    async def run[A, R](self, function: Callable[[A], R], argument: A, *, timeout: float, bounded: bool = True) -> R:
        await self.start()
        assert self._slots is not None
        slots = self._slots
        if bounded and slots.locked() and self._waiting >= self.max_waiting:
            self._counters.rejected += 1
            raise Saturated
        self._waiting += 1
        try:
            await slots.acquire()
        finally:
            self._waiting -= 1
        self._busy += 1
        try:
            result = await asyncio.wait_for(asyncio.to_thread(function, argument), timeout)
        except TimeoutError:
            self._counters.timed_out += 1
            raise TimeLimitExceeded(timeout) from None
        except asyncio.CancelledError:
            self._counters.cancelled += 1
            raise
        except ValueError:
            self._counters.completed += 1
            raise
        except Exception:
            self._counters.failed += 1
            raise
        finally:
            self._busy -= 1
            slots.release()
        self._counters.completed += 1
        return result

    def stats(self) -> RuntimeStats:
        return RuntimeStats("threads", self.size, 0, self._busy, self._waiting, self.max_waiting, **asdict(self._counters))
