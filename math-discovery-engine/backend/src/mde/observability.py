"""
Observability
=============
- **Request ids.** Every request has one: the caller's ``X-Request-ID`` if it is well formed, else a new one.
  It is returned in the response and attached to every log line written while serving the request, including
  those of a job the request started.
- **Logs.** ``MDE_LOG_FORMAT=json`` writes one JSON object per line. One line per request replaces uvicorn's
  access log; it has the route's template, not the URL, so no user input from the URL is logged.
- **Metrics.** ``GET /metrics`` in Prometheus format (``MDE_METRICS=false`` turns it off): requests by route and
  status, computations by domain and outcome, and the state of the workers, the jobs and the result cache.
- **Traces.** With the ``otel`` extra installed and ``MDE_OTEL_ENDPOINT`` set, one span per request, continuing
  the caller's trace, and one per computation inside it.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from prometheus_client import CollectorRegistry, Counter, Histogram
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, Metric
from prometheus_client.registry import Collector
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mde.errors import internal_error_response

log = logging.getLogger("math-engine.http")

request_id_var: ContextVar[str | None] = ContextVar("mde_request_id", default=None)
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
_QUIET_PATHS = frozenset({"/health", "/health/live", "/health/ready", "/metrics"})  # polled: logged at DEBUG

# --------------------------------------------------------------------------------------------
# Logs
# --------------------------------------------------------------------------------------------

_STANDARD_FIELDS = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "request_id", "taskName", "color_message"}


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line: time, level, logger, message, request_id, any ``extra`` fields, exception."""

    def format(self, record: logging.LogRecord) -> str:
        moment = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
        entry: dict[str, Any] = {
            "time": f"{moment}.{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", "-")
        if request_id != "-":
            entry["request_id"] = request_id
        entry |= {k: v for k, v in vars(record).items() if k not in _STANDARD_FIELDS}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(level: str, log_format: str) -> None:
    """Send every log line of the process, uvicorn's included, through one handler."""
    handler = logging.StreamHandler()
    handler.addFilter(_RequestIdFilter())
    handler.setFormatter(
        JsonFormatter() if log_format == "json" else logging.Formatter(
            "%(asctime)s  %(levelname)-8s  %(name)s [%(request_id)s] -- %(message)s", "%Y-%m-%dT%H:%M:%S"
        )
    )
    logging.basicConfig(level=level, handlers=[handler])
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    logging.getLogger("alembic").setLevel(logging.WARNING)  # it narrates every step at INFO
    access = logging.getLogger("uvicorn.access")  # replaced by RequestContext's line
    access.handlers.clear()
    access.propagate = False


# --------------------------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------------------------

metrics = CollectorRegistry()
REQUESTS = Counter("mde_http_requests", "HTTP requests answered", ["method", "route", "status"], registry=metrics)
REQUEST_SECONDS = Histogram(
    "mde_http_request_seconds", "Time to the response headers", ["route"], registry=metrics,
    buckets=(0.005, 0.02, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
COMPUTATIONS = Counter(
    "mde_computations", "Domain computations by outcome (cached: answered from the result cache)",
    ["domain", "outcome"], registry=metrics,
)
COMPUTE_SECONDS = Histogram(
    "mde_compute_seconds", "Time to compute a result, waiting for a worker included", ["domain"], registry=metrics,
    buckets=(0.005, 0.02, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120),
)


class _StateCollector(Collector):
    """Reads the runtime's, the jobs' and the cache's own counters when Prometheus asks."""

    def describe(self) -> list[Metric]:
        return []

    def collect(self) -> Iterator[Metric]:
        from mde.cache import math_cache
        from mde.runtime.state import get_job_store, get_runner

        runtime = get_runner().stats()
        workers = GaugeMetricFamily("mde_workers", "Workers by state", labels=["state"])
        available = runtime.workers - runtime.starting
        for state, count in (("starting", runtime.starting), ("busy", runtime.busy), ("idle", available - runtime.busy)):
            workers.add_metric([state], max(count, 0))
        yield workers
        yield GaugeMetricFamily("mde_queue_length", "Computations waiting for a worker", value=runtime.waiting)
        yield CounterMetricFamily("mde_worker_restarts", "Workers replaced after a kill or crash", value=runtime.restarts)
        yield GaugeMetricFamily("mde_jobs_active", "Background jobs not finished", value=get_job_store().stats()["active"])
        cache = math_cache.stats()
        yield GaugeMetricFamily("mde_cache_bytes", "Bytes held by the result cache", value=cache["bytes"])
        yield GaugeMetricFamily("mde_cache_entries", "Results held by the result cache", value=cache["size"])


metrics.register(_StateCollector())

# --------------------------------------------------------------------------------------------
# Traces
# --------------------------------------------------------------------------------------------

_tracer: Any = None


def configure_tracing(endpoint: str | None) -> None:
    """Export spans to an OTLP/HTTP endpoint, such as http://localhost:4318/v1/traces. None: no tracing."""
    global _tracer
    if endpoint is None:
        return
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError as exc:
        raise RuntimeError(
            "MDE_OTEL_ENDPOINT is set but OpenTelemetry is not installed: install math-discovery-engine[otel]."
        ) from exc
    provider = TracerProvider(resource=Resource.create({"service.name": "math-discovery-engine"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    _tracer = provider.get_tracer("mde")


@contextmanager
def span(name: str, attributes: dict[str, Any] | None = None, carrier: dict[str, str] | None = None) -> Iterator[Any]:
    """A trace span, continuing the trace in ``carrier`` (request headers) if given. None when tracing is off."""
    if _tracer is None:
        yield None
        return
    from opentelemetry.propagate import extract

    context = extract(carrier) if carrier else None
    with _tracer.start_as_current_span(name, context=context, attributes=attributes or {}) as current:
        yield current


# --------------------------------------------------------------------------------------------
# Middleware
# --------------------------------------------------------------------------------------------


class RequestContext:
    """Gives each request its id, log line, metrics and span, and turns an unexpected error into a 500.

    Starlette would answer unexpected errors outside every middleware, without CORS headers, and a browser
    then hides the response, reference id included. So they are answered here, inside the CORS middleware.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers", [])}
        given = headers.get("x-request-id", "")
        request_id = given if _REQUEST_ID.match(given) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        method = scope["method"] if scope["method"] in _METHODS else "OTHER"
        started = time.perf_counter()
        status: int | None = None
        seconds = 0.0

        async def send_with_id(message: Message) -> None:
            nonlocal status, seconds
            if message["type"] == "http.response.start":
                status, seconds = message["status"], time.perf_counter() - started
                message = {**message, "headers": [*message.get("headers", []), (b"x-request-id", request_id.encode())]}
            await send(message)

        try:
            with span(f"{method} request", {"http.request.method": method, "mde.request_id": request_id}, headers) as current:
                try:
                    await self.app(scope, receive, send_with_id)
                except Exception as exc:
                    response = internal_error_response(method, scope["path"], exc)
                    if status is not None:
                        raise  # the response has begun: the server can only drop the connection
                    await response(scope, receive, send_with_id)
                finally:
                    # The router records the matched route in the scope.
                    route = getattr(scope.get("route"), "path", "unmatched")
                    if current is not None:
                        current.update_name(f"{method} {route}")
                        current.set_attributes({"http.route": route, "http.response.status_code": status or 0})
        finally:
            # 499: the client left before there was an answer
            shown = status if status is not None else 499
            REQUESTS.labels(method, route, str(shown)).inc()
            if status is not None:
                REQUEST_SECONDS.labels(route).observe(seconds)
            log.log(
                logging.DEBUG if scope["path"] in _QUIET_PATHS else logging.INFO,
                "%s %s %d", method, route, shown,
                extra={"method": method, "route": route, "status": shown, "ms": round(seconds * 1000, 2)},
            )
            request_id_var.reset(token)
