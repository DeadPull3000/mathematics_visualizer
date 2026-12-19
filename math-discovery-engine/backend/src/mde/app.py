"""
Visual Mathematical Discovery Engine - FastAPI Application Factory
===================================================================
Constructs and configures the FastAPI application instance with middleware,
CORS policies, lifecycle events, and modular routes.
"""

from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from starlette.responses import Response

from mathcore.threads import limit_threads
from mde import __version__
from mde.cache import generate_cache_key, math_cache
from mde.config import DESCRIPTION, PROJECT_NAME, settings
from mde.domains.contract import API_PREFIX
from mde.domains.registry import domain_registry
from mde.errors import install_error_handlers
from mde.routes import LEGACY_PREFIX, api_router

# Setup logging
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s  %(levelname)-8s  %(name)s -- %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("math-engine")

# Deterministic POST routes whose responses may be cached -> the canonical path their entries share,
# so a request to a legacy path and to its /api/v1 successor hit the same entry.
_NARRATE = f"{API_PREFIX}/narrate"
CACHED_PATHS: dict[str, str] = {
    **domain_registry.cached_paths(),
    _NARRATE: _NARRATE,
    f"{LEGACY_PREFIX}/narrate": _NARRATE,
}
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


def create_app() -> FastAPI:
    """Application factory for the Mathematical Discovery Engine backend."""
    # Before any request: the default BLAS pools oversubscribe many-core machines (mathcore.threads).
    limit_threads(settings.blas_threads)

    app = FastAPI(
        title=PROJECT_NAME,
        description=DESCRIPTION,
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
        generate_unique_id_function=_operation_id,
    )

    # Performance, Caching & Timing Middleware
    @app.middleware("http")
    async def add_process_time_and_cache(request: Request, call_next):
        """Pure functional caching and timing observability middleware."""
        t0 = time.perf_counter()
        path = request.url.path

        if request.method == "POST" and path in CACHED_PATHS:
            body = await request.body()
            key = generate_cache_key(CACHED_PATHS[path], body)
            cached_entry = math_cache.get(key)

            if cached_entry:
                elapsed_ms = (time.perf_counter() - t0) * 1000
                res = Response(
                    content=cached_entry["content"],
                    status_code=200,
                    media_type="application/json",
                )
                res.headers["X-Cache"] = "HIT"
                res.headers["X-Cache-Key"] = key[:12]
                res.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
                return res

            # Cache miss: compute and populate cache
            response = await call_next(request)
            if response.status_code == 200:
                if hasattr(response, "body"):
                    full_body = response.body
                elif hasattr(response, "body_iterator"):
                    chunks = [c async for c in response.body_iterator]
                    full_body = b"".join(chunks)
                else:
                    full_body = b""

                math_cache.set(key, {"content": full_body})
                elapsed_ms = (time.perf_counter() - t0) * 1000
                new_res = Response(
                    content=full_body,
                    status_code=200,
                    headers=dict(response.headers),
                    media_type=response.media_type or "application/json",
                )
                new_res.headers["X-Cache"] = "MISS"
                new_res.headers["X-Cache-Key"] = key[:12]
                new_res.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
                return new_res

            elapsed_ms = (time.perf_counter() - t0) * 1000
            response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
            return response

        # Non-cached routes
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response

    # Pre-v1 paths still work; tell clients where they moved (RFC 9745 Deprecation, RFC 8288 Link).
    @app.middleware("http")
    async def mark_deprecated_paths(request: Request, call_next):
        response = await call_next(request)
        successor = successor_of(request.url.path)
        if successor is not None:
            response.headers["Deprecation"] = "true"
            response.headers["Link"] = f'<{successor}>; rel="successor-version"'
        return response

    # CORS is added last, so it is the outermost middleware: every response gets its headers, including
    # cache hits, which the cache middleware returns without calling the layers inside it.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # The API uses no cookies or auth headers, so credentialed CORS stays off.
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Unexpected errors: log in full server-side, return only a reference id to the client
    install_error_handlers(app)

    # Mount unified API routes
    app.include_router(api_router)

    return app


app = create_app()
