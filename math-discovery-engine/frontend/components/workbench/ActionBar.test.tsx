import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { initialState } from "@/state/workbench";
import { PLACEHOLDER_DOMAIN } from "@/types/domain";
import { ActionBar, type ActionBarProps } from "./ActionBar";
import { featureFor } from "./registry";

function setup(overrides: Partial<ActionBarProps> = {}) {
  const props: ActionBarProps = {
    domain: PLACEHOLDER_DOMAIN,
    feature: featureFor("graph-3d"),
    inputs: initialState.inputs,
    isComputing: false,
    job: null,
    error: null,
    onCompute: vi.fn(),
    onCancel: vi.fn(),
    onRetryAsJob: vi.fn(),
    ...overrides,
  };
  render(<ActionBar {...props} />);
  return props;
}

describe("ActionBar", () => {
  it("computes on click", async () => {
    const props = setup();
    await userEvent.click(screen.getByRole("button", { name: /discover structure/i }));
    expect(props.onCompute).toHaveBeenCalledOnce();
  });

  it("while computing: says so, disables the button and offers to cancel", async () => {
    const props = setup({ isComputing: true });
    expect(screen.getByRole("button", { name: /computing invariants/i })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(props.onCancel).toHaveBeenCalledOnce();
  });

  it("offers a background job after a 504, and only then", async () => {
    const props = setup({ error: { message: "too slow", status: 504 } });
    await userEvent.click(screen.getByRole("button", { name: /run as a background job/i }));
    expect(props.onRetryAsJob).toHaveBeenCalledOnce();
  });

  it("does not offer a job for other errors", () => {
    setup({ error: { message: "bad input", status: 400 } });
    expect(screen.queryByRole("button", { name: /background job/i })).toBeNull();
  });

  it("reports a running job", () => {
    setup({ isComputing: true, job: { id: "j", domain: "variety", state: "running", elapsed_ms: 3200 } as never });
    expect(screen.getByRole("status")).toHaveTextContent("Background job running · 3 s");
  });

  it("has no compute button for views with their own", () => {
    setup({ feature: featureFor("point-cloud") });
    expect(screen.queryByRole("button", { name: /compute homology/i })).toBeNull();
  });

  it("batch tools: stream, stop and divine", async () => {
    const batch = { streaming: null, onStream: vi.fn(), onStopStream: vi.fn(), canDivine: false, divining: false, divineError: "ran too long", onDivine: vi.fn() };
    setup({ feature: featureFor("dataset"), batch });
    expect(screen.getByRole("button", { name: /generate conjecture/i })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /stream/i }));
    expect(batch.onStream).toHaveBeenCalledOnce();
    expect(screen.getByRole("alert")).toHaveTextContent("No conjectures: ran too long");
  });
});
