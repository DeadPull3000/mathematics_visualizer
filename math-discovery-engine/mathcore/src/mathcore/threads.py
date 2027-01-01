"""
Thread pools
============
NumPy and SciPy each ship their own OpenBLAS, and each starts one thread per
logical CPU by default. On a machine with many cores the pools oversubscribe
the processor. On an 18-thread hybrid CPU, a 1,000 x 1,000 symmetric
eigendecomposition took 42 s with the default pools and 0.4 s with one thread
each. The non-symmetric eigenvalues of a 600 x 600 matrix took 42 s and 0.6 s.
mathcore's matrices have at most a few thousand rows, too few for BLAS
threads to help. Applications should cap the pools once, at start-up::

    from mathcore.threads import limit_threads
    limit_threads(1)

Importing mathcore does not do this, because the thread pools belong to the
process, not to the library.
"""

from __future__ import annotations

import os
from typing import Any

from threadpoolctl import threadpool_info, threadpool_limits

# Read by OpenBLAS, OpenMP and MKL when they load: they cover libraries loaded after limit_threads.
THREAD_VARIABLES = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def limit_threads(n: int) -> None:
    """
    Cap every BLAS and OpenMP thread pool in this process at ``n`` threads.
    This covers pools already loaded and, through the environment, pools
    loaded later and child processes.
    """
    if n < 1:
        raise ValueError("The thread limit must be at least 1.")
    for variable in THREAD_VARIABLES:
        os.environ[variable] = str(n)
    # Load NumPy's and SciPy's OpenBLAS now, so the limit below reaches both.
    import numpy  # noqa: F401
    import scipy.linalg  # noqa: F401

    threadpool_limits(limits=n)


def thread_pools() -> list[dict[str, Any]]:
    """The BLAS and OpenMP pools loaded in this process: library, version and thread count."""
    return [
        {
            "api": info["user_api"],
            "library": info["internal_api"],
            "version": info.get("version"),
            "threads": info["num_threads"],
        }
        for info in threadpool_info()
    ]
