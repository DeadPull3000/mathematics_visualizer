import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { isWorkspaceKey, setWorkspaceKey, workspaceKey } from "./workspace";

beforeEach(() => localStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe("workspace key", () => {
  it("is made once and kept", () => {
    const key = workspaceKey();
    expect(isWorkspaceKey(key)).toBe(true);
    expect(key).toHaveLength(43); // 32 random bytes
    expect(workspaceKey()).toBe(key);
    expect(localStorage.getItem("mde-workspace-key")).toBe(key);
  });

  it("can be replaced by another browser's, if valid", () => {
    setWorkspaceKey("k".repeat(40));
    expect(workspaceKey()).toBe("k".repeat(40));
    expect(() => setWorkspaceKey("short")).toThrow(/32 to 128/);
    expect(workspaceKey()).toBe("k".repeat(40));
  });

  it("survives blocked storage for as long as the page is open", () => {
    const blocked = () => {
      throw new DOMException("denied", "SecurityError");
    };
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(blocked);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(blocked);
    expect(workspaceKey()).toBe(workspaceKey());
  });
});
