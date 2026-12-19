import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { CurriculumModal } from "./CurriculumModal";

function Harness({ onLaunch }: { onLaunch: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>Open labs</button>
      <CurriculumModal isOpen={open} onClose={() => setOpen(false)} onLaunchScenario={onLaunch} />
    </>
  );
}

describe("CurriculumModal", () => {
  it("is a labelled modal dialog that traps focus, closes on Escape and returns focus", async () => {
    const user = userEvent.setup();
    render(<Harness onLaunch={vi.fn()} />);
    const opener = screen.getByRole("button", { name: "Open labs" });
    await user.click(opener);
    const dialog = screen.getByRole("dialog", { name: /curriculum mode/i });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    // Shift+Tab from the first control wraps to the last one, still inside.
    await user.tab({ shift: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("launches a scenario and closes", async () => {
    const user = userEvent.setup();
    const onLaunch = vi.fn();
    render(<Harness onLaunch={onLaunch} />);
    await user.click(screen.getByRole("button", { name: "Open labs" }));
    const launch = screen.getAllByRole("button").find((b) => /launch|load|run/i.test(b.textContent ?? ""));
    expect(launch).toBeDefined();
    await user.click(launch!);
    expect(onLaunch).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
