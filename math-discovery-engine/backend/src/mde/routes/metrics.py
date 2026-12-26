"""``GET /metrics``: counters for Prometheus (mde.observability)."""

from fastapi import APIRouter, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from mde.config import settings
from mde.observability import metrics

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
async def prometheus() -> Response:
    if not settings.metrics:
        raise HTTPException(404, "Metrics are turned off.")
    return Response(generate_latest(metrics), media_type=CONTENT_TYPE_LATEST)
