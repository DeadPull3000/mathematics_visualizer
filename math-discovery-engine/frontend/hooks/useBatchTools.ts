"use client";

import { useMutation } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, type Dispatch } from "react";

import { ApiError, errorMessage, runAsJob, streamBatch, type BatchDataPoint, type OracleResponse } from "@/lib/api";
import type { Action } from "@/state/workbench";

const isAbort = (error: unknown) => error instanceof DOMException && error.name === "AbortError";

/** The batch explorer's streaming (stoppable, and stopped when the page goes) and its conjecture oracle. */
export function useBatchTools(dispatch: Dispatch<Action>, data: BatchDataPoint[] | undefined) {
  const stream = useRef<AbortController | null>(null);

  const startStream = useCallback(
    async (samples: number, seed?: number) => {
      stream.current?.abort();
      const own = new AbortController();
      stream.current = own;
      dispatch({ type: "streamStarted", total: samples });
      try {
        const { provenance } = await streamBatch(
          samples,
          (event) => dispatch({ type: "streamSample", sample: event.sample, current: event.current, total: event.total }),
          own.signal,
          seed
        );
        dispatch({
          type: "streamFinished",
          // The batch domain returns the same ensemble for the same seed, so that is the request to keep.
          computation: { domainId: "batch", body: { num_samples: samples }, provenance: provenance ?? null },
          ledger: `Streamed ${samples} graphs (SSE)`,
          now: Date.now(),
        });
      } catch (error) {
        dispatch({ type: "streamFinished", now: Date.now() });
        if (!own.signal.aborted && !isAbort(error)) {
          dispatch({
            type: "computeFailed",
            failure: { message: errorMessage(error), status: error instanceof ApiError ? error.status : 0 },
          });
        }
      }
    },
    [dispatch]
  );

  const stopStream = useCallback(() => stream.current?.abort(), []);
  useEffect(() => () => stream.current?.abort(), []);

  // A job, not a request: a large batch on a busy server can need longer than a request may take.
  // Its failure is reported beside the button, because the batch itself is still good.
  const asking = useRef<AbortController | null>(null);
  const oracle = useMutation({
    mutationFn: async (rows: BatchDataPoint[]) => {
      const own = new AbortController();
      asking.current = own;
      dispatch({ type: "oracle", oracle: null });
      const response = (await runAsJob("oracle", { batch_data: rows }, { signal: own.signal })) as unknown as OracleResponse;
      if (!own.signal.aborted) dispatch({ type: "oracle", oracle: response });
    },
  });

  const { mutate, reset } = oracle;
  // Laws belong to the batch they were found in: a new batch, or none, drops the question.
  useEffect(
    () => () => {
      asking.current?.abort();
      reset();
    },
    [data, reset]
  );
  const divine = useCallback(() => {
    if (data && data.length > 0) mutate(data);
  }, [data, mutate]);

  return { startStream, stopStream, divine, divining: oracle.isPending, divineError: oracle.error && errorMessage(oracle.error) };
}
