"use client";

import { useQuery } from "@tanstack/react-query";

import { errorMessage, listDomainManifests, type DomainManifest } from "@/lib/api";
import { workspaceDomains, type Domain } from "@/types/domain";

export type DomainsState =
  | { status: "loading"; domains: Domain[]; manifests: DomainManifest[]; error: null }
  | { status: "ready"; domains: Domain[]; manifests: DomainManifest[]; error: null }
  | { status: "error"; domains: Domain[]; manifests: DomainManifest[]; error: string };

export const DOMAINS_QUERY_KEY = ["domains"] as const;

/** The registered domains from GET /api/v1/domains: fetched once, retried on network errors, with a manual retry. */
export function useDomains(): DomainsState & { retry: () => void } {
  const query = useQuery({
    queryKey: DOMAINS_QUERY_KEY,
    queryFn: ({ signal }) => listDomainManifests({ signal }),
    select: (manifests) => ({ manifests, domains: workspaceDomains(manifests) }),
  });
  const retry = () => void query.refetch();
  if (query.isPending || (query.isError && query.isFetching)) {
    return { status: "loading", domains: [], manifests: [], error: null, retry };
  }
  if (query.isError) {
    return { status: "error", domains: [], manifests: [], error: errorMessage(query.error), retry };
  }
  return { status: "ready", domains: query.data.domains, manifests: query.data.manifests, error: null, retry };
}
