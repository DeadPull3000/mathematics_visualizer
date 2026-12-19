import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import { retryDelay, shouldRetry } from "./providers";

describe("query retry policy", () => {
  it("retries network errors and a busy server, at most twice", () => {
    expect(shouldRetry(0, new ApiError(0, "offline"))).toBe(true);
    expect(shouldRetry(1, new ApiError(503, "busy"))).toBe(true);
    expect(shouldRetry(0, new ApiError(429, "slow down"))).toBe(true);
    expect(shouldRetry(2, new ApiError(503, "busy"))).toBe(false);
  });

  it("never retries input errors or time limits", () => {
    expect(shouldRetry(0, new ApiError(400, "bad"))).toBe(false);
    expect(shouldRetry(0, new ApiError(504, "too slow"))).toBe(false);
    expect(shouldRetry(0, new Error("other"))).toBe(false);
  });

  it("waits as long as Retry-After says, else backs off", () => {
    expect(retryDelay(0, new ApiError(503, "busy", undefined, 2))).toBe(2000);
    expect(retryDelay(0, new Error("x"))).toBe(1000);
    expect(retryDelay(5, new Error("x"))).toBe(8000);
  });
});
