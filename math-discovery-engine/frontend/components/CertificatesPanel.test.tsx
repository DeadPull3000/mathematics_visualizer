import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Providers } from "@/app/providers";
import { CertificatesPanel } from "./CertificatesPanel";

afterEach(() => vi.unstubAllGlobals());

const ODD = { claim: "bipartite", holds: false, kind: "odd_cycle", witness: { cycle: [0, 1, 2] }, explanation: "A cycle of odd length." };

it("asks for proofs of the whole graph, isolated vertices included, and shows the evidence", async () => {
  const fetch = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(
    async () => new Response(JSON.stringify({ nodes: [], edges: [], certificates: [ODD], note: "No certificate for planar." }))
  );
  vi.stubGlobal("fetch", fetch);
  render(<Providers><CertificatesPanel nodes={[0, 1, 2, 3]} edges={[[0, 1], [1, 2], [2, 0]]} /></Providers>);
  expect(fetch).not.toHaveBeenCalled(); // only on request: large graphs take a second or two
  await userEvent.click(screen.getByRole("button", { name: "Prove the answers" }));

  const item = await screen.findByText("Not bipartite");
  expect(screen.getByText("A cycle of odd length.")).toBeInTheDocument();
  await userEvent.click(screen.getByText("Show the odd cycle"));
  expect(within(item.closest("li")!).getByText("0 → 1 → 2 → 0")).toBeInTheDocument();
  expect(screen.getByText("No certificate for planar.")).toBeInTheDocument();

  const body = JSON.parse(fetch.mock.calls[0][1].body as string);
  expect(JSON.parse(body.raw_data).nodes).toHaveLength(4);
});

it("reports a failure", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Too large." }), { status: 400 })));
  render(<Providers><CertificatesPanel nodes={[0, 1]} edges={[[0, 1]]} /></Providers>);
  await userEvent.click(screen.getByRole("button", { name: "Prove the answers" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Too large.");
});
