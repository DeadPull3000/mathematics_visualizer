import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./axe";

/** Provenance, seeds, share links and saved sessions: getting the same result again. */
const status = (page: Page) => page.getByTestId("workbench-status");
const alerts = (page: Page) => page.getByRole("alert").filter({ hasText: /\S/ });

async function open(page: Page, domain: string) {
  await page.goto("/");
  await page.locator(`#domain-btn-${domain}`).click();
}

async function compute(page: Page) {
  await page.locator("#discover-btn").click();
  await expect(status(page)).toHaveText(/Result ready/);
}

test("a result says how it was computed", async ({ page }) => {
  await open(page, "graph");
  await page.locator("#tab-formula").click();
  await compute(page);
  const panel = page.getByRole("region", { name: "How this was computed" });
  await panel.getByRole("button", { name: "How this was computed" }).click();
  await expect(panel.getByText("Exact", { exact: true }).first()).toBeVisible();
  await expect(panel.getByText(/networkx \d/)).toBeVisible();
  await expectNoAxeViolations(page, "provenance details");
});

for (const domain of ["batch", "tda"]) {
  test(`${domain}: a share link reproduces a random sample in another browser`, async ({ page, browser }) => {
    await open(page, domain);
    const bodies: string[] = [];
    const record = (p: Page) =>
      p.on("response", async (response) => {
        if (response.url().endsWith(`/domains/${domain}`) && response.request().method() === "POST") {
          const body = await response.json();
          bodies.push(JSON.stringify(body.data ?? [body.nodes, body.barcodes]));
        }
      });
    record(page);
    await (domain === "tda" ? page.getByRole("button", { name: /compute homology/i }) : page.locator("#discover-btn")).click();
    await expect(status(page)).toHaveText(/Result ready/);
    const seed = await page.getByTestId("result-seed").textContent();
    await page.locator("#share-btn").click();
    await expect(page).toHaveURL(/#s=1\./);

    const other = await browser.newContext();
    const visitor = await other.newPage();
    record(visitor);
    await visitor.goto(page.url());
    await expect(status(visitor)).toHaveText(/Result ready/);
    await expect(visitor.getByTestId("result-seed")).toHaveText(seed!);
    await expect(visitor.getByLabel("Seed", { exact: true })).toHaveValue(seed!);
    expect(bodies).toHaveLength(2);
    expect(bodies[1]).toBe(bodies[0]);

    // The link goes once the page shows something else.
    await visitor.locator("#domain-btn-knot").click();
    await expect(visitor).not.toHaveURL(/#s=/);
    await other.close();
  });
}

test("a streamed ensemble can be shared too", async ({ page }) => {
  await open(page, "batch");
  await page.getByLabel("Seed", { exact: true }).fill("41");
  await page.getByRole("button", { name: /stream/i }).click();
  await expect(page.getByTestId("result-seed")).toHaveText("41");
  await expect(page.locator("#share-btn")).toBeEnabled();
});

test("a damaged share link says so", async ({ page }) => {
  await page.goto("/#s=1.AAAA");
  await expect(alerts(page)).toContainText("damaged or incomplete");
});

test("save a result, reload, and open it again", async ({ page }) => {
  await open(page, "knot");
  await page.getByRole("textbox").first().fill("T_5_2");
  await compute(page);
  await page.locator("#params-toggle-btn").click();
  await page.locator("#save-exploration-btn").click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await expectNoAxeViolations(page, "side panel with a saved result");

  await page.reload();
  await page.locator("#params-toggle-btn").click();
  await page.getByRole("button", { name: "Open Knot: T_5_2" }).click();
  await expect(status(page)).toHaveText("Result ready: Knot Theory");
  await expect(page.getByRole("textbox").first()).toHaveValue("T_5_2");
});

test("another browser does not see this one's sessions", async ({ page, browser }) => {
  await open(page, "graph");
  await page.locator("#params-toggle-btn").click();
  await page.getByLabel("New session title").fill("Private notes");
  await page.getByRole("button", { name: "NEW" }).click();
  await expect(page.getByRole("option", { name: /Private notes/ })).toBeAttached();
  const other = await browser.newContext();
  const visitor = await other.newPage();
  await visitor.goto("/");
  const listed = visitor.waitForResponse((r) => r.url().endsWith("/sessions") && r.request().method() === "GET");
  await visitor.locator("#params-toggle-btn").click();
  expect(await (await listed).json()).toEqual([]);
  await other.close();
});
