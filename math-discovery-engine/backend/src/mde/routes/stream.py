"""
Batch Dataset Explorer Routes & Server-Sent Events (SSE) (Phase 4)
==================================================================
Provides synchronous batch evaluation and real-time incremental SSE streaming.
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from mathcore.graph.sampling import generate_batch_data, generate_single_sample
from mde.errors import new_error_id
from mde.models.batch import BatchRequest, BatchResponse
from mde.models.limits import BATCH_MAX_SAMPLES

log = logging.getLogger("math-engine.routes.batch")
router = APIRouter(tags=["Batch Dataset Explorer"])


@router.post(
    "/api/process-batch",
    response_model=BatchResponse,
    summary="Generate a batch of random graphs and invariants",
    status_code=status.HTTP_200_OK,
)
def process_batch(payload: BatchRequest) -> BatchResponse:
    """Generate a random dataset of Erdos-Renyi graphs with topological invariants."""
    return BatchResponse(data=generate_batch_data(payload.num_samples).unwrap())


@router.get(
    "/api/stream-batch",
    summary="Stream random graph evaluations progressively via Server-Sent Events",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
)
async def stream_batch(
    num_samples: int = Query(default=100, ge=5, le=BATCH_MAX_SAMPLES, description="Total number of graphs to generate and stream"),
) -> StreamingResponse:
    """Streams evaluated graph invariant vectors one-by-one via Server-Sent Events (SSE)."""
    async def sse_event_stream():
        idx = -1  # defined before the loop so the cancellation handler can always log it
        try:
            for idx in range(num_samples):
                # CPU work goes to the threadpool so the event loop keeps serving other requests.
                sample = (await run_in_threadpool(generate_single_sample, idx)).unwrap()
                payload = json.dumps({
                    "current": idx + 1,
                    "total": num_samples,
                    "sample": sample,
                })
                yield f"data: {payload}\n\n"
                # Gentle asynchronous pause for progressive render cadence
                await asyncio.sleep(0.008)

            yield f"event: complete\ndata: {json.dumps({'status': 'complete', 'total': num_samples})}\n\n"
        except asyncio.CancelledError:
            log.info("Batch streaming client disconnected at sample %d", idx)
        except Exception:
            error_id = new_error_id()
            log.exception("Streaming batch error %s", error_id)
            error_payload = {"error": f"Batch streaming failed (reference {error_id}).", "error_id": error_id}
            yield f"event: error\ndata: {json.dumps(error_payload)}\n\n"

    return StreamingResponse(
        sse_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
