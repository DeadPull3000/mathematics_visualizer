import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./axe";

/** The states the per-domain smoke tests do not reach: other input modes, view modes, tabs, side panel, errors. */
async function open(page: Page, domain: string) {
  await page.goto("/");
  await page.locator(`#domain-btn-${domain}`).click();
}

async function compute(page: Page) {
  await page.locator("#discover-btn").click();
  await expect(page.getByTestId("workbench-status")).toHaveText(/Result ready/);
}

for (const mode of ["upload", "paste", "formula"]) {
  test(`graph input, ${mode} mode`, async ({ page }) => {
    await open(page, "graph");
    await page.locator(`#tab-${mode}`).click();
    await expectNoAxeViolations(page, `graph input: ${mode}`);
  });
}

test("surface input, custom parametric form", async ({ page }) => {
  await open(page, "surface");
  await page.getByRole("button", { name: /custom/i }).first().click();
  await expectNoAxeViolations(page, "surface input: custom");
});

test("side panel, open", async ({ page }) => {
  await open(page, "graph");
  await page.locator("#params-toggle-btn").click();
  await expect(page.getByText("Session Vault")).toBeVisible();
  await expectNoAxeViolations(page, "side panel");
});

test("lecture mode", async ({ page }) => {
  await open(page, "graph");
  await page.locator("#presentation-btn").click();
  await expect(page.getByRole("navigation", { name: "Switch domain" })).toBeVisible();
  await expectNoAxeViolations(page, "lecture mode");
});

for (const domain of ["surface", "graph", "knot", "circuit", "variety"]) {
  test(`${domain}: every view mode`, async ({ page }) => {
    await open(page, domain);
    if (domain === "graph") await page.locator("#tab-formula").click();
    await compute(page);
    const modes = page.getByRole("group", { name: "View mode" }).getByRole("button");
    expect(await modes.count()).toBeGreaterThan(1);
    for (let i = 0; i < (await modes.count()); i++) {
      await modes.nth(i).click();
      await expect(modes.nth(i)).toHaveAttribute("aria-pressed", "true");
      await expectNoAxeViolations(page, `${domain}: view mode ${i + 1}`);
    }
  });
}

test("graph: curvature tab", async ({ page }) => {
  await open(page, "graph");
  await page.locator("#tab-formula").click();
  await compute(page);
  await page.getByRole("button", { name: /ricci/i }).first().click();
  await expectNoAxeViolations(page, "graph: curvature tab");
});

test("an error message", async ({ page }) => {
  await open(page, "knot");
  await page.getByRole("textbox").first().fill("not a knot");
  await page.locator("#discover-btn").click();
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(1);
  await expectNoAxeViolations(page, "an error message");
});
