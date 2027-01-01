import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Providers } from "@/app/providers";
import type { LabInfo, LabStep } from "@/lib/api";
import { LabsDialog } from "./LabsDialog";
import { LabStepCard } from "./LabStepCard";
import { doneSteps, markDone } from "./progress";

const step = (id: string, patch: Partial<LabStep> = {}): LabStep => ({
  id, title: `Step ${id}`, theory: "Theory.", task: "Task.", domain: "graph", request: { raw_data: "0 1" },
  question: `Question ${id}?`, answer_kind: "number", ...patch,
});
const LABS: LabInfo[] = [
  { id: "one", title: "First lab", category: "Topology", description: "About one.", steps: [step("a"), step("b", { answer_kind: "boolean" })] },
  { id: "two", title: "Second lab", category: "Algebra", description: "About two.", steps: [step("c")] },
];

/** Answers 3 and false are right. */
const fetch = vi.fn(async (_url: string, init?: RequestInit) => {
  if (!init?.body) return new Response(JSON.stringify(LABS));
  const { answer } = JSON.parse(init.body as string);
  const correct = answer === 3 || answer === false;
  return new Response(JSON.stringify({ correct, feedback: correct ? "Because." : "Look again." }));
});

beforeEach(() => {
  localStorage.clear();
  fetch.mockClear();
  vi.stubGlobal("fetch", fetch);
});
afterEach(() => vi.unstubAllGlobals());

function Harness({ onStart = vi.fn() }: { onStart?: (lab: LabInfo, step: LabStep) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Providers>
      <button type="button" onClick={() => setOpen(true)}>Open labs</button>
      {open && <LabsDialog onClose={() => setOpen(false)} onStart={onStart} />}
    </Providers>
  );
}

describe("LabsDialog", () => {
  it("is a labelled modal dialog that traps focus, closes on Escape and returns focus", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const opener = screen.getByRole("button", { name: "Open labs" });
    await user.click(opener);
    const dialog = screen.getByRole("dialog", { name: "Guided labs" });
    await within(dialog).findByText("About one.");
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.tab({ shift: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("shows progress and starts the chosen step", async () => {
    const user = userEvent.setup();
    markDone("one", "a");
    const onStart = vi.fn();
    render(<Harness onStart={onStart} />);
    await user.click(screen.getByRole("button", { name: "Open labs" }));
    expect(await screen.findByText(/1 of 2 answered/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Second lab/ }));
    await user.click(screen.getByRole("button", { name: "Start step 1: Step c" }));
    expect(onStart).toHaveBeenCalledWith(LABS[1], LABS[1].steps[0]);
  });
});

describe("LabStepCard", () => {
  const show = (id: string) => {
    const lab = LABS.find((l) => l.steps.some((s) => s.id === id))!;
    const onStart = vi.fn();
    const onLeave = vi.fn();
    render(<Providers><LabStepCard lab={lab} step={lab.steps.find((s) => s.id === id)!} onStart={onStart} onLeave={onLeave} /></Providers>);
    return { lab, onStart, onLeave };
  };

  it("gives a hint, then confirms and offers the next step", async () => {
    const user = userEvent.setup();
    const { lab, onStart } = show("a");
    const input = screen.getByRole("textbox", { name: "Question a?" });
    await user.type(input, "4{Enter}");
    expect(await screen.findByText("Look again.", { exact: false })).toHaveTextContent("Not yet.");
    expect(doneSteps().size).toBe(0);
    await user.clear(input);
    await user.type(input, "3,0{Enter}"); // a decimal comma
    expect(await screen.findByText("Because.", { exact: false })).toHaveTextContent("Correct.");
    expect([...doneSteps()]).toEqual(["one/a"]);
    await user.click(screen.getByRole("button", { name: "Next: Step b" }));
    expect(onStart).toHaveBeenCalledWith(lab, lab.steps[1]);
  });

  it("does not send text that is not a number", async () => {
    show("a");
    await userEvent.type(screen.getByRole("textbox"), "three{Enter}");
    expect(screen.getByRole("status")).toHaveTextContent("Enter a number.");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("asks yes/no questions with buttons and finishes after the last step", async () => {
    const { onLeave } = show("b");
    await userEvent.click(within(screen.getByRole("group", { name: "Question b?" })).getByRole("button", { name: "No" }));
    await userEvent.click(await screen.findByRole("button", { name: "Finish the lab" }));
    expect(onLeave).toHaveBeenCalledOnce();
  });
});
