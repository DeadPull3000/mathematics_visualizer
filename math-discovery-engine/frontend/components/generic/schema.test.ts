import { describe, expect, it } from "vitest";

import { choices, describeProperty, initialValues, latexToText, primaryType, resolve, type JsonSchema } from "./schema";

describe("schema helpers", () => {
  it("resolves local references", () => {
    const root: JsonSchema = { $defs: { Poly: { title: "Poly" } } };
    expect(resolve({ $ref: "#/$defs/Poly" }, root)).toEqual({ title: "Poly" });
    expect(resolve({ $ref: "#/$defs/Missing" }, root)).toEqual({ $ref: "#/$defs/Missing" });
  });

  it("reads choices from enums, literals and optionals", () => {
    expect(choices({ enum: ["a", "b"] })).toEqual(["a", "b"]);
    expect(choices({ anyOf: [{ const: "x" }, { type: "null" }] })).toEqual(["x"]);
    expect(choices({ type: "string" })).toBeNull();
  });

  it("finds the non-null type", () => {
    expect(primaryType({ type: ["null", "integer"] })).toBe("integer");
    expect(primaryType({ anyOf: [{ type: "null" }, { type: "string" }] })).toBe("string");
  });

  it("puts the example over the defaults", () => {
    const schema: JsonSchema = { properties: { a: { default: 1 }, b: { default: 2 }, c: {} } };
    expect(initialValues(schema, { b: 5 })).toEqual({ a: 1, b: 5 });
  });

  it("renders polynomial LaTeX as text", () => {
    expect(latexToText("x^{10} - 3 x^{2} \\cdot \\left(x - 1\\right)^{5}")).toBe("x¹⁰ - 3 x² · (x - 1)⁵");
  });

  it("labels fields by their title, or their humanised name for references", () => {
    expect(describeProperty("spanning_trees", { title: "Spanning Trees", description: "d" })).toEqual({ label: "Spanning Trees", description: "d" });
    expect(describeProperty("chromatic_polynomial", { $ref: "#/$defs/Polynomial", title: "Polynomial" }).label).toBe("Chromatic polynomial");
  });
});
