"""
Health checks
=============
- ``GET /health/live``: the process answers. Restart it when this fails.
- ``GET /health/ready``: at least one worker can compute. Send no traffic until this succeeds: a new
  server answers at once, but its worker processes need seconds to import their libraries.
- ``GET /health``: the liveness answer plus library versions, kept for existing clients.
"""

import networkx as nx
import numpy as np
from fastapi import APIRouter, Response, status

from mde import __version__
from mde.config import PROJECT_NAME
from mde.runtime.state import get_runner

router = APIRouter(tags=["Meta"])


@router.get(
    "/health",
    summary="Health check",
    response_description="Service liveness and library versions",
)
def health_check() -> dict:
    """
    Simple liveness probe.
    Returns 200 when the service is running and core libraries are available.
    """
    return {
        "status": "ok",
        "service": PROJECT_NAME,
        "version": __version__,
        "libraries": {
            "networkx": nx.__version__,
            "numpy": np.__version__,
        },
    }


@router.get("/health/live", summary="Liveness: the process answers")
def live() -> dict:
    return {"status": "ok"}


@router.get(
    "/health/ready",
    summary="Readiness: at least one worker can compute",
    responses={503: {"description": "Every worker is still starting"}},
)
def ready(response: Response) -> dict:
    stats = get_runner().stats()
    available = stats.workers - stats.starting
    if available < 1:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        response.headers["Retry-After"] = "2"
    return {"status": "ready" if available >= 1 else "starting", "workers": stats.workers, "workers_ready": max(available, 0)}
