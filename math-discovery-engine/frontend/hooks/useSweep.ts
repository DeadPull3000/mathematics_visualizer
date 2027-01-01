"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { endpointOf, featureFor } from "@/components/workbench/registry";
import { ApiError, computeDomain, errorMessage, type Provenance } from "@/lib/api";
import type { Domain } from "@/types/domain";

export interface SweepStep {
  t: number;
  text: string;
  body: Record<string, unknown>;
  /** Absent when this value could not be computed; `error` says why. */
  result?: unknown;
  provenance?: Provenance | null;
  error?: string;
}

const isAbort = (error: unknown) => error instanceof DOMException && error.name === "AbortError";

function pause(seconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, seconds * 1000);
    signal.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new DOMException("Stopped", "AbortError"));
    }, { once: true });
  });
}

/**
 * Computes one step after another, so that a sweep never takes more than one of the server's workers, and waits
 * when the server asks it to. A step that fails is kept with its message and the sweep goes on.
 */
export function useSweep(domain: Domain) {
  const [steps, setSteps] = useState<SweepStep[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  const start = useCallback(
    async (planned: Pick<SweepStep, "t" | "text" | "body">[]) => {
      controller.current?.abort();
      const own = new AbortController();
      controller.current = own;
      setSteps([]);
      setTotal(planned.length);
      const { transform } = featureFor(domain.renderer);
      try {
        for (const step of planned) {
          let done: SweepStep | null = null;
          for (let attempt = 0; done === null; attempt++) {
            try {
              const response = await computeDomain(endpointOf(domain), step.body, { signal: own.signal });
              const provenance = (response.provenance as Provenance | null | undefined) ?? null;
              done = { ...step, result: transform ? transform(response) : response, provenance };
            } catch (error) {
              if (isAbort(error)) throw error;
              const busy = error instanceof ApiError && (error.status === 429 || error.status === 503) && attempt < 5;
              if (busy) await pause(Math.min(error.retryAfter ?? 1, 30), own.signal);
              else done = { ...step, error: errorMessage(error) };
            }
          }
          const finished = done;
          setSteps((before) => (own.signal.aborted ? before : [...before, finished]));
        }
      } catch (error) {
        if (!isAbort(error)) throw error;
      } finally {
        if (controller.current === own) setTotal(null);
      }
    },
    [domain]
  );
  const stop = useCallback(() => controller.current?.abort(), []);
  return { steps, total, start, stop };
}
