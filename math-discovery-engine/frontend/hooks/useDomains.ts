"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, listDomainManifests, type DomainManifest } from "@/lib/api";
import { workspaceDomains, type Domain } from "@/types/domain";

export type DomainsState =
  | { status: "loading"; domains: Domain[]; manifests: DomainManifest[]; error: null }
  | { status: "ready"; domains: Domain[]; manifests: DomainManifest[]; error: null }
  | { status: "error"; domains: Domain[]; manifests: DomainManifest[]; error: string };

/** The registered domains, fetched once from GET /api/v1/domains, with a retry. */
export function useDomains(): DomainsState & { retry: () => void } {
  const [state, setState] = useState<DomainsState>({ status: "loading", domains: [], manifests: [], error: null });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    listDomainManifests()
      .then((manifests) => {
        if (!cancelled) setState({ status: "ready", domains: workspaceDomains(manifests), manifests, error: null });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const message = err instanceof ApiError ? err.detail : err instanceof Error ? err.message : String(err);
        setState({ status: "error", domains: [], manifests: [], error: message });
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading", domains: [], manifests: [], error: null });
    setAttempt((n) => n + 1);
  }, []);

  return { ...state, retry };
}
