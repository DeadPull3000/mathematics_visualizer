import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./axe";

/**
 * One smoke test per sidebar domain: select it, run its default (or first example) input against the real
 * backend, wait until the workbench announces the result, and check the page with axe.
 */
interface DomainCase {
  id: string;
  label: string;
  /** Prepares the input when the defaults alone do not make a valid request. */
  prepare?: (page: Page) => Promise<void>;
  /** The button that runs the computation (most domains use the shared one). */
  computeButton?: (page: Page) => ReturnType<Page["locator"]>;
}

const DOMAINS: DomainCase[] = [
  { id: "surface", label: "Topology" },
  { id: "graph", label: "Combinatorics", prepare: (page) => page.locator("#tab-formula").click() },
  { id: "knot", label: "Knot Theory" },
  { id: "circuit", label: "Complexity Theory" },
  { id: "variety", label: "Algebraic Geometry" },
  { id: "batch", label: "Batch Explorer" },
  {
    id: "tda",
    label: "Topological Data Analysis",
    computeButton: (page) => page.getByRole("button", { name: /compute homology/i }),
  },
  { id: "isomorphism", label: "Graph Isomorphism (WL Test)" },
  { id: "polynomials", label: "Graph Polynomials" },
];

const sidebar = (page: Page) => page.getByRole("navigation", { name: "Mathematical domains" });

/** Alerts with something to say (Next.js keeps an empty role=alert route announcer on every page). */
const alerts = (page: Page) => page.getByRole("alert").filter({ hasText: /\S/ });

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(sidebar(page).getByRole("button")).toHaveCount(DOMAINS.length);
});

test("the start page lists every domain and passes axe", async ({ page }) => {
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  for (const d of DOMAINS) {
    await expect(sidebar(page).locator(`#domain-btn-${d.id}`)).toBeVisible();
  }
  await expectNoAxeViolations(page, "the start page");
});

for (const d of DOMAINS) {
  test(`${d.label}: computes its default input`, async ({ page }) => {
    const entry = sidebar(page).locator(`#domain-btn-${d.id}`);
    await entry.click();
    await expect(entry).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("heading", { level: 2 })).toContainText(d.label);

    await d.prepare?.(page);
    const button = d.computeButton ? d.computeButton(page) : page.locator("#discover-btn");
    await button.click();

    await expect(page.getByTestId("workbench-status")).toHaveText(`Result ready: ${d.label}`);
    await expect(alerts(page)).toHaveCount(0);
    await expectNoAxeViolations(page, `${d.label} after computing`);
  });
}

test("guided labs: the dialog traps focus, closes on Escape and gives focus back", async ({ page }) => {
  const opener = page.locator("#curriculum-btn");
  await opener.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toHaveAttribute("aria-modal", "true");
  await expectNoAxeViolations(page, "the guided labs dialog");

  for (let i = 0; i < 20; i++) {
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});

test("a bad input is reported and the next run clears it", async ({ page }) => {
  await sidebar(page).locator("#domain-btn-knot").click();
  const formula = page.getByRole("textbox").first();
  await formula.fill("not a knot");
  await page.locator("#discover-btn").click();
  await expect(alerts(page).first()).toBeVisible();

  await formula.fill("T_3_2");
  await page.locator("#discover-btn").click();
  await expect(page.getByTestId("workbench-status")).toHaveText("Result ready: Knot Theory");
  await expect(alerts(page)).toHaveCount(0);
});
