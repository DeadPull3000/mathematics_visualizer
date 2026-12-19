import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import type { DomainManifest } from "@/lib/api";
import { GenericDomainForm } from "./GenericDomainForm";

const manifest = {
  id: "polynomials",
  summary: "Exact polynomials.",
  input_schema: {
    type: "object",
    required: ["raw_data"],
    properties: {
      input_type: { title: "Input Type", enum: ["edge_list", "formula", "json"], default: "formula" },
      raw_data: { title: "Raw Data", type: "string", description: "The graph" },
    },
  },
  examples: [{ input_type: "formula", raw_data: "C_7" }],
} as unknown as DomainManifest;

function Harness() {
  const [value, setValue] = useState<Record<string, unknown>>({ input_type: "formula", raw_data: "" });
  return (
    <>
      <GenericDomainForm manifest={manifest} color="#B08FDB" value={value} onChange={setValue} />
      <output data-testid="value">{JSON.stringify(value)}</output>
    </>
  );
}

describe("GenericDomainForm", () => {
  it("builds labelled fields from the schema and applies examples", async () => {
    render(<Harness />);
    expect(screen.getByRole("combobox", { name: /input type/i })).toHaveValue("formula");
    const text = screen.getByRole("textbox", { name: /raw data/i });
    await userEvent.type(text, "K_4");
    expect(screen.getByTestId("value")).toHaveTextContent('"raw_data":"K_4"');
    await userEvent.click(screen.getByRole("button", { name: "C_7" }));
    expect(screen.getByTestId("value")).toHaveTextContent('"raw_data":"C_7"');
  });
});
