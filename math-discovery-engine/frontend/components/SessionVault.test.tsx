import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Providers } from "@/app/providers";
import { PLACEHOLDER_DOMAIN } from "@/types/domain";
import { SessionVault, type Saveable } from "./SessionVault";

/** A server with one workspace, in memory. */
function fakeServer() {
  const sessions: { id: string; title: string; shared: boolean; explorations: Record<string, unknown>[] }[] = [];
  const calls: { method: string; path: string; key: string | undefined; body: unknown }[] = [];
  let failWith: { status: number; detail: string } | null = null;
  const reply = (status: number, body?: unknown) => new Response(body === undefined ? null : JSON.stringify(body), { status });
  const info = (s: (typeof sessions)[number]) => ({ id: s.id, title: s.title, shared: s.shared, created_at: 1, updated_at: 1, exploration_count: s.explorations.length });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    const method = init.method ?? "GET";
    const [, sessionId, , explorationId] = new URL(url).pathname.replace("/api/v1/sessions", "").split("/");
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ method, path: new URL(url).pathname, key: (init.headers as Record<string, string>)["X-Workspace-Key"], body });
    if (failWith && method !== "GET") return reply(failWith.status, { detail: failWith.detail });
    const session = sessions.find((s) => s.id === sessionId);
    if (!sessionId) {
      if (method === "GET") return reply(200, sessions.map(info));
      sessions.unshift({ id: `s${sessions.length}`, title: body.title, shared: false, explorations: [] });
      return reply(201, info(sessions[0]));
    }
    if (!session) return reply(404, { detail: "not found" });
    if (method === "GET") return reply(200, { ...info(session), explorations: session.explorations });
    if (method === "POST") {
      const saved = { id: `e${session.explorations.length}`, session_id: session.id, created_at: 1, domain_version: "1", mathcore_version: "1", ...body };
      session.explorations.push(saved);
      return reply(201, saved);
    }
    if (explorationId) session.explorations = session.explorations.filter((e) => e.id !== explorationId);
    else sessions.splice(sessions.indexOf(session), 1);
    return reply(204);
  }));
  return { sessions, calls, fail: (status: number, detail: string) => (failWith = { status, detail }) };
}

const current: Saveable = { domainId: "graph", request: { input_type: "formula", raw_data: "K_4" }, label: "Origin: K_4" };
let server: ReturnType<typeof fakeServer>;

const show = (props: Partial<Parameters<typeof SessionVault>[0]> = {}) =>
  render(
    <Providers>
      <SessionVault current={current} domains={[PLACEHOLDER_DOMAIN]} onOpen={vi.fn()} {...props} />
    </Providers>
  );

beforeEach(() => (server = fakeServer()));
afterEach(() => vi.unstubAllGlobals());

describe("SessionVault", () => {
  it("saves the request of the result on screen, making a session if there is none, and opens it again", async () => {
    const onOpen = vi.fn();
    show({ onOpen });
    await userEvent.click(screen.getByRole("button", { name: "Save this result" }));
    await userEvent.click(await screen.findByRole("button", { name: "Open Origin: K_4" }));
    expect(onOpen).toHaveBeenCalledWith(current);
    expect(screen.getByText("Saved.")).toBeInTheDocument();
    const saved = server.calls.find((c) => c.path.endsWith("/explorations"))!;
    expect(saved.body).toEqual({ domain: "graph", request: current.request, label: current.label });
    expect(new Set(server.calls.map((c) => c.key)).size).toBe(1);
    expect(server.calls[0].key).toMatch(/^[\w-]{43}$/);
  });

  it("has nothing to save before a result", async () => {
    show({ current: null });
    expect(screen.getByRole("button", { name: "Save this result" })).toBeDisabled();
    expect(screen.getByText(/Compute something first/)).toBeVisible();
  });

  it("shows why saving failed", async () => {
    server.fail(409, "A session holds at most 500 explorations. Start a new session.");
    show();
    await userEvent.click(screen.getByRole("button", { name: "Save this result" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at most 500");
  });

  it("keeps results saved before requests were, without offering to open them", async () => {
    server.sessions.push({
      id: "old", title: "Old work", shared: true,
      explorations: [{ id: "e", session_id: "old", domain: "combinatorics", label: "", request: null, domain_version: null, mathcore_version: null, created_at: 1 }],
    });
    show();
    expect(await screen.findByText(/saved by an older version/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Open/ })).toBeNull();
    expect(screen.getByRole("option", { name: /Old work \(1\) · shared/ })).toBeInTheDocument();
  });

  it("deletes one result at once, and a session only after asking", async () => {
    server.sessions.push({ id: "a", title: "Mine", shared: false, explorations: [] });
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Save this result" }));
    await userEvent.click(await screen.findByRole("button", { name: "Delete Origin: K_4" }));
    await waitFor(() => expect(server.sessions[0].explorations).toEqual([]));
    await userEvent.click(await screen.findByRole("button", { name: "Delete session" }));
    expect(server.sessions).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: /Delete “Mine”/ }));
    await waitFor(() => expect(server.sessions).toEqual([]));
  });

  it("switches to another browser's workspace", async () => {
    show();
    await userEvent.click(screen.getByText("Use this workspace in another browser"));
    const use = screen.getByRole("button", { name: "Use" });
    expect(use).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Workspace key from another browser"), "z".repeat(40));
    await userEvent.click(use);
    await waitFor(() => expect(server.calls.at(-1)!.key).toBe("z".repeat(40)));
  });
});
