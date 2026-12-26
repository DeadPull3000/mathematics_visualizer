import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Pin } from "@/state/workbench";
import { PLACEHOLDER_DOMAIN, type Domain } from "@/types/domain";
import { ComparePanel } from "./ComparePanel";
import { LineChart } from "./LineChart";
import { SweepPanel } from "./SweepPanel";

afterEach(() => vi.unstubAllGlobals());

const POLYNOMIALS = { ...PLACEHOLDER_DOMAIN, id: "polynomials", renderer: "invariants-table" } as Domain;

describe("SweepPanel", () => {
  const setRange = async (from: string, to: string) => {
    for (const [name, value] of [["From", from], ["To", to]]) {
      const input = screen.getByLabelText(name);
      await userEvent.clear(input);
      await userEvent.type(input, value);
    }
  };

  it("computes each step in turn, waits when told to, keeps failures, and shows the chosen step", async () => {
    let busy = true;
    const sent: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      const { raw_data } = JSON.parse(init.body as string) as { raw_data: string };
      if (raw_data === "K_3" && busy) {
        busy = false;
        return new Response(JSON.stringify({ detail: "slow down" }), { status: 429, headers: { "Retry-After": "0" } });
      }
      sent.push(raw_data);
      if (raw_data === "K_4") return new Response(JSON.stringify({ detail: "too hard" }), { status: 400 });
      return new Response(JSON.stringify({ spanning_trees: String(Number(raw_data.slice(2)) ** 2), chromatic_number: 3 }));
    }));
    const onShow = vi.fn();
    render(<SweepPanel domain={POLYNOMIALS} onShow={onShow} />);
    await setRange("2", "5");
    await userEvent.click(screen.getByText("Run the sweep"));
    await waitFor(() => expect(screen.getByRole("status", { hidden: true })).toHaveTextContent("4 steps, 1 of them could not be computed."));
    expect(sent).toEqual(["K_2", "K_3", "K_4", "K_5"]);

    fireEvent.change(screen.getByRole("slider", { hidden: true }), { target: { value: "3" } });
    expect(onShow).toHaveBeenLastCalledWith(expect.objectContaining({ text: "K_5", body: { input_type: "formula", raw_data: "K_5" } }));
    expect(screen.getByTestId("chart-readout")).toHaveTextContent("25at t = 5");
    fireEvent.change(screen.getByRole("slider", { hidden: true }), { target: { value: "2" } });
    expect(onShow).toHaveBeenCalledTimes(1); // nothing to show for a failed step
    expect(screen.getByText("K_4: too hard")).toBeInTheDocument();
  });

  it("explains a bad range without computing", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(<SweepPanel domain={POLYNOMIALS} onShow={vi.fn()} />);
    await setRange("5", "2");
    await userEvent.click(screen.getByText("Run the sweep"));
    expect(screen.getByRole("alert", { hidden: true })).toHaveTextContent("must not be smaller");
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("LineChart", () => {
  it("breaks the line where a value is missing and never draws NaN", () => {
    const points = [{ x: 1, y: 5 }, { x: 2, y: 5 }, { x: 3, y: null }, { x: 4, y: 5 }];
    const { container } = render(<LineChart points={points} xLabel="t" yLabel="Genus" selected={0} onSelect={vi.fn()} />);
    const path = container.querySelector("path")!.getAttribute("d")!;
    expect(path.match(/M/g)).toHaveLength(2);
    expect(container.querySelectorAll("circle")).toHaveLength(3);
    expect(container.innerHTML).not.toContain("NaN");
  });
});

describe("ComparePanel", () => {
  const facts = (edges: number, girth: number | undefined) => [{ label: "Edges", value: edges }, { label: "Girth", value: girth }, { label: "Planar", value: true }];
  const pin: Pin = { id: "p", domainId: "graph", request: {}, label: "C_6", facts: facts(6, 6) };
  const props = { isGraph: true, onPin: vi.fn(), onUnpin: vi.fn(), onOpen: vi.fn() };

  it("lists only what differs until asked for everything", async () => {
    render(<ComparePanel {...props} pins={[pin]} current={{ label: "K_4", facts: facts(6, 3) }} />);
    expect(screen.getByRole("status")).toHaveTextContent("1 of 3 invariants differ.");
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("rowheader").map((r) => r.textContent)).toEqual(["Girth"]);
    await userEvent.click(screen.getByRole("checkbox"));
    expect(within(table).getAllByRole("rowheader")).toHaveLength(3);
    await userEvent.click(screen.getByRole("button", { name: "Unpin C_6" }));
    expect(props.onUnpin).toHaveBeenCalledWith("p");
  });

  it("does not claim that equal invariants mean equal graphs", () => {
    render(<ComparePanel {...props} pins={[pin]} current={{ label: "other", facts: facts(6, undefined) }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Every known invariant agrees. That does not make the graphs the same");
  });
});
