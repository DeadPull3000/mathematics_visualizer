"""
Worker process
==============
Runs one computation at a time for the pool in mde.runtime.pool. A worker
first imports everything the domains use (torch alone can take seconds), then
sends ``("ready", pid)``: the pool hands it no work before that, so import
time never counts against a request's time limit. Then it repeatedly
receives ``(function, argument, request_id)`` over a pipe (the function is
pickled by reference, so it must be a module-level function; the id goes on
the log lines written meanwhile) and answers with one of:

- ``("ok", value)``
- ``("value_error", message)``: input the user can fix (HTTP 400)
- ``("internal", traceback)``: anything else, including a result that fails
  its own model (HTTP 500)

The parent kills a worker that runs past its time limit and starts a new one,
so nothing here needs to be interruptible.
"""

from __future__ import annotations

import os
import traceback
from multiprocessing.connection import Connection
from typing import Any

# Imported before the worker reports ready. The registry imports every domain and, through them, NumPy,
# SciPy, NetworkX, SymPy and torch.
_WARM_MODULES = ("numpy", "scipy.linalg", "networkx", "sympy", "mde.domains.registry")


def main(conn: Connection, blas_threads: int, log_level: str) -> None:
    from mathcore.threads import limit_threads
    from mde.config import settings
    from mde.observability import configure_logging, request_id_var

    configure_logging(log_level, settings.log_format)

    limit_threads(blas_threads)
    for name in _WARM_MODULES:
        __import__(name)
    from pydantic import ValidationError

    conn.send(("ready", os.getpid()))
    while True:
        try:
            message = conn.recv()
        except (EOFError, OSError):
            return  # the parent closed the pipe: shut down
        if message is None:
            return
        function, argument, request_id = message
        request_id_var.set(request_id)
        reply: tuple[str, Any]
        try:
            reply = ("ok", function(argument))
        except ValidationError:
            reply = ("internal", traceback.format_exc())
        except ValueError as exc:
            reply = ("value_error", str(exc))
        except BaseException:  # noqa: BLE001 - every failure is reported to the parent, which logs it
            reply = ("internal", traceback.format_exc())
        try:
            conn.send(reply)
        except Exception:  # noqa: BLE001 - e.g. an unpicklable value: report that instead
            conn.send(("internal", traceback.format_exc()))
