"""Functions for tests/test_runtime.py to run in worker processes: they must be importable by name there."""

from __future__ import annotations

import os
import threading
import time


def pid(_: object = None) -> int:
    return os.getpid()


def sleep_then_pid(seconds: float) -> int:
    time.sleep(seconds)
    return os.getpid()


def raise_value_error(message: str) -> None:
    raise ValueError(message)


def raise_runtime_error(message: str) -> None:
    raise RuntimeError(message)


def exit_process(code: int) -> None:
    os._exit(code)


def unpicklable(_: object) -> threading.Lock:
    return threading.Lock()
