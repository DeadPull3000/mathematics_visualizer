"""
Visual Mathematical Discovery Engine - FastAPI Application Factory
===================================================================
Constructs and configures the FastAPI application: middleware, error
handlers, the execution runtime's lifecycle and the routes.

Middleware, outermost first:

1. CORS, so that every response, refusals included, carries its headers.
2. Request id, log line, metrics and trace, and unexpected errors (500).
3. Rate limit per client (429).
4. Body size limit (413).
5. Response headers: timing, and deprecation of pre-v1 paths.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from mathcore.threads import limit_threads
from mde import __version__
from mde.cache import math_cache
from mde.config import DESCRIPTION, PROJECT_NAME, settings
from mde.domains.contract import API_PREFIX
from mde.domains.registry import domain_registry
from mde.errors import install_error_handlers
from mde.middleware import BodySizeLimit, RateLimit, ResponseHeaders
from mde.observability import RequestContext, configure_logging, configure_tracing
from mde.routes import LEGACY_PREFIX, api_router
from mde.runtime.state import get_job_store, get_runner

# Setup logging
configure_logging(settings.log_level, settings.log_format)
log = logging.getLogger("math-engine")

_LEGACY_SUCCESSORS = domain_registry.legacy_successors()


def successor_of(path: str) -> str | None:
    """The /api/v1 path that replaces a deprecated /api path, or None for a current path."""
    if path in _LEGACY_SUCCESSORS:
        return _LEGACY_SUCCESSORS[path]
    if path.startswith(LEGACY_PREFIX + "/") and not path.startswith(API_PREFIX + "/"):
        return API_PREFIX + path[len(LEGACY_PREFIX):]
    return None


def _operation_id(route: APIRoute) -> str:
    """Operation ids are the endpoint names, which the generated TypeScript client uses."""
    return route.name


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    math_cache.configure(
        max_size=settings.cache_max_entries,
        default_ttl_seconds=settings.cache_ttl_sec,
        max_bytes=settings.cache_max_bytes,
        max_entry_bytes=settings.cache_max_entry_bytes,
    )
    runner = get_runner()
    await runner.start()  # worker processes start (and import the maths libraries) before the first request
    try:
        yield
    finally:
        await get_job_store().shutdown()
        await runner.stop()


def create_app() -> FastAPI:
    """Application factory for the Mathematical Discovery Engine backend."""
    # Before any request: the default BLAS pools oversubscribe many-core machines (mathcore.threads).
    limit_threads(settings.blas_threads)
    configure_tracing(settings.otel_endpoint)

    app = FastAPI(
        title=PROJECT_NAME,
        description=DESCRIPTION,
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
        generate_unique_id_function=_operation_id,
        lifespan=lifespan,
    )

    # Each add_middleware wraps the ones before it, so the last added is the outermost.
    app.add_middleware(ResponseHeaders, successor_of=successor_of)
    app.add_middleware(BodySizeLimit, max_bytes=settings.max_body_bytes)
    app.add_middleware(RateLimit, per_minute=settings.rate_limit_per_minute, burst=settings.rate_limit_burst)
    app.add_middleware(RequestContext)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # The API uses no cookies, so credentialed CORS stays off.
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        # Let browser code read why it was refused or told to wait, and how a result was served.
        expose_headers=["Retry-After", "X-Cache", "X-Result-Complete", "X-Process-Time-Ms", "X-Request-ID", "Location",
                        "Deprecation", "Link"],
    )

    # Unexpected errors: log in full server-side, return only a reference id to the client
    install_error_handlers(app)

    # Mount unified API routes
    app.include_router(api_router)

    return app


app = create_app()
