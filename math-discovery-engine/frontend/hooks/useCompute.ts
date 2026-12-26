"use client";

import { useMutation } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState, type Dispatch } from "react";

import { endpointOf } from "@/components/workbench/registry";
import { ApiError, computeDomain, errorMessage, runAsJob, type JobView, type Provenance } from "@/lib/api";
import type { Action, ResultSlot } from "@/state/workbench";
import type { Domain } from "@/types/domain";

export interface ComputeJob {
  domain: Domain;
  slot: ResultSlot;
  body: Record<string, unknown>;
  /** Starts the laboratory ledger on success. Omitted for recomputations after a cut. */
  ledger?: string;
  transform?: (response: Record<string, unknown>) => unknown;
  /** Keep the current result on screen while this runs. */
  keep?: boolean;
  /** Run as a background job, which may take longer than a request (after a 504). */
  asJob?: boolean;
}

const isAbort = (error: unknown) => error instanceof DOMException && error.name === "AbortError";

/**
 * Runs domain computations through a TanStack Query mutation. Starting one cancels the one still running,
 * and so does leaving the page; `cancel` stops it on request (for a job, the server stops the worker too).
 * After a 504 (the request time limit), `retryAsJob` runs the same computation as a background job.
 */
export function useCompute(dispatch: Dispatch<Action>) {
  const controller = useRef<AbortController | null>(null);
  const lastJob = useRef<ComputeJob | null>(null);
  const [job, setJob] = useState<JobView | null>(null);

  const mutation = useMutation({
    mutationFn: async (request: ComputeJob) => {
      controller.current?.abort();
      const own = new AbortController();
      controller.current = own;
      const response = request.asJob
        ? await runAsJob(request.domain.id, request.body, { signal: own.signal, onState: setJob })
        : await computeDomain(endpointOf(request.domain), request.body, { signal: own.signal });
      return {
        result: request.transform ? request.transform(response) : response,
        provenance: (response.provenance as Provenance | null | undefined) ?? null,
      };
    },
    onMutate: (request) => {
      lastJob.current = request;
      dispatch({ type: "computeStarted", slot: request.slot, keep: request.keep });
    },
    onSuccess: ({ result, provenance }, request) => {
      dispatch({
        type: "computeSucceeded",
        slot: request.slot,
        result,
        computation: { domainId: request.domain.id, body: request.body, provenance },
        ledger: request.ledger,
        now: Date.now(),
      });
    },
    onError: (error) => {
      if (isAbort(error)) return; // cancelled by the user or by a newer computation: nothing to report
      dispatch({
        type: "computeFailed",
        failure: { message: errorMessage(error), status: error instanceof ApiError ? error.status : 0 },
      });
    },
    onSettled: () => setJob(null),
  });

  useEffect(() => () => controller.current?.abort(), []);

  const { mutate } = mutation;
  const run = useCallback((request: ComputeJob) => mutate(request), [mutate]);
  const cancel = useCallback(() => controller.current?.abort(), []);
  const retryAsJob = useCallback(() => {
    if (lastJob.current) mutate({ ...lastJob.current, asJob: true });
  }, [mutate]);

  return { run, cancel, retryAsJob, isRunning: mutation.isPending, job };
}
