// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, computeDomain, errorMessage, formatDetail, runAsJob, streamBatch } from "./api";

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

function mockFetch(...responses: ((url: string, init: RequestInit) => Response | Promise<Response>)[]) {
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    const next = responses.shift();
    if (!next) throw new Error(`unexpected request ${init.method ?? "GET"} ${url}`);
    return next(url, init);
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

describe("errors", () => {
  it("formats FastAPI's detail, including validation errors", () => {
    expect(formatDetail("plain")).toBe("plain");
    expect(formatDetail([{ loc: ["body", "input", "raw_data"], msg: "Field required" }, { msg: "Another" }]))
      .toBe("input.raw_data: Field required\nAnother");
    expect(formatDetail({ odd: true })).toBeNull();
    expect(errorMessage(new ApiError(400, "why"))).toBe("why");
    expect(errorMessage("text")).toBe("text");
  });
});

describe("apiFetch (through computeDomain)", () => {
  it("returns the body, noting how it was served", async () => {
    mockFetch(() => json(200, { answer: 42 }, { "X-Cache": "HIT", "X-Process-Time-Ms": "1.5" }));
    await expect(computeDomain("/api/v1/domains/x", {})).resolves.toEqual({ answer: 42, _cacheStatus: "HIT", _latencyMs: 1.5 });
  });

  it("turns a 422 into readable lines and keeps Retry-After of a 503", async () => {
    mockFetch(
      () => json(422, { detail: [{ loc: ["body", "formula"], msg: "Field required" }] }),
      () => json(503, { detail: "busy" }, { "Retry-After": "2" })
    );
    await expect(computeDomain("/x", {})).rejects.toMatchObject({ status: 422, detail: "formula: Field required" });
    const busy = await computeDomain("/x", {}).catch((e: ApiError) => e);
    expect(busy).toMatchObject({ status: 503, retryAfter: 2, isBusy: true });
  });

  it("marks a 504 as a time limit", async () => {
    mockFetch(() => json(504, { detail: "ran too long" }));
    const error = await computeDomain("/x", {}).catch((e: ApiError) => e);
    expect(error.isTimeLimit).toBe(true);
  });

  const hang = (_url: string, init: RequestInit) =>
    new Promise<Response>((_, reject) => init.signal!.addEventListener("abort", () => reject(init.signal!.reason)));

  it("lets the caller's cancellation through as an AbortError", async () => {
    mockFetch(hang);
    const controller = new AbortController();
    const pending = computeDomain("/x", {}, { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
  });

  it("gives up after its timeout with a message", async () => {
    mockFetch(hang);
    await expect(computeDomain("/x", {}, { timeoutMs: 20 })).rejects.toMatchObject({ status: 0, detail: expect.stringMatching(/did not answer/) });
  });

  it("keeps the content type when the caller passes headers", async () => {
    const fetch = mockFetch(() => json(200, {}));
    await computeDomain("/x", { a: 1 });
    const headers = fetch.mock.calls[0][1].headers as Record<string, string>;
    expect(headers["Content-Type"]).toBe("application/json");
  });
});

describe("runAsJob", () => {
  const job = (state: string, extra: Record<string, unknown> = {}) => ({ id: "j1", domain: "variety", state, ...extra });

  it("submits, polls until done, and resolves with the result", async () => {
    vi.useFakeTimers();
    const fetch = mockFetch(
      () => json(202, job("queued")),
      () => json(200, job("running")),
      () => json(200, job("succeeded", { result: { faces: [1] } }))
    );
    const states: string[] = [];
    const pending = runAsJob("variety", { formula: "x" }, { onState: (j) => states.push(j.state) });
    await vi.runAllTimersAsync();
    await expect(pending).resolves.toEqual({ faces: [1] });
    expect(states).toEqual(["queued", "running", "succeeded"]);
    expect(JSON.parse(fetch.mock.calls[0][1].body as string)).toEqual({ domain: "variety", input: { formula: "x" } });
    vi.useRealTimers();
  });

  it("rejects with the status the synchronous route would have given", async () => {
    mockFetch(() => json(202, job("failed", { error: { status: 400, detail: "bad formula" } })));
    await expect(runAsJob("variety", {})).rejects.toMatchObject({ status: 400, detail: "bad formula" });
  });

  it("cancels the job on the server when the caller aborts", async () => {
    const fetch = mockFetch(
      () => json(202, job("running")),
      (_url, init) => {
        expect(init.method).toBe("DELETE");
        return json(200, job("cancelled"));
      }
    );
    const controller = new AbortController();
    const pending = runAsJob("variety", {}, { signal: controller.signal });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    controller.abort();
    await expect(pending).rejects.toBeDefined();
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(fetch.mock.calls[1][0]).toMatch(/\/api\/v1\/jobs\/j1$/);
  });
});

describe("streamBatch", () => {
  const encoder = new TextEncoder();
  const sample = (i: number) => `id: 5:${i}\ndata: ${JSON.stringify({ current: i + 1, total: 3, sample: { id: i } })}\n\n`;

  /** A response body delivering the chunks one read at a time, then ending, or failing like a dropped connection. */
  function stream(chunks: string[], fail = false) {
    return () => {
      const queue = [...chunks];
      return new Response(
        new ReadableStream({
          pull(controller) {
            const chunk = queue.shift();
            if (chunk !== undefined) controller.enqueue(encoder.encode(chunk));
            else if (fail) controller.error(new TypeError("connection reset"));
            else controller.close();
          },
        }),
        { status: 200, headers: { "Content-Type": "text/event-stream" } }
      );
    };
  }

  it("reconnects after a dropped connection and resumes after the last sample", async () => {
    const fetch = mockFetch(
      stream(['retry: 1\nevent: meta\ndata: {"seed":5}\n\n', sample(0)], true),
      stream([": keep-alive\n\n", sample(1), sample(2), 'event: complete\ndata: {"status":"complete","provenance":{"algorithm":"G(n,p)","exactness":"numeric","seed":5}}\n\n'])
    );
    const seen: number[] = [];
    const { data, provenance } = await streamBatch(3, (event) => seen.push(event.current), undefined, 5);
    expect(data).toEqual([{ id: 0 }, { id: 1 }, { id: 2 }]);
    expect(provenance?.seed).toBe(5);
    expect(fetch.mock.calls[0][0]).toMatch(/num_samples=3&seed=5$/);
    expect(seen).toEqual([1, 2, 3]);
    expect((fetch.mock.calls[1][1].headers as Record<string, string>)["Last-Event-ID"]).toBe("5:0");
  });

  it("stops on the server's error event", async () => {
    mockFetch(stream(['event: error\ndata: {"error":"failed (reference abc)"}\n\n']));
    await expect(streamBatch(3, () => undefined)).rejects.toMatchObject({ detail: "failed (reference abc)" });
  });

  it("gives up after repeated drops without progress", async () => {
    mockFetch(...Array.from({ length: 4 }, () => stream(["retry: 1\n\n"], true)));
    await expect(streamBatch(3, () => undefined)).rejects.toMatchObject({ detail: expect.stringMatching(/interrupted after 0 of 3/) });
  });
});
