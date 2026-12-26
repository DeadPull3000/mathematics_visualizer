"use client";

import { useQuery } from "@tanstack/react-query";

import { listLabs } from "@/lib/api";

/** The guided labs, fetched when they are first needed. */
export function useLabs(enabled: boolean) {
  return useQuery({ queryKey: ["labs"], queryFn: ({ signal }) => listLabs({ signal }), enabled, staleTime: Infinity });
}
