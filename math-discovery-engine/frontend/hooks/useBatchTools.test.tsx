// @vitest-environment jsdom
import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { makeQueryClient } from "@/app/providers";
import type { BatchDataPoint } from "@/lib/api";
import type { Action } from "@/state/workbench";
import { useBatchTools } from "./useBatchTools";

const client = makeQueryClient();
const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={client}>{children}</QueryClientProvider>
);

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const batch = (vertices: number) => [{ vertices, edges: 1 }] as unknown as BatchDataPoint[];

function setup() {
  const dispatch = vi.fn<(action: Action) => void>();
  const hook = renderHook(({ data }) => useBatchTools(dispatch, data), { wrapper, initialProps: { data: batch(5) } });
  return { dispatch, ...hook };
}

afterEach(() => vi.unstubAllGlobals());

describe("the oracle", () => {
  it("runs as a job on the batch on screen", async () => {
    const fetch = vi.fn().mockResolvedValue(json(202, { id: "j", state: "succeeded", result: { laws: [] } }));
    vi.stubGlobal("fetch", fetch);
    const { dispatch, result } = setup();
    act(() => result.current.divine());
    await waitFor(() => expect(dispatch).toHaveBeenLastCalledWith({ type: "oracle", oracle: { laws: [] } }));
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ domain: "oracle", input: { batch_data: batch(5) } });
  });

  it("reports a failure beside the batch, and a new batch clears it", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      json(202, { id: "j", state: "failed", error: { status: 504, detail: "ran too long" } })));
    const { dispatch, result, rerender } = setup();
    act(() => result.current.divine());
    await waitFor(() => expect(result.current.divineError).toBe("ran too long"));
    expect(dispatch.mock.calls.some(([action]) => action.type === "computeFailed")).toBe(false);
    rerender({ data: batch(6) });
    await waitFor(() => expect(result.current.divineError).toBeNull());
  });

  it("drops an answer about a batch that has been replaced", async () => {
    let answer: (response: Response) => void = () => {};
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((resolve) => { answer = resolve; })));
    const { dispatch, result, rerender } = setup();
    act(() => result.current.divine());
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    rerender({ data: batch(6) });
    await waitFor(() => expect(result.current.divining).toBe(false));
    await act(async () => answer(json(202, { id: "j", state: "succeeded", result: { laws: [] } })));
    expect(dispatch.mock.calls.map(([action]) => action)).toEqual([{ type: "oracle", oracle: null }]);
    expect(result.current.divineError).toBeNull();
  });
});
