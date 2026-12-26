import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Providers } from "@/app/providers";
import { triggerDownload } from "@/lib/exportUtils";
import { PLACEHOLDER_DOMAIN, type Domain } from "@/types/domain";
import { ExportMenu } from "./ExportMenu";

vi.mock("@/lib/exportUtils", () => ({ triggerDownload: vi.fn() }));
beforeEach(() => vi.mocked(triggerDownload).mockClear());
afterEach(() => vi.unstubAllGlobals());

const domains = [
  { ...PLACEHOLDER_DOMAIN, id: "graph", manifest: { exports: ["sage", "tikz"] } },
  { ...PLACEHOLDER_DOMAIN, id: "knot", manifest: { exports: [] } },
] as unknown as Domain[];
const current = { domainId: "graph", request: { raw_data: "0 1" }, label: "" };
const show = (saved: typeof current | null) => render(<Providers><ExportMenu current={saved} domains={domains} /></Providers>);

it("offers the formats of the domain on screen and downloads the file", async () => {
  const fetch = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(
    async () => new Response(JSON.stringify({ filename: "graph.sage", content: "G = Graph()" }))
  );
  vi.stubGlobal("fetch", fetch);
  show(current);
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["SageMath", "TikZ (LaTeX)"]);
  await userEvent.click(screen.getByRole("button", { name: "SageMath" }));
  await vi.waitFor(() => expect(triggerDownload).toHaveBeenCalledWith("graph.sage", "G = Graph()", "text/plain"));
  expect(JSON.parse(fetch.mock.calls[0][1].body as string)).toEqual({ domain: "graph", format: "sage", input: { raw_data: "0 1" } });
});

it("says why an export was refused", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "limited to 100 vertices" }), { status: 400 })));
  show(current);
  await userEvent.click(screen.getByRole("button", { name: "TikZ (LaTeX)" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("limited to 100 vertices");
  expect(triggerDownload).not.toHaveBeenCalled();
});

it("is absent without a result or a format", () => {
  expect(show(null).container).toBeEmptyDOMElement();
  expect(show({ ...current, domainId: "knot" }).container).toBeEmptyDOMElement();
});
