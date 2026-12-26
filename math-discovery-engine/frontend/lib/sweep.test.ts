import { expect, it } from "vitest";

import { fill, SWEEPS, sweepValues, ticks } from "./sweep";

it("lists the values without rounding noise, end included", () => {
  expect(sweepValues({ from: 0, to: 0.3, step: 0.1 })).toEqual([0, 0.1, 0.2, 0.3]);
  expect(sweepValues({ from: 3, to: 8, step: 2 })).toEqual([3, 5, 7]);
  expect(sweepValues({ from: 2, to: 2, step: 1 })).toEqual([2]);
});

it("explains ranges it cannot run", () => {
  expect(() => sweepValues({ from: 0, to: 1, step: 0 })).toThrow(/greater than 0/);
  expect(() => sweepValues({ from: 1, to: 0, step: 1 })).toThrow(/smaller/);
  expect(() => sweepValues({ from: 0, to: NaN, step: 1 })).toThrow(/numbers/);
  expect(() => sweepValues({ from: 0, to: 1000, step: 1 })).toThrow(/1,001 steps/);
});

it("fills the template", () => {
  expect(fill("G_{t}_{t}", 4, "graph")).toBe("G_4_4");
  expect(fill("x - {t}", -0.5, "variety")).toBe("x - (-0.5)");
  expect(() => fill("C_5", 1, "graph")).toThrow(/\{t\}/);
});

it("has presets that run", () => {
  for (const [id, preset] of Object.entries(SWEEPS)) {
    expect(sweepValues(preset).length).toBeGreaterThan(3);
    expect(fill(preset.template, 3, id)).not.toContain("{");
  }
});

it("chooses round ticks", () => {
  expect(ticks(0, 3)).toEqual([0, 1, 2, 3]);
  expect(ticks(-1, 1)).toEqual([-1, -0.5, 0, 0.5, 1]);
  expect(ticks(5, 5)).toEqual([5]);
  expect(ticks(0, 100_000_000)).toEqual([0, 50_000_000, 100_000_000]);
});
