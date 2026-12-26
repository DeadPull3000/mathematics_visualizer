"use client";

import { useMutation } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, type Dispatch } from "react";

import { ApiError, errorMessage, processOracle, streamBatch, type BatchDataPoint } from "@/lib/api";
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

  const oracle = useMutation({
    mutationFn: (rows: BatchDataPoint[]) =>
      processOracle({ batch_data: rows as unknown as Record<string, number>[] }),
    onMutate: () => dispatch({ type: "conjectures", conjectures: null }),
    onSuccess: (response) => dispatch({ type: "conjectures", conjectures: response.conjectures }),
    onError: (error) =>
      dispatch({
        type: "computeFailed",
        failure: { message: errorMessage(error), status: error instanceof ApiError ? error.status : 0 },
      }),
  });

  const { mutate } = oracle;
  const divine = useCallback(() => {
    if (data && data.length > 0) mutate(data);
  }, [data, mutate]);

  return { startStream, stopStream, divine, divining: oracle.isPending };
}
