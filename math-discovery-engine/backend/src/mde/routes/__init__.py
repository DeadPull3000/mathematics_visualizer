"""
Routes
======
- ``/health`` and ``/metrics`` at the root.
- ``/api/v1/domains/{id}``: one computation route per registered domain (generated).
- ``/api/v1/...``: manifests, export, streaming, narration, cache and sessions.
- ``/api/v1/jobs`` and ``/api/v1/runtime``: background jobs and the runtime's counters (v1 only).
- ``/api/v1/export`` and ``/api/v1/labs``: programs for other systems, and guided labs (v1 only).

Everything under ``/api/v1`` was served under ``/api`` before; those paths still
work, are hidden from the OpenAPI schema, and carry a ``Deprecation`` header
naming their successor (see mde.app).
"""

from fastapi import APIRouter

from mde.domains.contract import API_PREFIX
from mde.domains.registry import domain_registry
from mde.routes.cache import router as cache_router
from mde.routes.compute import build_compute_router
from mde.routes.domains import router as domains_router
from mde.routes.export import router as export_router
from mde.routes.export import v1_router as export_v1_router
from mde.routes.health import router as health_router
from mde.routes.jobs import router as jobs_router
from mde.routes.labs import router as labs_router
from mde.routes.metrics import router as metrics_router
from mde.routes.narrator import router as narrator_router
from mde.routes.sessions import router as sessions_router
from mde.routes.stream import router as stream_router

LEGACY_PREFIX = "/api"

_SERVICE_ROUTERS = (domains_router, export_router, stream_router, narrator_router, cache_router, sessions_router)

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(metrics_router)
api_router.include_router(build_compute_router(domain_registry))
for _router in _SERVICE_ROUTERS:
    api_router.include_router(_router, prefix=API_PREFIX)
    api_router.include_router(_router, prefix=LEGACY_PREFIX, include_in_schema=False)
# New in v1: no legacy alias.
api_router.include_router(jobs_router, prefix=API_PREFIX)
api_router.include_router(export_v1_router, prefix=API_PREFIX)
api_router.include_router(labs_router, prefix=API_PREFIX)

__all__ = ["LEGACY_PREFIX", "api_router"]
