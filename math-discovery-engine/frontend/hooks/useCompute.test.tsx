// @vitest-environment jsdom
import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { makeQueryClient } from "@/app/providers";
import type { Action } from "@/state/workbench";
import { PLACEHOLDER_DOMAIN } from "@/types/domain";
import { useCompute } from "./useCompute";

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={makeQueryClient()}>{children}</QueryClientProvider>
);

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.unstubAllGlobals());

describe("useCompute", () => {
  it("dispatches start and success, with the transformed result", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(200, { data: [1, 2], provenance: { algorithm: "a", exactness: "exact", seed: 9 } })));
    const dispatch = vi.fn<(action: Action) => void>();
    const { result } = renderHook(() => useCompute(dispatch), { wrapper });
    act(() => result.current.run({ domain: PLACEHOLDER_DOMAIN, slot: "dataset", body: {}, ledger: "Batch", transform: (r) => r.data }));
    await waitFor(() => expect(dispatch).toHaveBeenCalledWith(expect.objectContaining({ type: "computeSucceeded",
      result: [1, 2],
      ledger: "Batch",
      computation: { domainId: PLACEHOLDER_DOMAIN.id, body: {}, provenance: { algorithm: "a", exactness: "exact", seed: 9 } },
    })));
    expect(dispatch.mock.calls[0][0]).toEqual({ type: "computeStarted", slot: "dataset", keep: undefined });
  });

  it("reports failures with their status, and can retry the same computation as a job", async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(json(504, { detail: "ran too long" }))
      .mockResolvedValueOnce(json(202, { id: "j", domain: "graph", state: "succeeded", result: { ok: true } }));
    vi.stubGlobal("fetch", fetch);
    const dispatch = vi.fn<(action: Action) => void>();
    const { result } = renderHook(() => useCompute(dispatch), { wrapper });
    act(() => result.current.run({ domain: PLACEHOLDER_DOMAIN, slot: "graph-3d", body: { raw_data: "K_5" } }));
    await waitFor(() => expect(dispatch).toHaveBeenCalledWith({ type: "computeFailed", failure: { message: "ran too long", status: 504 } }));
    act(() => result.current.retryAsJob());
    await waitFor(() => expect(dispatch).toHaveBeenCalledWith(expect.objectContaining({ type: "computeSucceeded", result: { ok: true } })));
    expect(fetch.mock.calls[1][0]).toMatch(/\/api\/v1\/jobs$/);
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ domain: "graph", input: { raw_data: "K_5" } });
  });

  it("a new computation cancels the running one, which reports nothing", async () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => {
      signals.push(init.signal!);
      if (signals.length === 1) {
        return new Promise((_, reject) => init.signal!.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))));
      }
      return Promise.resolve(json(200, { second: true }));
    }));
    const dispatch = vi.fn<(action: Action) => void>();
    const { result } = renderHook(() => useCompute(dispatch), { wrapper });
    act(() => result.current.run({ domain: PLACEHOLDER_DOMAIN, slot: "graph-3d", body: { n: 1 } }));
    await waitFor(() => expect(signals).toHaveLength(1));
    act(() => result.current.run({ domain: PLACEHOLDER_DOMAIN, slot: "graph-3d", body: { n: 2 } }));
    await waitFor(() => expect(dispatch).toHaveBeenCalledWith(expect.objectContaining({ type: "computeSucceeded", result: { second: true } })));
    expect(signals[0].aborted).toBe(true);
    expect(dispatch.mock.calls.some(([action]) => action.type === "computeFailed")).toBe(false);
  });
});
