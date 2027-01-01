"""
Batch Streaming (Server-Sent Events)
====================================
Streams a random graph ensemble one sample at a time. The batch domain, POST
/api/v1/domains/batch, returns the same ensemble for the same seed, all at once.

The stream is reproducible and resumable. Sample ``i`` of the ensemble with
seed ``s`` depends only on ``(s, i)`` (mathcore.graph.sampling.stream_seed).
The first event, ``meta``, carries the seed; every sample event has the id
``s:i``. A client that loses the connection reconnects with that id in
``Last-Event-ID`` (browsers' EventSource does so by itself) and the stream
continues at sample ``i + 1`` of the same ensemble. While a sample is being
computed, a keep-alive comment goes out every ``MDE_SSE_HEARTBEAT_SEC``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from mathcore.graph.sampling import ensemble_provenance, generate_single_sample, new_seed, stream_seed
from mde import sse
from mde.config import settings
from mde.errors import new_error_id
from mde.models.limits import BATCH_MAX_SAMPLES
from mde.models.provenance import MAX_SEED, ProvenanceInfo

log = logging.getLogger("math-engine.routes.batch")
router = APIRouter(tags=["Batch Dataset Explorer"])


def parse_resume_point(last_event_id: str | None) -> tuple[int, int] | None:
    """The (seed, index) of a ``Last-Event-ID`` sent by this stream, or None if there is none to resume from."""
    if not last_event_id:
        return None
    seed_text, _, index_text = last_event_id.partition(":")
    try:
        seed, index = int(seed_text), int(index_text)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Last-Event-ID must be an event id from this stream, 'seed:index'.") from None
    if not (0 <= seed <= MAX_SEED and index >= -1):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Last-Event-ID is out of range.")
    return seed, index


def _sample(seed: int, index: int) -> dict:
    return generate_single_sample(index, seed=stream_seed(seed, index)).unwrap()


@router.get(
    "/stream-batch",
    summary="Stream random graph evaluations progressively via Server-Sent Events",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    responses={200: {"content": {"text/event-stream": {}}, "description": "meta, then one event per sample, then complete"}},
)
async def stream_batch(
    num_samples: int = Query(default=100, ge=5, le=BATCH_MAX_SAMPLES, description="Total number of graphs to generate and stream"),
    seed: int | None = Query(default=None, ge=0, le=MAX_SEED, description="Ensemble seed; omitted, a fresh one is drawn and sent in the meta event"),
    last_event_id: str | None = Header(default=None, description="Resume after this sample (sent by reconnecting clients)"),
) -> StreamingResponse:
    """Streams evaluated graph invariant vectors one by one via Server-Sent Events (SSE)."""
    resume = parse_resume_point(last_event_id)
    if resume is not None:
        seed, start = resume[0], resume[1] + 1
    else:
        seed, start = (new_seed() if seed is None else seed), 0

    async def sse_event_stream() -> AsyncIterator[str]:
        idx = start - 1  # defined before the loop so the cancellation handler can always log it
        try:
            yield sse.event({"seed": seed, "total": num_samples, "start": start}, name="meta", retry_ms=sse.RETRY_MS)
            for idx in range(start, num_samples):
                # CPU work goes to the threadpool so the event loop keeps serving other requests.
                work = run_in_threadpool(_sample, seed, idx)
                async for item in sse.await_with_heartbeats(work, settings.sse_heartbeat_sec):
                    if item is sse.HEARTBEAT:
                        yield sse.HEARTBEAT
                    else:
                        payload = {"current": idx + 1, "total": num_samples, "sample": item}
                        yield sse.event(payload, id=f"{seed}:{idx}")
                # Gentle asynchronous pause for progressive render cadence
                await asyncio.sleep(0.008)

            provenance = ProvenanceInfo.describe(ensemble_provenance(seed)).model_dump(mode="json")
            done = {"status": "complete", "total": num_samples, "seed": seed, "provenance": provenance}
            yield sse.event(done, name="complete")
        except asyncio.CancelledError:
            log.info("Batch streaming client disconnected at sample %d", idx)
            raise
        except Exception:
            error_id = new_error_id()
            log.exception("Streaming batch error %s", error_id)
            error_payload = {"error": f"Batch streaming failed (reference {error_id}).", "error_id": error_id}
            yield sse.event(error_payload, name="error")

    return StreamingResponse(sse_event_stream(), media_type="text/event-stream", headers=sse.STREAM_HEADERS)
