import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./axe";

/** The Phase 7 tools against the real engine: drawing, comparing, sweeping, proving, conjecturing, exporting, labs. */
async function open(page: Page, domain: string) {
  await page.goto("/");
  await page.locator(`#domain-btn-${domain}`).click();
}

const ready = (page: Page) => expect(page.getByTestId("workbench-status")).toHaveText(/Result ready/);
const row = (page: Page, name: string) => page.getByRole("row").filter({ hasText: name }).first();

async function graph(page: Page, formula: string) {
  await page.locator("#tab-formula").click();
  await page.locator("#formula-input").fill(formula);
  await page.locator("#discover-btn").click();
  await ready(page);
}

test("draw a graph and watch its invariants follow", async ({ page }) => {
  await open(page, "graph");
  await page.locator("#tab-draw").click();
  const canvas = page.getByRole("group", { name: "Drawing canvas" });
  for (const [x, y] of [[200, 80], [400, 80], [300, 200]]) await canvas.click({ position: { x, y } });
  const vertex = (id: number) => page.getByRole("button", { name: new RegExp(`^Vertex ${id},`) });
  await expect(vertex(2)).toBeVisible();
  await vertex(0).click();
  await vertex(1).click();
  await expect(vertex(0)).toHaveAccessibleName("Vertex 0, joined to 1");
  await ready(page); // nothing was submitted: it computes as you draw
  await expect(row(page, "β₀ Components")).toContainText("2"); // vertex 2 is alone, and is not lost

  await vertex(1).click();
  await vertex(2).click();
  await expect(row(page, "β₀ Components")).toContainText("1");

  // A drag moves a vertex and adds none, although the browser sends a click after it.
  const box = (await vertex(2).boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + 120, box.y + 40, { steps: 5 });
  await page.mouse.up();
  expect((await vertex(2).boundingBox())!.x).toBeGreaterThan(box.x + 60);
  await expect(page.getByRole("button", { name: /^Vertex / })).toHaveCount(3);
  await expectNoAxeViolations(page, "graph input: draw");
});

test("compare two graphs that share most invariants", async ({ page }) => {
  await open(page, "graph");
  await graph(page, "C_6");
  await page.getByText("Compare", { exact: true }).or(page.locator("summary", { hasText: "Compare" })).first().click();
  await page.getByRole("button", { name: "Pin the result on screen" }).click();
  await graph(page, "P_6");
  const table = page.getByRole("region", { name: "Comparison" });
  await expect(table.getByRole("row").filter({ hasText: "Girth" })).toContainText("none");
  await expect(table.getByRole("row").filter({ hasText: "Vertices" })).toHaveCount(0); // both have 6
  await expectNoAxeViolations(page, "comparison");
});

test("sweep a family, plot it and put one member on screen", async ({ page }) => {
  await open(page, "graph");
  await page.locator("summary", { hasText: "Sweep a parameter" }).click();
  await page.getByLabel("To", { exact: true }).fill("8");
  await page.getByRole("button", { name: "Run the sweep" }).click();
  await expect(page.getByText("6 steps.")).toBeVisible();
  await page.getByLabel("Plot").selectOption("Edges");
  await page.getByRole("slider", { name: /step/i }).press("End");
  await expect(page.getByTestId("chart-readout")).toContainText("8");
  await expect(row(page, "Edges |E|")).toContainText("8");
  await expect(page.locator("#formula-input")).toHaveValue("C_8");
  await page.getByText("Show the values").click();
  await expectNoAxeViolations(page, "sweep");
});

test("prove why the graph is not planar, and export it", async ({ page }) => {
  await open(page, "graph");
  await graph(page, "K_5");
  await page.locator("#prove-btn").click();
  const proofs = page.getByRole("list", { name: "Proved answers" });
  await expect(proofs.getByRole("listitem").filter({ hasText: "Not planar" })).toContainText("Kuratowski");
  await proofs.getByText("Show the Kuratowski subdivision").click();
  await expectNoAxeViolations(page, "proofs");

  await page.locator("#params-toggle-btn").click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "SageMath" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("graph.sage");
  expect(readFileSync(await file.path(), "utf8")).toContain("(0, 1)");
});

test("conjectures come with their evidence", async ({ page }) => {
  await open(page, "batch");
  await page.locator("#discover-btn").click();
  await ready(page);
  await page.getByRole("button", { name: /divine|conjecture/i }).click();
  const laws = page.getByRole("list", { name: "Laws" });
  await expect(laws.getByRole("listitem").first()).toContainText("Found on");
  await expectNoAxeViolations(page, "conjectures");
});

test("work through a lab", async ({ page }) => {
  await page.goto("/");
  await page.locator("#labs-btn").click();
  await page.getByRole("button", { name: /Counting holes/ }).click();
  await page.getByRole("button", { name: /^Start step 3/ }).click();
  await ready(page);
  await expect(page.getByTestId("h1-group")).toHaveText("ℤ/2");
  const step = page.getByRole("region", { name: "Lab step" });
  await step.getByRole("textbox").fill("3");
  await step.getByRole("button", { name: "Check" }).click();
  await expect(step.getByRole("status")).toContainText("Not yet.");
  await step.getByRole("textbox").fill("2");
  await step.getByRole("button", { name: "Check" }).click();
  await expect(step.getByRole("status")).toContainText("Correct.");
  await expectNoAxeViolations(page, "a lab step");
  await step.getByRole("button", { name: "Finish the lab" }).click();
  await expect(step).toHaveCount(0);
});
